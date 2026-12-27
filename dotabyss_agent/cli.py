"""命令行入口。

用法:
    python -m dotabyss_agent.cli list
    python -m dotabyss_agent.cli run <task_id> [--strategy auto|collapse]
    python -m dotabyss_agent.cli run-all [--only id1,id2]
    python -m dotabyss_agent.cli ctl <status|tasks|run|stop|screenshot|logs|quit>

附着模式：GUI 开着时，ctl 命令操作 GUI 进程内的同一引擎（docs/research/13）；
GUI 未运行时 ctl run 回退为独立直跑，其余 ctl 命令报错提示先开 GUI。
"""
import argparse
import json
import sys
from pathlib import Path

from .runner import RESERVED, load_tasks, run_selected, select
from .abyss_battle import BattleStrategy


def _explore(args) -> int:
    """探索任务 → 模型挑选关键步骤 → 自动生成识图剧本 → 立即自动验证。"""
    from .agent import run_task
    from .brain import Brain
    from .device import GameDevice, DeviceError
    from .flowgen import ensure_home, guided_generate
    from .precondition import check_precondition

    from .taskfile import load_tasks as custom_tasks
    todo = {t["id"]: t for t in custom_tasks()}
    task = todo.get(args.task_id)
    if task is None:
        print(f"未知任务: {args.task_id}")
        return 1
    try:
        device = GameDevice()
    except DeviceError as e:
        print(f"[设备错误] {e}")
        return 1
    brain = Brain(provider=args.provider)
    print(f"[explore] 使用模型: {brain.provider}/{brain.model}")
    device.bring_to_front()

    # 探索与回放的公共起点是主页面
    if not ensure_home(device, log=print):
        print("[explore] 无法导航回主页面，中止")
        return 1

    # 前置条件不满足（如挂机奖励还没攒够）时，探索只会录到"空走"路径，拒绝生成
    try:
        skip, reason = check_precondition(task, device, brain)
    except Exception as e:
        skip, reason = False, f"前置检查异常({e.__class__.__name__})，继续探索"
    if skip:
        print(f"[explore] {reason}——现在探索录不到实质路径，等可执行时再跑。")
        return 1

    r = run_task(
        task, device, brain,
        max_steps=args.max_steps,
        time_budget=args.time_budget,
        record=True,
    )
    print(f"[explore] 探索结果: [{r['status']}] {r['detail']}（{r['steps']} 步）")
    if r["status"] != "done":
        print("[explore] 探索未完成，不生成剧本")
        return 1

    fr = guided_generate(task, brain, Path(r["run_dir"]), task["id"], device)
    if fr is None:
        print("[explore] 剧本生成未完成（详见上方日志）")
        return 1
    print(f"[explore] 剧本验证: [{fr.get('status')}] {fr.get('detail')}（{fr.get('seconds', '?')}s）")
    if fr.get("status") == "done":
        print(f"[explore] ✅ 剧本转正：任务 {task['id']} 已可识图快跑")
        return 0
    print("[explore] ⚠️ 剧本验证未通过——已保留 yaml，可重跑 explore 或人工修锚点")
    return 1


def _teach(args) -> int:
    """交互式新建任务（教学模式）。终端里输入指示；/done 完成；/abort 中止。"""
    import queue
    import threading

    from .brain import Brain
    from .device import DeviceError, GameDevice
    from .teach import run_teach_session

    if args.task_id in RESERVED:
        print('这是内置日常任务 ID，请为自建任务使用其他 ID')
        return 1

    try:
        device = GameDevice()
    except DeviceError as e:
        print(f"[设备错误] {e}")
        return 1
    brain = Brain(provider=args.provider)
    print(f"[teach] 使用模型: {brain.provider}/{brain.model}")
    device.bring_to_front()

    q: queue.Queue = queue.Queue()

    def reader():
        while True:
            try:
                text = input()
            except EOFError:
                q.put({"kind": "abort", "text": ""})
                return
            t = text.strip()
            if t == "/done":
                q.put({"kind": "finish", "text": ""})
            elif t == "/abort":
                q.put({"kind": "abort", "text": ""})
            else:
                q.put({"kind": "msg", "text": text})

    threading.Thread(target=reader, daemon=True).start()

    def on_event(ev: dict):
        if ev.get("type") == "chat":
            role = {"agent": "模型", "user": "你", "system": "系统"}.get(ev.get("role"), "?")
            print(f"[{role}] {ev.get('text', '')}")
        elif ev.get("type") == "state":
            print(f"-- 状态: {ev.get('state')} --")

    r = run_teach_session(
        args.task_id, args.name or args.task_id, args.goal, device, brain,
        event_cb=on_event, reply_get=q.get,
    )
    print(f"[teach] 结果: [{r['status']}] {r['detail']}（{r['steps']} 步）")
    if r.get("task_card"):
        import json as _json
        print(_json.dumps(r["task_card"], ensure_ascii=False, indent=1))
    return 0 if r["status"] == "distilled" else 1


def _standalone_run(ids, strategy=None):
    try:
        results = run_selected(ids, strategy=strategy or BattleStrategy.COLLAPSE)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0 if results and all(r["status"] == "done" for r in results) else 1


def _ctl(args) -> int:
    """附着模式：命令发往 GUI 进程内嵌引擎；GUI 未运行时 run 回退独立直跑。"""
    from . import control

    if args.action == "run":
        if args.all:
            ids = [t["id"] for t in load_tasks()]
        elif args.task_ids:
            ids = args.task_ids
        else:
            print("[ctl] 未指定任务：ctl run <task_id...> 或 --all")
            return 1
        try:
            ids = [t.id for t in select(ids)]
        except ValueError as exc:
            print(exc, file=sys.stderr)
            return 1
        params = {"task_ids": ids}
        if args.strategy:
            params["strategy"] = args.strategy
    else:
        params = {}
        if args.action == "screenshot" and args.out:
            params["out"] = args.out
        elif args.action == "logs":
            params["tail"] = args.tail
        elif args.action == "usage" and args.days is not None:
            params["days"] = args.days

    # 源码 CLI 与本地打包的 GUI 位于不同目录，优先附着源码实例。
    # 只有完全没有发现文件时才独立直跑。超时也可能是 GUI 已经开始执行。
    original = control.CTL_FILE
    packaged = original.parent.parent / "dist" / ".local" / "ctl.json"
    target = original if original.is_file() else packaged
    if not target.is_file():
        if args.action == "run":
            print("[ctl] 未发现 GUI，由当前进程执行日常")
            return _standalone_run(ids, args.strategy)
        print("[ctl] 未发现 GUI，请先启动工具")
        return 1
    try:
        control.CTL_FILE = target
        ok, data = control.ctl_request(args.action, params)
    finally:
        control.CTL_FILE = original
    if not ok and isinstance(data, dict) and str(data.get("error", "")).startswith("no-engine"):
        print("[ctl] 无法确认 GUI 的执行状态，已停止，请检查工具窗口。")
        return 1
    if args.action == "logs" and ok:
        for line in data.get("lines", []):
            print(line)
        return 0
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(prog="dotabyss-agent")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    p_run = sub.add_parser("run")
    p_run.add_argument("task_id")
    p_all = sub.add_parser("run-all", help="按固定顺序清日常")
    p_all.add_argument("--only", type=str, default="", help="只运行逗号分隔的日常 ID")
    custom = sub.add_parser("custom", help="独立运行已保存的教学任务")
    custom.add_argument("task_ids", nargs="+")
    custom.add_argument("--provider")
    custom.add_argument("--max-steps", type=int, default=30)
    custom.add_argument("--time-budget", type=float, default=420.0)
    p_exp = sub.add_parser("explore", help="探索任务并自动生成识图剧本，生成后立即验证")
    p_exp.add_argument("task_id")
    p_exp.add_argument("--max-steps", type=int, default=25)
    p_exp.add_argument("--time-budget", type=float, default=360.0)
    p_exp.add_argument("--provider", type=str, default=None, help="覆盖默认模型供给 (mimo/glm)")
    p_teach = sub.add_parser("teach", help="交互式新建任务：模型探索+你对话指导，完成后蒸馏入库")
    p_teach.add_argument("task_id")
    p_teach.add_argument("goal", help="一句话目标")
    p_teach.add_argument("--name", type=str, default="", help="任务名（默认=ID）")
    p_teach.add_argument("--provider", type=str, default=None, help="覆盖默认模型供给 (mimo/glm)")
    p_ctl = sub.add_parser("ctl", help="附着到运行中的 GUI 引擎（docs/research/13）")
    p_ctl.add_argument("action",
                       choices=["status", "tasks", "run", "stop", "screenshot", "logs",
                                "usage", "quit"])
    p_ctl.add_argument("task_ids", nargs="*", default=[])
    p_ctl.add_argument("--all", action="store_true")
    for p in (p_run, p_all, p_ctl):
        p.add_argument("--strategy", "--battle-strategy", choices=["collapse", "auto"],
                       help="迎击战策略，独立运行默认崩坏连打，ctl 默认沿用 GUI")
    p_ctl.add_argument("--out", type=str, default="", help="screenshot 保存路径")
    p_ctl.add_argument("--tail", type=int, default=50, help="logs 尾部行数")
    p_ctl.add_argument("--days", type=int, default=None, help="usage 统计近 N 天（默认 30，0=全部）")
    args = ap.parse_args()

    if args.cmd == "list":
        for t in load_tasks():
            print(f"{t['id']:24s} {t.get('name', '')}")
        return

    if args.cmd in ("teach", "explore"):
        from .runstore import prune_runs
        try:
            prune_runs()
        except OSError:
            pass

    if args.cmd == "explore":
        sys.exit(_explore(args))

    if args.cmd == "teach":
        sys.exit(_teach(args))

    if args.cmd == "ctl":
        sys.exit(_ctl(args))

    if args.cmd == "custom":
        from . import custom_runner
        known = {t["id"] for t in custom_runner.load_tasks()}
        if not set(args.task_ids) <= known:
            ap.error("请指定已有的自定义任务")
        results = custom_runner.run_selected(args.task_ids, max_steps=args.max_steps,
                                             time_budget=args.time_budget, provider=args.provider)
        print(json.dumps(results, ensure_ascii=False, indent=2))
        sys.exit(0 if all(r["status"] in ("done", "skipped") for r in results) else 1)

    if args.cmd == "run":
        ids = [args.task_id]
    else:
        ids = [t["id"] for t in load_tasks()]
        if args.only:
            ids = [s.strip() for s in args.only.split(",")]

    sys.exit(_standalone_run(ids, args.strategy))


if __name__ == "__main__":
    main()

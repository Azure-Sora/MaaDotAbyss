"""命令行入口。

用法:
    python -m dotabyss_agent.cli list
    python -m dotabyss_agent.cli run <task_id> [--strategy auto|collapse|自定义策略名]
    python -m dotabyss_agent.cli run-all [--only id1,id2]
    python -m dotabyss_agent.cli ctl <status|tasks|run|stop|screenshot|logs|quit>

附着模式：GUI 开着时，ctl 命令操作 GUI 进程内的同一引擎；
GUI 未运行时 ctl run 回退为独立直跑，其余 ctl 命令报错提示先开 GUI。
"""
import argparse
import json
import sys

from .runner import load_tasks, run_selected, select
from .abyss_battle import BattleStrategy
from .settings import Preferences


def _standalone_run(ids, strategy=None):
    try:
        choice = Preferences().resolve_strategy(strategy) if strategy else BattleStrategy.COLLAPSE
        results = run_selected(ids, strategy=choice)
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
    p_ctl = sub.add_parser("ctl", help="附着到运行中的 GUI 引擎（docs/research/13）")
    p_ctl.add_argument("action",
                       choices=["status", "tasks", "run", "stop", "screenshot", "logs",
                                "usage", "quit"])
    p_ctl.add_argument("task_ids", nargs="*", default=[])
    p_ctl.add_argument("--all", action="store_true")
    for p in (p_run, p_all, p_ctl):
        p.add_argument("--strategy", "--battle-strategy",
                       help="日常战斗策略可选 auto、collapse 或自定义名称，独立运行默认崩坏连打，ctl 默认沿用 GUI")
    p_ctl.add_argument("--out", type=str, default="", help="screenshot 保存路径")
    p_ctl.add_argument("--tail", type=int, default=50, help="logs 尾部行数")
    p_ctl.add_argument("--days", type=int, default=None, help="usage 统计近 N 天（默认 30，0=全部）")
    args = ap.parse_args()

    if args.cmd == "list":
        for t in load_tasks():
            print(f"{t['id']:24s} {t.get('name', '')}")
        return

    if args.cmd == "ctl":
        sys.exit(_ctl(args))

    if args.cmd == "run":
        ids = [args.task_id]
    else:
        ids = [t["id"] for t in load_tasks()]
        if args.only:
            ids = [s.strip() for s in args.only.split(",")]

    sys.exit(_standalone_run(ids, args.strategy))


if __name__ == "__main__":
    main()

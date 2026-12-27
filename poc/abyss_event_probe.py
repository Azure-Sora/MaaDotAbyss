"""深渊事件房勘探：推进到事件房即停，dump UI 树+截图+现逻辑解析对照，供交叉验证。

不自动做事件决策——弹窗留在原地，人工分析 dump 后用 continue 子命令确认选项。

用法（游戏停在深渊入口页）:
  python poc/abyss_event_probe.py probe --mode refresh
  python poc/abyss_event_probe.py probe --mode classic --start-floor 20 --target 40
  python poc/abyss_event_probe.py continue --title "选项标题"   # 确认当前事件→继续找下一个
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dotabyss_agent import abyss as A  # noqa: E402
from dotabyss_agent.abyss import (  # noqa: E402
    _code_popup_present, _event_overlay_present, _gate_present, _overlay_present,
    _result_step, _wait_map_stable, _walk_all,
    boss_floor_continue, prepare_run, reconcile, resolve_room,
)
from dotabyss_agent.abyss_modes import AbyssMode, Ledger  # noqa: E402
from dotabyss_agent.abyss_plan import parse_event_desc  # noqa: E402
from poc.abyss_run import parse_args  # noqa: E402
from dotabyss_agent.abyss_ui import read_candidates  # noqa: E402
from dotabyss_agent.brain import Brain  # noqa: E402
from dotabyss_agent.device_bridge import BridgeDevice  # noqa: E402

DUMP = Path(".local/debug/event_probe")


def dump_event(device, led: Ledger, tag: str, log=print) -> Path:
    tree = device.ui_tree(max_nodes=30000)
    DUMP.mkdir(parents=True, exist_ok=True)
    base = DUMP / f"{led.floor}F_{time.strftime('%H%M%S')}_{tag}"
    base.with_suffix(".tree.json").write_text(
        json.dumps(tree, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        import cv2
        cv2.imwrite(str(base.with_suffix(".png")), device.screenshot())
    except Exception as e:
        log(f"  [dump] 截图失败: {e}")

    titles = [n for n in _walk_all(tree) if n["name"] == "TitleText" and n.get("text")]
    texts = [n for n in _walk_all(tree) if n["name"] == "Text" and n.get("text")]
    log(f"== dump {base.name}  TitleText×{len(titles)} Text×{len(texts)}")
    for t in titles:
        log(f"  [title] {t['text']!r} screen={t.get('screen')}")
    for x in texts:
        log(f"  [text] {x['text'][:70]!r} screen={x.get('screen')}")

    for o in A._collect_event_options(tree)[0]:
        log(f"  [事件] 『{o['title']}』desc={o['desc'][:80]!r}")
        log(f"           parse={parse_event_desc(o['desc'])}")
    log(f"== dump 完成: {base.name}.tree.json / .png")
    return base


def advance_to_event(device, led: Ledger, brain, log=print, max_rooms=12) -> bool:
    """推进房间直到事件覆盖层出现（返回 True）或房间数耗尽（False）。"""
    mode = AbyssMode.for_ledger(led)
    for _ in range(max_rooms):
        tree = _wait_map_stable(device, led=led, brain=brain, log=log)
        if A._settled_floor(tree):
            return False
        if _overlay_present(tree) or _code_popup_present(tree):
            _result_step(device, led, brain, log=log, tree=tree)
            continue
        reconcile(device, led, log=log, tree=tree)
        if _event_overlay_present(tree):
            A._wait_event_choices(device)
            return True
        if _gate_present(tree):
            led.floor = A._gate_floor(tree, mode)
        if led.floor >= mode.return_floor(led.target_floor):
            log(f"  {led.floor}F 到达目标，停止勘探")
            return False
        if _gate_present(tree):
            log(f"  续行界面：{led.floor}F 续行")
            boss_floor_continue(device, led, settle=False, log=log)
            continue
        if A._overlay_popup_open(tree):
            raise A.AbyssStop("地图有其他弹窗，停止勘探")
        cands = read_candidates(device, current_floor=led.floor, log=log)
        if not cands:
            raise RuntimeError("地图无候选——人工看一眼")
        room = A._choose_room(device, cands, led, log)
        log(f"[{led.floor}F 侵蚀{led.erosion}] → {room.type} @ ({room.x},{room.y})")
        A.enter_room(device, room, log=log)
        if room.type == "event":
            A._wait_event_choices(device)
            return True
        resolve_room(device, room, led, brain, log=log)
    return False


def choose_and_settle(device, led: Ledger, brain, title: str, log=print) -> str:
    """确认当前事件选项并走完后续（下一轮事件/内置战斗/回图）。"""
    tree = A._wait_event_choices(device)
    A._choose_event_card(device, tree, title, log)
    return A._event_result(device, tree, led, brain, log)


def main():
    args = parse_args(event_probe=True)
    d = BridgeDevice()
    try:
        brain = Brain(provider=args.provider)
        brain.task_ctx = args.mode.task_id
    except Exception as exc:
        print(f"[深渊] 模型未就绪（{type(exc).__name__}），仅使用本地识别")
        brain = None
    if args.action == "continue" and not _event_overlay_present(d.ui_tree(max_nodes=30000)):
        raise A.AbyssStop("请先打开要继续处理的事件")
    led = prepare_run(d, args.mode, args.start_floor, args.target, args.quota)
    if args.action == "continue":
        r = choose_and_settle(d, led, brain, args.title)
        print(f"[choose] → {r}")
        if r == "next_round":
            dump_event(d, led, "round2")
            return
    if not advance_to_event(d, led, brain, max_rooms=args.max_rooms):
        print("[probe] 本次勘探结束")
        return
    dump_event(d, led, "probe")


if __name__ == "__main__":
    main()

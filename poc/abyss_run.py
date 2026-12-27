"""两版深渊命令行入口，启动时核对版本。
  python poc/abyss_run.py --mode refresh --target 20
  python poc/abyss_run.py --mode classic --start-floor 20 --target 40
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dotabyss_agent.abyss import prepare_run, run_to_floor  # noqa: E402
from dotabyss_agent.abyss_battle import BattleStrategy  # noqa: E402
from dotabyss_agent.abyss_modes import AbyssMode  # noqa: E402
from dotabyss_agent.abyss_plan import COLORS  # noqa: E402
from dotabyss_agent.engine import optional_brain  # noqa: E402
from dotabyss_agent.device_bridge import BridgeDevice  # noqa: E402


def parse_args(argv=None, *, event_probe=False):
    ap = argparse.ArgumentParser()
    if event_probe:
        ap.add_argument("action", choices=["probe", "continue"])
        ap.add_argument("--title", help="继续处理时要确认的事件选项标题")
    ap.add_argument("--mode", choices=[m.value for m in AbyssMode], default="refresh",
                    help="refresh 刷新版，classic 旧版")
    ap.add_argument("--quota", default="safe:6,rush:3", help="旧版按数量，刷新版按总等级")
    ap.add_argument("--target", type=int, help="刷新版 10/20/30，旧版 1–200")
    ap.add_argument("--start-floor", type=int, help="旧版可选 1 或 10–100 的整十层")
    ap.add_argument("--provider", default="", help="可选，使用已配置的模型复核代码和事件")
    ap.add_argument("--allow-rescue", action="store_true", help="允许模型在卡房时尝试关闭浮层")
    ap.add_argument("--max-rooms", type=int, default=12 if event_probe else 30, help="本次房间上限")
    if not event_probe:
        ap.add_argument("--battle-strategy", choices=[s.value for s in BattleStrategy], default="auto",
                        help="auto 开启自动战斗，collapse 关闭 AUTO，后排至少 3 人时放崩坏，满能量持续 2 秒可两人保底")
        ap.add_argument("--takeover", action="store_true", help="到目标层后停在续行页")
    args = ap.parse_args(argv)
    if event_probe and args.action == "continue" and not args.title:
        ap.error("请用 --title 指定要选择的选项")
    if args.allow_rescue and not args.provider:
        ap.error("--allow-rescue 需要 --provider")
    args.mode = AbyssMode(args.mode)
    classic = args.mode is AbyssMode.CLASSIC
    if args.target is None:
        args.target = 40 if classic else 20
    if args.start_floor is None:
        args.start_floor = 20 if classic and args.target > 20 else 1
    if not 1 <= args.max_rooms <= args.mode.max_floor:
        ap.error(f"--max-rooms 应为 1–{args.mode.max_floor}")
    try:
        args.mode.validate(args.start_floor, args.target)
    except ValueError as exc:
        ap.error(str(exc))
    quota = {}
    for part in args.quota.split(","):
        k, _, v = part.strip().partition(":")
        if k not in COLORS or not v.isdecimal() or int(v) > (99 if classic else 30):
            ap.error("--quota 请给出各色目标，例如 safe:6,rush:3")
        quota[k] = int(v)
    args.quota = quota
    return args


def main():
    args = parse_args()
    brain = optional_brain(args.provider, args.allow_rescue, args.mode.task_id)
    d = BridgeDevice()
    led = prepare_run(d, args.mode, args.start_floor, args.target, args.quota)
    r = run_to_floor(d, led, brain=brain, max_rooms=args.max_rooms, log=print,
                     settle_mode="takeover" if args.takeover else "settle",
                     battle_strategy=BattleStrategy(args.battle_strategy))
    print("run result:", r)
    if r["status"] == "settled":
        print(f"已在 {r['floor']} 层结算")


if __name__ == "__main__":
    main()

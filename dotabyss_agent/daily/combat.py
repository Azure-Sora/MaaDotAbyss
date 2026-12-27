"""日常实战与结算。复用深渊的战斗控制器，不启动深渊专用的留盾和复活。"""
import time

from ..abyss_battle import BattleStrategy, play_battle
from .ui import DailyError, Session, center, children, count, find, text, texts

NEXT = "RightContents/ButtonSet/Layout/Button_Next"


def outcome(s):
    status = find(s.ui, "UIRoot/UIGroup/LeftContents/ClearStatus/Status")
    current = [n["name"] for n in children(status)]
    return current[0] if len(current) == 1 else ""


def ready_next(s):
    n = s.btn(NEXT)
    return n and n.get("screen") and 0 < center(n)[0] < 1280


def fight(ctx: Session):
    """普通战斗，读游戏给出的胜负标志。结算后由调用者验证次数、回到的页面。"""
    def auto():
        ctx.check()
        return BattleStrategy.AUTO

    s = ctx.wait(lambda v: v.scene in ("ExplorationBattle", "ExploreResult"),
                 "战斗开始", timeout=42)
    if s.scene == "ExplorationBattle":
        play_battle(ctx.device, auto, result_scene="ExploreResult", log=ctx.log)
    s = ctx.wait(lambda v: v.scene == "ExploreResult" and (v.modal == "Popup_ClearRewards"
                 or (not v.popup and outcome(v) and ready_next(v))),
                 "战斗结算", timeout=36, stable=.25)
    if s.modal == "Popup_ClearRewards":
        clear_rewards(ctx)
        s = ctx.wait(lambda v: v.scene == "ExploreResult" and not v.popup
                     and outcome(v) and ready_next(v), "首通奖励后翻页", stable=.25)
    result = outcome(s)
    if result not in ("Clear", "Failed"):
        raise DailyError(f"未确认战斗胜负 {result}")
    ctx.click(s, NEXT, "战斗胜利，下一步" if result == "Clear" else "战斗失败，下一步")
    return result == "Clear"


def collect_skip(ctx, dialog, expected):
    """扫荡消费只允许使用本次详情展示的免费挑战次数。"""
    if dialog.modal != "Popup_Confirm_SkipSimple":
        raise DailyError(f"没有出现免费扫荡确认，已停下 {dialog.describe()}")
    left = count("".join(texts(find(dialog.popup, "Box/Contents/Charenge"))))
    if text(find(dialog.popup, "Box/Contents/Text")) != "クエストをスキップします。":
        raise DailyError("探索扫荡提示与预期不符，未确认")
    if left != expected or not left:
        raise DailyError(f"扫荡次数与列表不符，预期 {expected}，实际 {left}")
    ctx.click(dialog, "Popup_ButtonSet2/Button_Confirm", "确认扫荡 1 次")
    close_skip_reward(ctx)


def close_reward(ctx, modal, target, label):
    # 翻页提示与动画解锁相差几帧。只有同一层、同一内容的纯奖励页可补点，
    # 装备、扫荡、购买、出击等确认框绝不走这个分支。
    def ready(s):
        return (s.modal == modal and s.btn(target)
                and find(s.popup, "Box/Parent/Frame/Back/Next"))
    s = ctx.wait(ready, label, stable=.38)
    identity = (s.scene, texts(s.popup))
    for _ in range(3):
        ctx.click(s, target, label)
        retry = time.monotonic() + 1.4
        s = ctx.wait(lambda v: v.modal != modal or (ready(v) and time.monotonic() >= retry),
                     "奖励页关闭")
        if s.modal != modal or identity != (s.scene, texts(s.popup)):
            return
    raise DailyError(f"{label}未生效")


def close_skip_reward(ctx):
    close_reward(ctx, "Popup_SkipRewards", "FullScreenButton", "收取扫荡奖励")


def clear_rewards(ctx):
    close_reward(ctx, "Popup_ClearRewards", "FullScreenCloseButton", "领取通关奖励")

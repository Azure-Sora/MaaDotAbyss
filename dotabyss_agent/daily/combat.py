"""日常实战与结算。复用深渊的战斗控制器，不启动深渊专用的留盾和复活。"""
import time

from ..abyss_battle import play_battle
from ..battle_plans import SCOPES, Plan
from .ui import DailyError, Session, center, children, count, find, path, reward_ready, text, texts

NEXT = "RightContents/ButtonSet/Layout/Button_Next"
SKIP_REWARDS = "Popup_SkipRewards"
SKIP_CONFIRM = "Popup_Confirm_SkipSimple"
QUEST_SKIP = ("クエストをスキップします。", "将跳过关卡。", "将跳过任务。")


def outcome(s):
    status = find(s.ui, "UIRoot/UIGroup/LeftContents/ClearStatus/Status")
    current = [n["name"] for n in children(status)]
    return current[0] if len(current) == 1 else ""


def ready_next(s):
    n = s.btn(NEXT)
    return n and n.get("screen") and 0 < center(n)[0] < 1280


def result_ready(s):
    return s.scene == "ExploreResult" and not s.popup and outcome(s) and ready_next(s)


def battle(ctx: Session, room: str):
    def strategy():
        ctx.check()
        return ctx.strategy

    result = "DisasterResult" if room == "intercept" else "ExploreResult"
    ctx.log(f"{SCOPES[room]} · {ctx.strategy.label}")
    casts = play_battle(ctx.device, strategy, result_scene=result, room=room, log=ctx.log)
    kind = "连锁" if isinstance(ctx.strategy, Plan) else "崩坏"
    ctx.log(f"{SCOPES[room]}结束，确认释放{kind} {casts} 次")
    return casts


def fight(ctx: Session, room: str):
    """普通战斗，读游戏给出的胜负标志。结算后由调用者验证次数、回到的页面。"""

    s = ctx.wait(lambda v: v.scene in ("ExplorationBattle", "ExploreResult"),
                 "战斗开始", timeout=42)
    if s.scene == "ExplorationBattle":
        battle(ctx, room)
    s = ctx.wait(lambda v: result_ready(v) or (v.scene == "ExploreResult"
                 and v.modal == "Popup_ClearRewards"),
                 "战斗结算", timeout=36, stable=.25)
    if s.modal == "Popup_ClearRewards":
        s = clear_rewards(ctx, "ExploreResult", result_ready)
    result = outcome(s)
    if result not in ("Clear", "Failed"):
        raise DailyError(f"未确认战斗胜负 {result}")
    ctx.click(s, NEXT, "战斗胜利，下一步" if result == "Clear" else "战斗失败，下一步")
    return result == "Clear"


def pending_skip(s, detail, prompts):
    """中断后从奖励页接续，只读下层确认框，不再发送扫荡请求。"""
    stack = [p["name"].removesuffix("(Clone)") for p in s.popups]
    if (stack != [detail, SKIP_CONFIRM, SKIP_REWARDS]
            or text(find(s.popups[-2], "Box/Contents/Text")) not in prompts):
        raise DailyError(f"无法核对原扫荡委托，已停下 · {s.describe()}")
    return s.popups[-2]


def collect_skip(ctx, dialog, expected):
    """扫荡消费只允许使用本次详情展示的免费挑战次数。"""
    from .expedition import ready
    if dialog.scene != "IdleExploration" or dialog.modal != SKIP_CONFIRM:
        raise DailyError(f"没有出现免费扫荡确认，已停下 {dialog.describe()}")
    left = count("".join(texts(find(dialog.popup, "Box/Contents/Charenge"))))
    if text(find(dialog.popup, "Box/Contents/Text")) not in QUEST_SKIP:
        raise DailyError("探索扫荡提示与预期不符，未确认")
    if left != expected or not left:
        raise DailyError(f"扫荡次数与列表不符，预期 {expected}，实际 {left}")
    ctx.click(dialog, "Popup_ButtonSet2/Button_Confirm", "确认扫荡 1 次")
    return close_skip_reward(ctx, "IdleExploration", ready)


def close_reward(ctx, scene, modal, target, label, finished):
    """只在目标列表或战斗结算页稳定出现后返回，期间最多确认三次奖励。"""
    def ready(s):
        return s.scene == scene and reward_ready(s, modal, target)

    s = ctx.wait(ready, label, stable=.38)
    original = path(s.btn(target))

    def settled(v):
        # 动画会改写数量，甚至短暂露出下面的确认框。只补点原路径的翻页按钮。
        if not v.popup:
            return v.scene == scene and finished(v)
        return time.monotonic() >= retry_at and ready(v) and path(v.btn(target)) == original

    for attempt in range(3):
        ctx.click(s, target, label if not attempt else f"继续确认奖励（{attempt + 1}/3）")
        retry_at = time.monotonic() + 1.4
        s = ctx.wait(settled, f"{label}后返回", timeout=35, stable=.35)
        if not s.popup:
            return s
    raise DailyError(f"{label}已确认 3 次，奖励页仍未关闭，已停下")


def close_skip_reward(ctx, scene, finished):
    return close_reward(ctx, scene, SKIP_REWARDS, "FullScreenButton", "收取扫荡奖励", finished)


def clear_rewards(ctx, scene, finished):
    return close_reward(ctx, scene, "Popup_ClearRewards", "FullScreenCloseButton", "领取通关奖励", finished)

"""主页宝箱、礼物箱和最后的任务领奖。"""
from . import navigation
from .combat import close_reward
from .ui import DailyError, button, count, enabled, find, named, texts, walk

CHEST = "Footer/BgL1/Button_RewardsBox"
GIFT = "Popup_PresentBox"
RECEIVED = "Popup_Confirm_Received"
BULK = "Mission/Right/Anim/Button_BulkReceive"
GIFT_BULK = "Popup_ButtonSet2/Button_Confirm"
OK = "Popup_ButtonSet/Button_Confirm"


def received(ctx, s):
    if s.modal != RECEIVED:
        raise DailyError(f"预期领取结果，当前 {s.describe()}")
    s = ctx.wait(lambda v: v.modal == RECEIVED and v.btn(OK), "领取结果", stable=.3)
    ctx.click(s, OK, "关闭领取结果")
    ctx.wait(lambda v: v.modal != RECEIVED or texts(v.popup) != texts(s.popup), "关闭领取结果")


def chest_state(s):
    return next((n["name"] for n in walk(s.btn(CHEST))
                 if n["name"] in ("RewardsCharge", "RewardsEmpty", "RewardsFull", "RewardsMax")), "")


def idle(ctx):
    navigation.home(ctx)
    s = ctx.wait(lambda v: v.home and chest_state(v), "挂机宝箱状态", stable=.3)
    if chest_state(s) == "RewardsEmpty":
        return "挂机宝箱暂无奖励"
    ctx.click(s, CHEST, "领取挂机宝箱")
    close_reward(ctx, "Popup_Rewards", "FullScreenButton", "收取挂机奖励")
    ctx.wait(lambda v: v.home and chest_state(v) == "RewardsEmpty", "确认挂机宝箱已收取", stable=.25)
    return "已收取挂机奖励"


def stock(s):
    if s.modal == GIFT:
        amount = find(s.popup, "Box/Contents/Anim/Content_Deadline/FooterContent/StockAmount")
        return count("".join(texts(amount)))
    return None


def gift_tab(s, tab):
    return find(s.popup, f"Box/Contents/TabH_Three/{tab}/Selected_Tab")


def gifts(ctx):
    s = navigation.home(ctx)
    ctx.click(s, "Home/ButtonGroup/Button_PresentBox", "查看礼物箱")
    total = 0
    for tab, label in (("Tab_Deadline", "有期限"), ("Tab_Nondeadline", "无期限")):
        s = ctx.wait(lambda v: v.modal == GIFT and v.btn("Box/Popup_Close"), "礼物箱", stable=.25)
        if not gift_tab(s, tab):
            ctx.click(s, f"{tab}/Button_Tab", f"查看{label}礼物")
        previous = None
        for _ in range(6):
            s = ctx.wait(lambda v: gift_tab(v, tab) and stock(v) is not None
                         and (previous is None or stock(v) < previous)
                         and bool(v.btn(GIFT_BULK)) == (stock(v) > 0),
                         f"{label}礼物剩余数量", stable=.35)
            left = stock(s)
            if previous is not None:
                total += previous - left
            if left == 0:
                break
            previous = left
            ctx.click(s, GIFT_BULK, f"领取{label}礼物，剩余 {left} 件")
            received(ctx, ctx.wait(lambda v: v.modal == RECEIVED, "礼物领取确认"))
        else:
            raise DailyError("礼物箱仍有未领取的物品")
    ctx.click(s, "Box/Popup_Close", "关闭礼物箱")
    ctx.wait(lambda v: v.home, "礼物箱返回主页")
    return f"领取 {total} 件礼物" if total else "两个礼物页均为空"


def mission_ready(s):
    return (s.scene == "Home" and not s.popup and
            button(s.ui, BULK, include_disabled=True) and named(s.ui, "MultiScrollerV"))


def open_missions(ctx):
    s = navigation.home(ctx)
    ctx.click(s, "Home/ButtonGroup/Button_Mission", "查看每日任务")
    return ctx.wait(mission_ready, "任务列表", stable=.4)


def missions(ctx):
    return collect(ctx, open_missions(ctx))


def collect(ctx, s):
    rounds = 0
    for _ in range(24):
        if s.modal == RECEIVED:
            received(ctx, s)
        elif s.modal.startswith(("PlayerLvUp", "Popup_PlayerLvUp")):
            ctx.click(s, "Box/Parent/FullScreenCloseButton", "关闭玩家升级提示")
            ctx.wait(lambda v: v.modal != s.modal, "升级提示关闭")
        elif mission_ready(s):
            if not enabled(button(s.ui, BULK, include_disabled=True)):
                return f"任务奖励已领完，共 {rounds} 轮"
            ctx.click(s, BULK, "一键领取任务奖励")
            rounds += 1
            ctx.wait(lambda v: v.popup or (mission_ready(v) and not v.btn(BULK)), "任务发奖")
        else:
            raise DailyError(f"未识别的任务结算 {s.describe()}")
        s = ctx.wait(lambda v: v.popup or mission_ready(v), "任务结算", stable=.45)
    raise DailyError("任务奖励结算未能结束")

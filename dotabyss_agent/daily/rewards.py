"""MaaFramework 日常领奖节点。分支、回跳和循环上限见 resource/pipeline/rewards.json。"""
import re
from dataclasses import dataclass

from . import navigation
from .ui import (RECOMMEND, RECOMMEND_CLOSE, DailyError, button, count, enabled,
                 equipment_notice, find, named, reward_ready, texts, walk)

CHEST = "Footer/BgL1/Button_RewardsBox"
GIFT = "Popup_PresentBox"
RECEIVED = "Popup_Confirm_Received"
BULK = "Mission/Right/Anim/Button_BulkReceive"
GIFT_BULK = "Popup_ButtonSet2/Button_Confirm"
OK = "Popup_ButtonSet/Button_Confirm"
LIMITED = "Tab_Deadline"
PERMANENT = "Tab_Nondeadline"


def received(ctx, s):
    if s.modal != RECEIVED:
        raise DailyError(f"预期领取结果，当前 {s.describe()}")
    s = ctx.wait(lambda v: v.modal == RECEIVED and v.btn(OK), "领取结果", stable=.3)
    ctx.click(s, OK, "关闭领取结果")
    ctx.wait(lambda v: v.modal != RECEIVED or texts(v.popup) != texts(s.popup), "关闭领取结果")


def chest_state(s):
    return next((n["name"] for n in walk(s.btn(CHEST))
                 if n["name"] in ("RewardsCharge", "RewardsEmpty", "RewardsFull", "RewardsMax")), "")


def chest_receipt(s):
    return s.scene == "Home" and s.modal == "Popup_Rewards"


def stock(s):
    if s.modal == GIFT:
        amount = find(s.popup, "Box/Contents/Anim/Content_Deadline/FooterContent/StockAmount")
        return count("".join(texts(amount)))
    return None


def gift_tab(s, tab):
    return find(s.popup, f"Box/Contents/TabH_Three/{tab}/Selected_Tab")


def mission_ready(s):
    return (s.scene == "Home" and not s.popup and
            button(s.ui, BULK, include_disabled=True) and named(s.ui, "MultiScrollerV"))


@dataclass(frozen=True)
class Step:
    """识别的内容须稳定到动作执行前。空 target 用于结算检查和专用奖励页。"""
    label: str
    target: str | dict = ""
    stable: float = 0
    amount: int | None = None


class Rewards:
    def __init__(self, ctx):
        self.ctx = ctx
        self.claimed = False
        self.cooldown = ""
        self.rounds = self.total = self.batches = 0
        self.tab = LIMITED
        self.previous = None

    def run(self, entry):
        from .maa_pipeline import execute
        expected = {"Idle": "IdleDone", "Gifts": "GiftsDone", "Missions": "MissionsDone"}
        last = execute(self, entry)
        if last != expected[entry]:
            raise DailyError(f"未核实领奖完成 · {entry} 停在 {last or '入口'}")

    def gift_step(self, name, s):
        if s.modal != GIFT or not s.btn("Box/Popup_Close"):
            return
        selected = [tab for tab in (LIMITED, PERMANENT) if gift_tab(s, tab)]
        if len(selected) != 1:
            return
        if name == "SelectLimited":
            target = f"{LIMITED}/Button_Tab"
            if selected[0] == PERMANENT and s.btn(target):
                return Step("查看有期限礼物", target, .25)
            return
        left = stock(s)
        if selected[0] != self.tab or left is None or bool(s.btn(GIFT_BULK)) != (left > 0):
            return
        # 只有领取结果消失且同一页库存确实减少后，才允许下一次输入。
        if self.previous is not None and left >= self.previous:
            return
        if name == "TakeGifts" and left:
            label = "有期限" if self.tab == LIMITED else "无期限"
            return Step(f"领取{label}礼物，剩余 {left} 件", GIFT_BULK, .35, left)
        if name == "SelectPermanent" and self.tab == LIMITED and not left:
            target = f"{PERMANENT}/Button_Tab"
            if s.btn(target):
                return Step("查看无期限礼物", target, .35, left)
        if name == "CloseGifts" and self.tab == PERMANENT and not left:
            return Step("关闭礼物箱", "Box/Popup_Close", .35, left)

    def match(self, name, s):
        if s.scene != "Home":
            return
        if name == "CloseOffer" and s.modal == RECOMMEND and s.btn(RECOMMEND_CLOSE):
            return Step("关闭限时礼包", RECOMMEND_CLOSE, .2)
        if name == "EquipmentNotice":
            notice = equipment_notice(s)
            if notice and self.ctx.task_started:
                target, label = notice
                return Step(label, target, .2)
        elif name == "LevelUp":
            target = "Box/Parent/FullScreenCloseButton"
            if s.modal.startswith(("PlayerLvUp", "Popup_PlayerLvUp")) and s.btn(target):
                return Step("关闭玩家升级提示", target, .25)
        elif name in ("GiftReceipt", "MissionReceipt"):
            if s.modal == RECEIVED and s.btn(OK):
                return Step("关闭领取结果")
        elif name == "ChestReceipt":
            # 第一次点击可能只跳过展示动画。数字、掉落格会变，只有回到主页且
            # 宝箱已空才算完成。下一次确认仍需顶层按钮和翻页提示节点持续可见。
            if reward_ready(s, "Popup_Rewards", "FullScreenButton"):
                if self.claimed:
                    return Step("继续确认探索报酬", "FullScreenButton", 1.4)
                return Step("确认探索报酬", "FullScreenButton", .38)
        elif name == "OpenChest" and s.home and s.btn(CHEST):
            # 首页空箱图标不作为跳过依据。每轮只点一次，由游戏返回报酬页或冷却提示。
            return Step("检查并领取挂机宝箱", CHEST, .3)
        elif name == "ChestCooldown" and s.modal == "Popup_HintBox":
            hint = re.sub(r"\s+", "", "".join(texts(s.popup)))
            match = (re.fullmatch(r"探索報酬は(\d+)(分|秒)後に受け取れるようになります。?", hint)
                     or re.fullmatch(r"探索(?:奖励|报酬)(?:将)?(?:于|在)?(\d+)(分钟|秒)后(?:才)?(?:可|可以)领取。?", hint))
            if match:
                unit = "秒" if match[2] == "秒" else "分钟"
                return Step(f"挂机奖励尚未到领取时间，{match[1]} {unit}后可领取")
        elif name == "IdleDone" and s.home:
            if self.cooldown:
                return Step("领取提示已消失", stable=.3)
            if self.claimed and chest_state(s) == "RewardsEmpty":
                return Step("宝箱已空", stable=.3)
        elif name == "OpenGifts" and s.home and s.btn("Home/ButtonGroup/Button_PresentBox"):
            return Step("查看礼物箱", "Home/ButtonGroup/Button_PresentBox")
        elif name in ("SelectLimited", "SelectPermanent", "TakeGifts", "CloseGifts"):
            return self.gift_step(name, s)
        elif name == "GiftsDone" and s.home:
            return Step("礼物箱已关闭")
        elif name == "OpenMissions" and s.home and s.btn("Home/ButtonGroup/Button_Mission"):
            return Step("查看每日任务", "Home/ButtonGroup/Button_Mission")
        elif name in ("TakeMissions", "MissionsDone") and mission_ready(s):
            if name == "TakeMissions" and s.btn(BULK):
                return Step("一键领取任务奖励", BULK, .4)
            if name == "MissionsDone" and not enabled(button(s.ui, BULK, include_disabled=True)):
                return Step("任务奖励已领完", stable=.45)

    def apply(self, name, s, step):
        if name == "CloseOffer":
            self.ctx.task_screen()
        elif name == "ChestCooldown":
            self.cooldown = step.label
        elif name in ("MissionReceipt", "GiftReceipt"):
            received(self.ctx, s)
        elif step.target:
            if name == "TakeGifts" and self.batches >= 5:
                raise DailyError("礼物箱仍有未领取的物品")
            self.ctx.click(s, step.target, step.label)
            if name in ("EquipmentNotice", "LevelUp"):
                self.ctx.wait(lambda v: v.modal != s.modal, step.label, handle_equipment=False)
            elif name == "ChestReceipt":
                self.claimed = True
            elif name == "TakeMissions":
                self.rounds += 1
            elif step.amount is not None:
                if self.previous is not None:
                    self.total += self.previous - step.amount
                if name == "SelectPermanent":
                    self.tab, self.previous, self.batches = PERMANENT, None, 0
                elif name == "TakeGifts":
                    self.previous = step.amount
                    self.batches += 1


def idle(ctx):
    # 允许在已开箱的结算页恢复。其它弹窗仍由主页导航拒绝。
    s = ctx.task_screen()
    if not s.home and not chest_receipt(s):
        navigation.home(ctx)
    flow = Rewards(ctx)
    flow.run("Idle")
    return flow.cooldown or "已收取挂机奖励"


def gifts(ctx):
    navigation.home(ctx)
    flow = Rewards(ctx)
    flow.run("Gifts")
    return f"领取 {flow.total} 件礼物" if flow.total else "两个礼物页均为空"


def missions(ctx):
    return collect(ctx, navigation.home(ctx))


def collect(ctx, s):
    if not (s.home or mission_ready(s)):
        raise DailyError(f"请先返回主页或任务列表 · {s.describe()}")
    flow = Rewards(ctx)
    flow.run("Missions")
    return f"任务奖励已领完，共 {flow.rounds} 轮"

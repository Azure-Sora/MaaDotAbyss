"""酒馆。仅使用本日免费次数，按游戏提供的预览分值和服务组合选牌，沿用现有阵容。"""
import time
from dataclasses import dataclass, field

from . import navigation
from .ui import DailyError, children, enabled, find, named, text, texts

TOP = "RootUI/UIGroup/Top"
START = "Button_GameStart/Start"
BUTTONS = TOP + "/ButtonSet/Button_GameStart"
CAMPAIGN = "Button_GameStart/Campaign"
SKIP = "Popup_ButtonSet3/Button_A"
ACCEPT = "Popup_ButtonSet2/Button_Confirm"
CAMPAIGN_TITLE = ("営業回数UPキャンペーン開催中！", "营业次数UP活动举办中！")
NEXT = "Game/SelectCardArea/Frame/ButtonNext/Button_TurnEnd"
CONFIRM = "Game/SelectCardArea/Frame/ButtonTurnEndSet/Button_Confirm"
CARDS = ("CurrentCardLeft", "CurrentCardCenter", "CurrentCardRight")


def game(s):
    if s.scene == "Tavern" and not s.popup:
        return find(s.ui, TOP + "/Game")
    return {}


def turn(s):
    panel = find(game(s), "Turn")
    value = text(find(panel, "Value"))
    if text(find(panel, "ValueDeno")) == "5" and value in ("1", "2", "3", "4", "5"):
        return int(value)
    return 0


def rooms(s):
    return [find(n, "Button") for n in named(find(s.ui, TOP + "/Room"), "TavernCast")]


def hand(s):
    return [find(game(s), "CurrentTurn/" + slot + "/Button") for slot in CARDS]


# 三种服务在 UI 中分成当前手牌和提案新增两层。提交后 FloorFrame 会消失，
# 每回合只把最终选中的预览合并进账本，不让试选其他牌的结果污染下一回合。
SERVICES = {"Cook": 1, "Drink": 2, "Wait": 4}
ALL = 7


def marks(room):
    root = find(room, "RootUI/Set/Anim/Game/Card")
    mask = 0
    for n in children(root):
        if find(n, "FloorFrame"):
            mask |= SERVICES.get(n["name"].removeprefix("PlusIn"), 0)
    return mask


def common(board):
    mask = ALL
    for services in board:
        mask &= services
    return mask


@dataclass(frozen=True)
class Preview:
    gain: int
    board: tuple[int, ...]
    transfer: bool = False

    @property
    def great(self):
        return self.board.count(ALL)

    def rank(self, previous, number, is_skill):
        # 5% 全体牌会把对应服务铺到九间。提案中选能把第二种、第三种
        # 服务也铺满的转换。三色齐了以后，手牌和提案都只比较实际加分。
        before, after = common(previous), common(self.board)
        if before == ALL:
            return (0, 0, 0, self.gain)
        if after == ALL:
            return (3, 0, 0, self.gain)
        if after != before and number < 5:
            # 饮品可以转换出另两种服务，作为起点最灵活。
            return (2, after.bit_count(), int(bool(after & SERVICES["Drink"])), self.gain)
        # 起手没摸到全体牌时保留 A→B 的提案，避免只给一层加完就用光。
        save_transfer = is_skill and not before and number < 3 and self.transfer
        extra = sum(n.bit_count() for n in self.board) + self.great * 2
        return (int(not save_transfer), 0, 0, self.gain + (5 - number) * 36 * extra)


@dataclass
class Plan:
    board: tuple[int, ...] = (0,) * 9
    used: set[int] = field(default_factory=set)

    def preview(self, s, is_skill):
        value = text(find(game(s), "Satisfaction/TotalScore/PlusArea/Plus/Value")).replace(",", "")
        gained = int(value) if value.isdecimal() else 0
        board = tuple(old | marks(r) for old, r in zip(self.board, rooms(s)))
        transfer = is_skill and proposal(s).count("「") >= 2
        return Preview(gained, board, transfer)


def proposal(s):
    return text(find(game(s), "SelectCardArea/Frame/BuffCharaText/BuffCharaText"))


def selected(s, i, is_skill):
    if is_skill:
        return proposal(s) and named(rooms(s)[i], "SelectOn")
    return s.btn(NEXT) and find(hand(s)[i], "RootUI/Anim/Front/Select")


def choices(s, is_skill):
    return rooms(s) if is_skill else hand(s)


def choose(ctx, s, plan, is_skill):
    number = turn(s)
    kind = "提案" if is_skill else "手牌"

    def select(v, i):
        if selected(v, i, is_skill):
            return v
        ctx.click(v, choices(v, is_skill)[i], f"第 {number} 回合 · 查看{kind} {i + 1}")
        # 当天中途恢复时无法从 interactable 判断已用提案。检查实际选中框，
        # 无响应的提案只跳过预览，绝不把上一个人的得分记在它身上。
        limit = time.monotonic() + .55
        return ctx.wait(lambda u: turn(u) == number and (selected(u, i, is_skill) or
                        (is_skill and u.btn(CONFIRM) and time.monotonic() >= limit)),
                        f"{kind}预览", stable=.18)

    scores = {}
    for i, b in enumerate(choices(s, is_skill)):
        if (not is_skill or i not in plan.used) and (enabled(b) or selected(s, i, is_skill)):
            s = select(s, i)
            if selected(s, i, is_skill):
                scores[i] = plan.preview(s, is_skill)
    if not scores:
        raise DailyError(f"第 {number} 回合没有可用{kind}")
    best = max(scores, key=lambda i: scores[i].rank(plan.board, number, is_skill))
    s = select(s, best)
    if not selected(s, best, is_skill):
        raise DailyError(f"未选中目标{kind}")
    pick = plan.preview(s, is_skill)
    label = proposal(s).replace("\n", "") if is_skill else text(find(game(s), "SelectCardArea/Frame/CurrentText"))
    ctx.log(f"第 {number} 回合 · {kind} {best + 1} {label}，预览 +{pick.gain}，Great {pick.great} 间")
    return s, best, pick


def ready(s):
    return (turn(s) and len(rooms(s)) == 9 and
            (s.btn(CONFIRM) or (all(hand(s)) and any(enabled(n) for n in hand(s)))))


def play_turn(ctx, s, plan):
    number = turn(s)
    if not ready(s):
        raise DailyError("营业回合尚未准备好")
    if not s.btn(CONFIRM):
        s, _, _ = choose(ctx, s, plan, False)
        ctx.click(s, NEXT, "查看员工提案")
        s = ctx.wait(lambda v: turn(v) == number and v.btn(CONFIRM) and any(map(enabled, rooms(v))),
                     "员工提案", stable=.4)
    s, index, pick = choose(ctx, s, plan, True)
    ctx.click(s, CONFIRM, f"确认第 {number} 回合")
    plan.used.add(index)
    plan.board = pick.board


FINISH = "Mode_Result/RightContents/ButtonSet/Layout/Button_Next"


def remaining(s):
    """只认普通首局和活动的两次免费营业。恢复营业按钮上的数字是许可证库存。"""
    if s.scene != "Tavern":
        return None
    buttons = find(s.ui, BUTTONS)
    if find(buttons, "Closed"):
        return 0
    campaign = find(buttons, "Campaign")
    if not campaign:
        return 1 if enabled(find(buttons, "Start")) else None
    layout = find(campaign, "RootUI/Parts/Label/Layout")
    left = text(find(layout, "Value"))
    if text(find(layout, "ValueDeno")) == "2" and left in ("0", "1", "2"):
        return int(left)
    return None


def second(s):
    return remaining(s) == 1 and find(s.ui, BUTTONS + "/Campaign")


def entrance(s):
    return not s.popup and remaining(s) is not None


def result(s):
    if s.scene == "Tavern" and not s.popup and s.btn(FINISH):
        return find(s.ui, "RootUI/UIGroup/Mode_Result/RightContents/Score")
    return {}


def finish(ctx, s):
    score = result(s)
    total = text(find(score, "List_Satisfaction/Value"))
    great = text(find(score, "List_Combo/Great/Value"))
    stars = sum(n["name"].startswith("Evaluation_") for n in
                children(find(score, "List_Evaluation/Set_Evaluation")))
    if not total.isdecimal() or not great.isdecimal():
        raise DailyError("未读到酒馆成绩")
    ctx.click(s, FINISH, "收取营业结算")
    return f"满意度 {total}，{stars} 星，Great {great} 间"


def confirm_skip(ctx, s):
    contents = find(s.popup, "Box/Contents")
    slider = find(contents, "SliderValueMaxMin")
    layout = find(slider, "SliderValue/Volume/Set/Layout")
    # 普通跳过也使用同名弹窗，但会消耗追加营业许可证。
    if (s.scene != "Tavern" or s.modal != "Popup_Confirm_TavernSkip"
            or text(find(contents, "Text")) not in ("営業をスキップします。", "将跳过营业。")
            or text(find(slider, "Title/Box/Text")) not in CAMPAIGN_TITLE
            or text(find(contents, "TextWarning3/TextWarning")) not in (
                "キャンペーン分のスキップ回数を全て消費すると通常のスキップになります",
                "用完活动提供的全部跳过次数后，将恢复普通跳过方式")
            or any(text(find(layout, key)) != "1" for key in ("Value", "ValueDeno"))):
        raise DailyError("未确认酒馆活动免费跳过 1 次，已停下")
    ctx.click(s, ACCEPT, "沿用上次营业成绩，免费跳过 1 次")


def wait_result(ctx):
    return ctx.wait(lambda v: result(v) and text(find(result(v), "List_Satisfaction/Value")),
                    "营业结算", timeout=35, stable=1)


def skip(ctx, s):
    if not second(s) or not named(find(s.ui, BUTTONS), "Badge_Mark"):
        raise DailyError("未确认第二次免费营业，已停下")
    if not s.popup:
        ctx.click(s, CAMPAIGN, "查看第二次营业选项")
        s = ctx.wait(lambda v: v.popup, "活动营业选项", stable=.25)
    if s.modal == "Popup_Confirm_Button3":
        message = text(find(s.popup, "Box/Contents/Text")).replace("\n", "")
        if (s.scene != "Tavern" or message not in (
                "営業回数UPキャンペーン開催中！あと1回営業できます。",
                "营业次数UP活动举办中！还可营业1次。")
                or texts(s.btn(SKIP)) not in (["スキップ"], ["跳过"])):
            raise DailyError("未确认酒馆活动剩余 1 次，已停下")
        ctx.click(s, SKIP, "查看活动免费跳过")
        s = ctx.wait(lambda v: v.modal == "Popup_Confirm_TavernSkip" and v.btn(ACCEPT),
                     "活动跳过确认", stable=.25)
    confirm_skip(ctx, s)
    return wait_result(ctx)


def start(ctx, s):
    if not remaining(s) or not named(find(s.ui, BUTTONS), "Badge_Mark"):
        raise DailyError("未找到本日免费营业标志")
    if len(rooms(s)) != 9 or not all(find(b, "RootUI/Set/Anim/Top/Gauge_BondLv/Value")
                                      for b in rooms(s)):
        raise DailyError("酒馆需要先在游戏内配置九个房间，已保留原阵容")
    ctx.click(s, s.btn(CAMPAIGN) or s.btn(START), "以原阵容查看营业确认")
    s = ctx.wait(lambda v: v.popup, "本日营业确认", stable=.25)
    message = text(find(s.popup, "Box/Contents/Text"))
    if (s.modal != "Popup_Confirm_Button2" or s.scene != "Tavern" or
            message not in ("本日の営業を開始しますか？", "是否开始今日营业？")):
        raise DailyError(f"并非本日营业确认，未继续 {s.describe()}")
    ctx.click(s, ACCEPT, "开始本日营业")
    return ctx.wait(lambda v: turn(v) == 1 and ready(v), "第一回合发牌", stable=.75)


def play(ctx, s):
    plan = Plan()
    while not result(s):
        number = turn(s)
        play_turn(ctx, s, plan)
        if number == 5:
            s = wait_result(ctx)
        else:
            s = ctx.wait(lambda v: turn(v) == number + 1 and ready(v),
                         f"第 {number + 1} 回合发牌", stable=.75)
    return s


def run(ctx):
    s = ctx.task_screen()
    if s.scene != "Tavern":
        s = navigation.home(ctx)
        ctx.click(s, s.btn("Tavern/R18/Button_Tavern_R18") or s.btn("Button_Tavern"), "进入酒馆")

    def resumable(v):
        return v.modal in ("Popup_Confirm_Button3", "Popup_Confirm_TavernSkip") and second(v)

    s = ctx.wait(lambda v: entrance(v) or resumable(v) or ready(v) or result(v),
                 "营业状态", stable=.6)
    if remaining(s) == 0:
        return "今日已营业，跳过恢复营业"

    scores = []
    if not second(s):
        # 平日仅打一次。接续中断的牌局或结算时，以返回入口后的免费次数为准。
        before = remaining(s)
        if before:
            s = start(ctx, s)
        scores.append(finish(ctx, play(ctx, s)))
        s = ctx.wait(entrance, "确认营业剩余次数", stable=.6)
        left = remaining(s)
        if (before is not None and left != before - 1) or (left and not second(s)):
            raise DailyError(f"酒馆免费次数未按预期减少 {before} → {left}，已停止")

    if second(s):
        scores.append("活动跳过 · " + finish(ctx, skip(ctx, s)))
        ctx.wait(lambda v: entrance(v) and remaining(v) == 0, "确认免费营业已完成", stable=.6)
    return f"本日营业完成 {len(scores)} 局，" + "；".join(scores)

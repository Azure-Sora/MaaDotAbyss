"""酒馆。只开本日第一局，按游戏提供的预览分值和服务组合选牌，沿用现有阵容。"""
import time
from dataclasses import dataclass, field

from . import navigation
from .ui import DailyError, children, enabled, find, named, text, texts

TOP = "RootUI/UIGroup/Top"
START = "Button_GameStart/Start"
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


def closed(s):
    return s.scene == "Tavern" and not s.popup and find(s.ui, TOP + "/ButtonSet/Button_GameStart/Closed")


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
    ctx.click(s, FINISH, "结束本日营业")
    ctx.wait(closed, "确认本日已营业", stable=.35)
    return f"本日营业完成，满意度 {total}，{stars} 星，Great {great} 间"


def start(ctx, s):
    if not named(find(s.ui, TOP + "/ButtonSet/Button_GameStart"), "Badge_Mark"):
        raise DailyError("未找到本日免费营业标志")
    if len(rooms(s)) != 9 or not all(find(b, "RootUI/Set/Anim/Top/Gauge_BondLv/Value")
                                      for b in rooms(s)):
        raise DailyError("酒馆需要先在游戏内配置九个房间，已保留原阵容")
    ctx.click(s, START, "以原阵容查看营业确认")
    s = ctx.wait(lambda v: v.popup, "本日营业确认", stable=.25)
    message = text(find(s.popup, "Box/Contents/Text"))
    if (s.modal != "Popup_Confirm_Button2" or s.scene != "Tavern" or
            message not in ("本日の営業を開始しますか？", "是否开始今日营业？")):
        raise DailyError(f"并非本日营业确认，未继续 {s.describe()}")
    ctx.click(s, "Popup_ButtonSet2/Button_Confirm", "开始本日营业")
    return ctx.wait(lambda v: turn(v) == 1 and ready(v), "第一回合发牌", stable=.75)


def run(ctx):
    s = ctx.read()
    if s.scene != "Tavern":
        s = navigation.home(ctx)
        ctx.click(s, s.btn("Tavern/R18/Button_Tavern_R18") or s.btn("Button_Tavern"), "进入酒馆")
    s = ctx.wait(lambda v: v.scene == "Tavern" and not v.popup and
                 (closed(v) or v.btn(START) or ready(v) or result(v)), "营业状态", stable=.6)
    if closed(s):
        return "今日已营业，跳过恢复营业"
    if s.btn(START):
        s = start(ctx, s)
    plan = Plan()
    while not result(s):
        number = turn(s)
        play_turn(ctx, s, plan)
        if number == 5:
            s = ctx.wait(lambda v: result(v) and text(find(result(v), "List_Satisfaction/Value")),
                         "营业结算", timeout=35, stable=1)
        else:
            s = ctx.wait(lambda v: turn(v) == number + 1 and ready(v),
                         f"第 {number + 1} 回合发牌", stable=.75)
    return finish(ctx, s)

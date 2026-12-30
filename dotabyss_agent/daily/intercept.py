"""迎击战。只处理三个常规委托，保留特别委托。"""
from ..abyss_battle import play_battle
from ..battle_plans import Plan
from .combat import NEXT, SKIP_CONFIRM, SKIP_REWARDS, close_skip_reward, outcome, pending_skip, ready_next
from .navigation import adventure
from .ui import DailyError, Session, enabled, find, text, texts

DETAIL = "Popup_QuestDetail_Disaster"
ENTRY = "Button_Disaster/Button_Koma/Button"
SKIP_MESSAGES = ("討伐をスキップします。", "将跳过讨伐。")
AREAS = (1, 2, 3)
CONFIRM = "Popup_ButtonSet2/Button_Confirm"


def open_today(ctx: Session):
    s = ctx.task_screen()
    if s.scene != "DisasterTop":
        ctx.click(adventure(ctx), ENTRY, "进入迎击战")
    elif s.modal == SKIP_REWARDS:
        return resume_skip(ctx, s)
    elif s.popup:
        raise DailyError(f"请先关闭当前弹窗 {s.describe()}")
    return ctx.wait(list_ready, "迎击战委托", stable=.35)


def battle(ctx):
    def strategy():
        ctx.check()
        return ctx.strategy

    ctx.log(f"迎击战 · {ctx.strategy.label}")
    casts = play_battle(ctx.device, strategy, result_scene="DisasterResult", log=ctx.log)
    kind = "连锁" if isinstance(ctx.strategy, Plan) else "崩坏"
    ctx.log(f"迎击战结束，确认释放{kind} {casts} 次")
    return casts


def card(s, number):
    return find(s.ui, f"RootUI/UIGroup/DisasterTop/ContentsR/DisasterArea/Area{number}/Disaster")


def waiting(s, number):
    n = card(s, number)
    return bool(find(n, "RootUI/Anim/Waiting") and enabled(find(n, "RootUI"))
                and texts(find(n, "Label")))


def completed(s, number):
    n = card(s, number)
    return bool(find(n, "RootUI/Anim/None") and not texts(find(n, "Label")))


def list_ready(s):
    return (s.scene == "DisasterTop" and not s.popup and
            all(waiting(s, i) or completed(s, i) for i in AREAS))


def resume_skip(ctx, s):
    pending_skip(s, DETAIL, SKIP_MESSAGES)
    # 奖励页下的列表还未刷新。等一项从待处理变为已完成，再选下一个委托。
    before = {i for i in AREAS if completed(s, i)}
    if not all(i in before or waiting(s, i) for i in AREAS):
        raise DailyError("无法核对扫荡前的迎击委托，已停下")

    def refreshed(v):
        after = {i for i in AREAS if completed(v, i)}
        return list_ready(v) and before < after and len(after - before) == 1

    ctx.log("接续已扫荡的迎击委托")
    return close_skip_reward(ctx, "DisasterTop", refreshed)


def open_detail(ctx, s, number):
    if number not in AREAS or not waiting(s, number):
        raise DailyError("迎击战委托状态发生变化")
    ctx.click(s, find(card(s, number), "RootUI"), f"查看普通迎击委托 {number}")
    return ctx.wait(lambda v: v.modal == DETAIL and title(v) and v.btn("Button_Confirm"),
                    "迎击详情", stable=.25)


def title(s):
    return text(find(s.popup, "Box/Contents/L/Disaster/Text"))


def sortie(ctx, s):
    name = title(s)
    ctx.click(s, "Popup_ButtonSet3/Button_Confirm", f"迎击 {name}")
    s = ctx.wait(lambda v: v.modal == "Popup_Confirm_NoteButton2" and v.btn(CONFIRM),
                 "迎击出击确认")
    message = text(find(s.popup, "Box/Contents/Text"))
    if (s.scene != "DisasterTop" or not name or message not in
            (f"{name}に出撃します。", f"将出战{name}。", f"将出击{name}。")):
        raise DailyError(f"迎击确认内容与目标不符，已停下 {message}")
    ctx.click(s, CONFIRM, "确认迎击")
    return battle(ctx)


def skip(ctx, s, number):
    ctx.click(s, "Popup_ButtonSet3/Button_Skip", f"跳过 {title(s)}")
    confirm = ctx.wait(lambda v: v.modal == SKIP_CONFIRM and v.btn(CONFIRM),
                       "迎击扫荡确认")
    message = text(find(confirm.popup, "Box/Contents/Text"))
    if confirm.scene != "DisasterTop" or message not in SKIP_MESSAGES:
        raise DailyError(f"迎击扫荡确认不符，未继续 {message}")
    ctx.click(confirm, CONFIRM, "确认跳过讨伐")
    return close_skip_reward(ctx, "DisasterTop", lambda v: list_ready(v) and completed(v, number))


def process(ctx, s):
    if not list_ready(s):
        raise DailyError("迎击委托列表未加载完成")
    fought = skipped = casts = 0
    # 若今天已处理过任一委托，重跑时不再强制打一场。
    need_battle = all(waiting(s, i) for i in AREAS)
    for i in AREAS:
        if completed(s, i):
            continue
        detail = open_detail(ctx, s, i)
        if not need_battle and detail.btn("Popup_ButtonSet3/Button_Skip"):
            s = skip(ctx, detail, i)
            skipped += 1
        else:
            casts += sortie(ctx, detail)
            result = ctx.wait(lambda v: v.scene == "DisasterResult" and not v.popup
                              and outcome(v) and ready_next(v), "迎击结算", stable=.25)
            ctx.click(result, NEXT, f"迎击结算 {outcome(result)}")
            fought += 1
            need_battle = False
            s = ctx.wait(list_ready, "返回迎击委托", timeout=35, stable=.4)
        if not completed(s, i):
            raise DailyError(f"迎击委托 {i} 尚未结算，已停止重复出击")
    if not all(completed(s, i) for i in AREAS):
        raise DailyError("迎击委托未全部完成")
    kind = "连锁" if isinstance(ctx.strategy, Plan) else "崩坏"
    return f"普通委托全部完成，本次实战 {fought} 场，{kind} {casts} 次，扫荡 {skipped} 场"


def run(ctx):
    return process(ctx, open_today(ctx))

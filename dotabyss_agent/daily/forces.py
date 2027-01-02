"""今日势力任务。每场重新读取剩余次数，战败后周回上一关，通关后直接周回。"""
from dataclasses import dataclass
import re

from .combat import clear_rewards, fight
from .navigation import adventure
from .ui import DailyError, Session, button, children, count, find, text, texts

TOP = "RootUI/UIGroup/ForceRequestTop"
DETAIL = "Popup_UnionRequestDetail"
SORTIE = "Popup_Confirm_Sortie"
SWEEP = "Popup_Comfirm_Skip_UnionRequest"  # 游戏对象名就是 Comfirm
CONFIRM = "Popup_ButtonSet2/Button_Confirm"


@dataclass(frozen=True)
class Force:
    name: str
    stage: str
    left: int


def country_cards(s):
    return [n for n in children(find(s.ui, TOP)) if n["name"].startswith("List_Country_")]


def forces(s):
    current = {}
    for card in country_cards(s):
        opened = find(card, "Open")
        if not opened:
            continue
        name = card["name"]
        stage = text(find(opened, "Label_Ribbon/TextTitle"))
        left = count("".join(texts(find(opened, "ButtonChallenge"))))
        if left is None or not stage:
            raise DailyError(f"读不到 {name} 的关卡或挑战次数")
        current[name] = Force(name, stage, left)
    return current


def list_ready(s):
    cards = country_cards(s)
    return (s.scene == "UnionRequest" and not s.popup and len(cards) == 5
            and all(bool(find(n, "Lock")) != bool(find(n, "Open")) for n in cards)
            and any(find(n, "Open") for n in cards))


def open_today(ctx):
    s = ctx.task_screen()
    if s.scene == "UnionRequest" and s.modal == "Popup_ClearRewards":
        stack = [p["name"].removesuffix("(Clone)") for p in s.popups[:-1]]
        if stack == [SWEEP]:
            stage = text(find(s.popups[0], "Box/Contents/StageInfo/TextTitle"))
        elif stack == [DETAIL, SWEEP]:
            # 战败后扫荡上一关，列表显示的是详情中的当前关。
            stage = text(find(s.popups[0], "Box/Contents/L/StageInfo/TitleArea/TextTitle"))
        else:
            raise DailyError("无法核对势力周回来源，已停下")
        matches = [card.name for card in forces(s).values() if card.stage == stage]
        if len(matches) != 1:
            raise DailyError(f"未找到结算中的势力关卡 {stage}，已停下")
        ctx.log(f"接续 {stage} 周回结算")
        return after_attempt(ctx, swept=matches[0])
    s = adventure(ctx)
    entry = find(s.ui, "RootUI/UIGroup/Scene_QuestTop/ButtonGroup/Button_Reinforcement")
    # 读游戏激活的星期页签。周末两个自然日共用同一个按钮。
    ctx.click(s, button(entry, "Button"), "今日势力任务")
    return ctx.wait(list_ready, "势力任务列表", stable=.35)


def check_detail(s, card):
    stage = text(find(s.popup, "Box/Contents/L/StageInfo/TitleArea/TextTitle"))
    left = count("".join(texts(s.btn(CONFIRM))))
    if s.modal != DETAIL or stage != card.stage or left != card.left or left <= 0:
        raise DailyError(f"{card.stage} 详情与列表不符，未出击")


def sortie(ctx, s, card):
    ctx.click(s, CONFIRM, f"挑战 {card.stage}")
    s = ctx.wait(lambda v: v.modal == SORTIE and v.btn(CONFIRM), "出击确认")
    diff = find(s.popup, "Box/Contents/Amount_Comparison_Light/Comparison")
    before, after = [text(find(diff, key)) for key in ("ValueBefore", "ValueAfter")]
    if (before, after) != (str(card.left), str(card.left - 1)):
        raise DailyError(f"出击次数异常 {before} → {after}")
    ctx.click(s, CONFIRM, f"确认出击 {before} → {after}")
    return fight(ctx, "forces")


def amounts(s):
    layout = find(s.popup, "Box/Contents/SliderValueMaxMin/SliderValue/Volume/Set/Layout")
    return text(find(layout, "Value")), text(find(layout, "ValueDeno"))


def sweep(ctx: Session, s, card, *, previous=False):
    if s.modal != SWEEP or card.left <= 0:
        raise DailyError(f"未确认 {card.stage} 周回入口")
    stage = text(find(s.popup, "Box/Contents/StageInfo/TextTitle"))
    expected = card.stage
    if previous:
        match = re.fullmatch(r"(.*?)(\d+)", expected)
        if not match or int(match[2]) < 2:
            raise DailyError(f"{expected} 没有可周回的前一关")
        expected = match[1] + str(int(match[2]) - 1)
    if stage != expected or amounts(s)[1] != str(card.left):
        raise DailyError(f"周回关卡或次数不符，预期 {expected} ×{card.left}，实际 {stage} {amounts(s)}")
    if amounts(s)[0] != str(card.left):
        ctx.click(s, "SliderValueMaxMin/Button_Max", "选择全部剩余次数")
        s = ctx.wait(lambda v: v.modal == SWEEP and amounts(v) == (str(card.left),) * 2,
                     "周回次数更新")
    if text(find(s.popup, "Box/Contents/StageInfo/TextTitle")) != expected:
        raise DailyError("确认周回前关卡发生变化")
    ctx.click(s, CONFIRM, f"周回 {expected} ×{card.left}")


def after_attempt(ctx, *, swept=None):
    if swept:
        def exhausted(v):
            card = forces(v).get(swept) if list_ready(v) else None
            return card and card.left == 0

        return clear_rewards(ctx, "UnionRequest", exhausted)
    s = ctx.wait(lambda v: list_ready(v) or (v.scene == "UnionRequest"
                 and v.modal == "Popup_ClearRewards"), "返回势力列表", timeout=35, stable=.35)
    if not s.popup:
        return s
    return clear_rewards(ctx, "UnionRequest", list_ready)


def finish_country(ctx, s, name, *, failed=False):
    won = lost = swept = 0
    card = forces(s)[name]
    for _ in range(card.left + 1):
        if not card.left:
            break
        ctx.click(s, f"{name}/Open/ButtonChallenge", f"{card.stage} 剩余 {card.left} 次")
        s = ctx.wait(lambda v: v.modal in (DETAIL, SWEEP) and v.btn(CONFIRM),
                     "势力详情或周回", stable=.2)
        direct = s.modal == SWEEP
        if not direct:
            check_detail(s, card)
        if failed or direct:
            if not direct:
                ctx.click(s, "Popup_ButtonSet2/Button_SkipMode", "战败后改为周回上一关")
                s = ctx.wait(lambda v: v.modal == SWEEP and v.btn(CONFIRM), "周回", stable=.2)
            sweep(ctx, s, card, previous=not direct)
            s = after_attempt(ctx, swept=name)
            swept += card.left
            ctx.log(f"{card.stage} 周回后剩余 0 次")
            break

        failed = not sortie(ctx, s, card)
        s = after_attempt(ctx)
        updated = forces(s).get(name)
        # 实测战败退还次数。用新卡片计数，不能直接用「出击确认」中的预计余额。
        allowed = {card.left - 1, card.left} if failed else {card.left - 1}
        if not updated or updated.left not in allowed:
            raise DailyError(f"{card.stage} 战斗后次数异常，已停下")
        if failed:
            lost += 1
            ctx.log(f"{card.stage} 未通关，仍有 {updated.left} 次")
        else:
            won += 1
        card = updated
    return s, won, lost, swept


def run(ctx):
    s = open_today(ctx)
    order = list(forces(s))
    wins = losses = skipped = 0
    for name in order:
        s, won, lost, swept = finish_country(ctx, s, name)
        wins += won
        losses += lost
        skipped += swept
    if any(c.left for c in forces(s).values()):
        raise DailyError("今日势力任务仍有剩余次数")
    return f"开放 {len(order)} 个势力，胜 {wins} 场，败 {losses} 场，周回 {skipped} 次"

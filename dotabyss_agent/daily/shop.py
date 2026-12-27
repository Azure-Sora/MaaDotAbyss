"""商店只取每日免费礼包，价格、币种和次数均来自当前游戏界面。"""
import re

from . import navigation
from .ui import DailyError, button, center, children, enabled, find, named, text, texts, walk

SHOP = "Footer/BgS1/Button_Shop"
ENTER = "Scene_ShopTop/Button_Shop/Button_Shop"
CONFIRM = "Popup_Confirm_Purchase"
BUY = "Popup_ButtonSet2/Button_Confirm"


def daily_tab(s):
    if s.scene != "Shop" or s.popup:
        return {}
    for sub in walk(s.ui):
        if sub["name"].startswith("SubTabH_"):
            for n in children(sub):
                if texts(n) in (["デイリー"], ["每日"]):
                    return n
    return {}


def free_card(s):
    """商品名是贴图。仅在每日页签选价格为零且唯一的 DMM 商品，进详情后再验名称。"""
    if not find(daily_tab(s), "Selected_Tab"):
        return {}
    matches = []
    for card in walk(s.ui):
        if not re.fullmatch(r"List_Shop(?: \(\d+\))?", card["name"]):
            continue
        b = button(card, "Button_Price", include_disabled=True)
        price = find(b, "RootUI/Parts/DMM")
        if (text(find(price, "TextTitle")) == "DMM" and text(find(price, "Value")) == "0"
                and 145 <= center(b)[1] <= 600):
            matches.append(b)
    return matches[0] if len(matches) == 1 else {}


def remaining(card):
    return text(find(card, "RootUI/Box/PurchaseCount/Count/Value"))


def is_free(s):
    p = find(s.popup, "Box/Contents")
    name = text(find(p, "LineupDetail/TextLineupName"))
    price = find(p, "Normal/Layout/PointSet/Layout")
    return (s.scene == "Shop" and s.modal == CONFIRM
            and name in ("每日免费礼包", "デイリー無料パック")
            and text(find(p, "Normal/Layout/CountSet/Count/Value")) in ("1回", "1次")
            and text(find(price, "TextDMM")) in ("DMM点数", "DMMポイント")
            and text(find(price, "Value")) == "0" and bool(s.btn(BUY)))


def confirm(ctx, s):
    if not is_free(s):
        raise DailyError("无法核实每日免费礼包、剩余 1 次和 DMM 0，已停止购买")
    ctx.click(s, BUY, "确认领取每日免费礼包（DMM 0）")


def open_daily(ctx):
    s = navigation.home(ctx)
    ctx.click(s, SHOP, "进入商店")
    s = ctx.wait(lambda v: v.scene == "Shop" and v.btn(ENTER), "商店入口")
    ctx.click(s, ENTER, "查看商品分类")
    s = ctx.wait(lambda v: v.scene == "Shop" and not v.popup and
                 (daily_tab(v) or len(named(v.ui, "List_ShopTab")) >= 6),
                 "商品分类", stable=.35)
    if not daily_tab(s):
        # 分类名称也是贴图。优先带红点的分类，兼容红点被清除或活动引起的顺序变化。
        tabs = sorted(named(s.ui, "List_ShopTab"), key=lambda n: center(n)[1])
        order = [i for i, n in enumerate(tabs) if named(n, "Badge_Mark")]
        for i in dict.fromkeys([*order, 5, *range(len(tabs))]):
            tabs = sorted(named(s.ui, "List_ShopTab"), key=lambda n: center(n)[1])
            if i >= len(tabs):
                break
            b = button(tabs[i], "Tab1/Button_Tab")
            if not b or not 90 < center(b)[1] < 610:
                continue
            ctx.click(s, b, "查看礼包分类", ray=True)
            s = ctx.wait(lambda v: not v.popup and any(find(n, "Tab1/Selected_Tab") and
                         abs(center(n)[1] - center(b)[1]) < 10 for n in named(v.ui, "List_ShopTab")),
                         "分类切换", stable=.38)
            if daily_tab(s):
                break
    tab = daily_tab(s)
    if not tab:
        raise DailyError("没有找到每日礼包页签")
    if not find(tab, "Selected_Tab"):
        ctx.click(s, button(tab, "Button_Tab"), "切换到每日礼包")
    return ctx.wait(lambda v: find(daily_tab(v), "Selected_Tab") and
                    named(v.ui, "List_Shop"), "每日礼包列表", stable=.45)


def run(ctx):
    from .rewards import received
    s = open_daily(ctx)
    card = free_card(s)
    if not card:
        if named(daily_tab(s), "Badge_Mark"):
            raise DailyError("每日页仍有红点，但未找到唯一的 0 点礼包，已停下")
        return "每日页没有可领的 0 点礼包"
    if remaining(card) in ("0回", "0次"):
        return "免费礼包已领"
    if not enabled(card) or remaining(card) not in ("1回", "1次"):
        raise DailyError("无法核实免费礼包的可领次数")
    ctx.click(s, card, "查看标价 0 点的礼包", ray=True)
    s = ctx.wait(lambda v: v.modal == CONFIRM and v.btn(BUY), "礼包购买详情", stable=.3)
    confirm(ctx, s)
    received(ctx, ctx.wait(lambda v: v.modal == "Popup_Confirm_Received", "免费礼包发奖"))
    ctx.wait(lambda v: find(daily_tab(v), "Selected_Tab") and named(v.ui, "List_Shop")
             and (not free_card(v) or remaining(free_card(v)) in ("0回", "0次")),
             "核实免费礼包已领", stable=.4)
    return "已领每日免费礼包（DMM 0）"

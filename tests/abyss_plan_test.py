"""深渊规划器单测：纯逻辑，不碰设备/模型。python tests/abyss_plan_test.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotabyss_agent.abyss_plan import (
    AbyssLedger, Candidate, effective_erosion_cost, event_order,
    parse_event_desc, pick_code, pick_event, pick_heal, pick_room, pick_treasure,
    room_value, ticket_decision,
)


def led(**kw) -> AbyssLedger:
    base = dict(floor=21, erosion=10, keys=120, coins=50,
                quota={"impact": 3, "rush": 0, "safe": 6, "risk": 0},
                target_floor=30)
    base.update(kw)
    return AbyssLedger(**base)


# ---- 选房 ----
cands = [Candidate("battle", 300, 400, 21), Candidate("elite", 800, 420, 21),
         Candidate("treasure", 600, 380, 21)]
assert pick_room(cands, led()).type == "treasure"
assert pick_room(cands, led(keys=0)).type == "battle"
shop = Candidate("shop", 400, 400, 21)
event = Candidate("event", 500, 400, 21)
assert pick_room(cands + [shop], led(coins=300)) is shop
assert pick_room(cands + [shop], led(coins=299)).type == "treasure"
assert pick_room([shop, cands[1]], led(keys=0)) is shop
assert pick_room([event, cands[0]], led(erosion=195)) is cands[0]
event.exits = ("elite",)
assert pick_room([event, cands[0]], led()).type == "battle"
event.exits = ("battle", "elite")
assert pick_room([event, cands[0]], led()) is cands[0]

# ---- buff 择取 ----
l = led(buffs={"safe": 2})
r = pick_code([{"color": "impact", "power": 400}, {"color": "safe", "power": 400},
               {"color": "risk", "power": 1200}], l, 2)
assert r == ("take", 1), f"缺口最大的 safe 应入选: {r}"

# 冲突对单边拿取：impact 有缺口入选；rush 无缺口跳过
r = pick_code([{"color": "impact", "power": 400}, {"color": "rush", "power": 900}], l, 2)
assert r == ("take", 0), f"impact 按缺口入选: {r}"

# 选项全不在配额内（quota 只有 impact/safe）→ 有余量先重摇
r = pick_code([{"color": "rush", "power": 900}, {"color": "risk", "power": 800}], led(buffs={}), 2)
assert r == ("reroll", None), f"无匹配色且有余量应重摇: {r}"

# 同上但リロール用尽 → 放弃
r = pick_code([{"color": "rush", "power": 900}], led(buffs={}), 0)
assert r == ("skip", None), f"重摇耗尽应放弃: {r}"

r = pick_code([{"color": "impact", "power": 400}], led(buffs={"impact": 3, "safe": 6}), 0)
assert r == ("skip", None), "配额全满应放弃"

# 冲突对同拿：蓝紫都在配额内时照常按缺口拿（同持只互减 combo 计数，不拦码）
l = led(buffs={"safe": 2}, quota={"impact": 3, "rush": 0, "safe": 6, "risk": 4})
r = pick_code([{"color": "risk", "power": 9999}], l, 0)
assert r == ("take", 0), f"冲突对在配额内应照常拿取: {r}"

# 总携带上限：缺口还在但已持满 carry_cap → 放弃
l = led(buffs={"safe": 31}, quota={"impact": 0, "rush": 0, "safe": 40, "risk": 0})
r = pick_code([{"color": "safe", "power": 900}], l, 2)
assert r == ("skip", None), f"满仓应放弃: {r}"

# 同名升级不占额外格子，按总等级补 Combo。满格可升级，满级不得再选。
l = led(buffs={}, carry_cap=1, quota={"safe": 3})
l.grant("护盾", "safe")
dup = {"name": "护盾", "color": "safe", "power": 200}
new = {"name": "新码", "color": "safe", "power": 1000}
assert pick_code([new, dup], l, 1) == ("take", 1)
l.grant("护盾", "safe")
assert l.total_codes() == 1 and l.buffs["safe"] == 2
assert pick_code([dup], l, 1) == ("take", 0)
l.grant("护盾", "safe")
l.grant("护盾", "safe")
assert l.total_codes() == 1 and l.buffs["safe"] == l.levels["护盾"] == 3
assert pick_code([dup, new], l, 0) == ("skip", None)
assert pick_code([dict(dup, level=2)], led(carry_cap=1, slots=1), 0) == ("take", 0)

l = led(buffs={}, quota={"safe": 6, "risk": 0}, slots=2)
l.grant("护盾", "safe", current=2)
assert l.total_codes() == 2 and l.buffs["safe"] == 3 and l.combo("safe") == 3
l.grant("风险", "risk")
assert l.combo("safe") == 2 and l.combo("risk") == 0 and l.total_codes() == 3
l.grant("冲击", "impact")
l.grant("冲锋", "rush")
assert l.combo("rush") == l.combo("impact") == 0

# ---- 回复房 ----
assert pick_heal(led()) == "purify", "默认浄化"
assert pick_heal(led(hp_lost_pct=60)) == "rest", "事件连扣血后休憩"

# ---- 事件：跨 100 不会失败，保血优先，缺省效果的免费离开也参与排序 ----
for erosion in (0, 80, 99, 100, 199, 225):
    options = [{"hp_cost": 10, "code_gain": True},
               {"erosion_cost": 40, "code_gain": True}, {}]
    assert event_order(options, led(erosion=erosion)) == [1, 2, 0]
    assert pick_event(options[:2], led(erosion=erosion)) == 1
assert pick_event([{"hp_cost": 30}, {"hp_cost": 5}], led()) == 1
assert pick_event([{"coin_cost": 105, "item_gain": True},
                   {"coin_cost": 52, "code_gain": True}, {}], led()) == 2
assert pick_event([{"coin_gain": 60}, {}], led()) == 0
p = parse_event_desc("浸食率がMAXまで上昇")
assert p["erosion_unknown"] and effective_erosion_cost(p) == 40
assert pick_event([dict(p, item_gain=True), {}], led()) == 1
assert parse_event_desc("侵食率20％上昇")["erosion_cost"] == 20
assert parse_event_desc("アビスコイン30獲得")["coin_gain"] == 30

for text in ("HP−40%", "HPが40％減少", "扣除40%生命值", "失去40%HP", "生命值减少40％"):
    assert parse_event_desc(text)["hp_cost"] == 40, text
assert parse_event_desc("侵蚀+40")["erosion_cost"] == 40
assert parse_event_desc("消耗10个深渊硬币")["coin_cost"] == 10
assert pick_event([parse_event_desc("特殊なバトル開始"), parse_event_desc("浸食率20上昇")], led()) == 1
# ---- 事件效果解析（26F/28F 勘探 dump 真实样本，rich 标签剥离） ----
for text in ("<color=#ff8232>カオスコード付与</color>", "カオスコードを１個獲得", "获得混沌代码", "赋予一个混沌代码"):
    forced = parse_event_desc(text)
    assert forced["chaos_code"] and not forced["code_gain"], text
    assert pick_event([forced, parse_event_desc("特殊なバトル開始")], led()) == 1
    assert pick_event([forced, parse_event_desc("HP80%減少")], led()) == 0
    assert pick_event([dict(forced, coin_gain=100), {}], led()) == 1
for text in ("カオスコード解除", "消除混沌代码", "アビスコード獲得", "获得深渊代码"):
    assert not parse_event_desc(text)["chaos_code"], text

p = parse_event_desc("<color=#4cf37b>浸食率10減少</color>")
assert (p["erosion_gain"], p["erosion_unknown"]) == (10, False)
p = parse_event_desc("<color=#4cf37b>アビスコード獲得</color>\r\n<color=#ff8232>HP40%減少</color>")
assert p["code_gain"] and p["hp_cost"] == 40
p = parse_event_desc("<color=#4cf37b>アイテム獲得</color>\r\n<color=#ff8232>浸食率20上昇</color>")
assert p["item_gain"] and p["erosion_cost"] == 20
p = parse_event_desc("<color=#ff8232>アビスコイン40個消費</color>\r\n<color=#4cf37b>HP20％回復</color>")
assert p["coin_cost"] == 40 and p["hp_gain"] == 20, "全角％回復也要命中"
assert not p["code_gain"], "アビスコイン≠アビスコード，不可误判拿码"
p = parse_event_desc("<color=#4cf37b>アビスコイン30獲得</color>")
assert not p["code_gain"] and not p["item_gain"]
p = parse_event_desc("<color=#4cf37b>アイテム獲得</color>")
assert p["item_gain"], "物品判定不再依赖串入的 locked『選択』字样"

# ---- 宝箱三选一（2026-09-03 改约：必答题，X 离开会锁死地图） ----
# 卡片模型：key=消耗宝箱钥匙/hp=HP-40%/erosion=浸食+40
# 用户指认（2026-09-03）：宝箱钥匙是局内通货（结算即废），与续关継続券是两种东西
# → 有钥匙必第一顺位用钥匙，HP/侵蚀零代价
tk_key = {"kind": "key", "key_cost": 1, "interactable": True}
tk_hp = {"kind": "hp", "hp_cost": 40, "interactable": True}
tk_er = {"kind": "erosion", "erosion_cost": 40, "interactable": True}
assert pick_treasure([tk_key, tk_hp, tk_er], led(erosion=5)) == 0, "有钥匙无脑用钥匙"
assert pick_treasure([tk_key, tk_hp, tk_er], led(erosion=70)) == 0, "高侵蚀有钥匙也是钥匙"
assert pick_treasure([tk_key, tk_hp, tk_er], led(erosion=70, hp_lost_pct=50)) == 0
# 无钥匙优先侵蚀，即使跨 100 档也避免卖血。
tk_key0 = dict(tk_key, interactable=False)
for erosion in (0, 45, 70, 95, 160, 220):
    assert pick_treasure([tk_key0, tk_hp, tk_er], led(keys=0, erosion=erosion)) == 2
assert pick_treasure([tk_key0, tk_hp], led(keys=0)) == 1
# 只剩钥匙可选（HP/侵蚀全灰的假想异常态）→ 用钥匙
opts_only_key = [{"kind": "key", "key_cost": 1, "interactable": True},
                 {"kind": "hp", "hp_cost": 40, "interactable": False},
                 {"kind": "erosion", "erosion_cost": 40, "interactable": False}]
assert pick_treasure(opts_only_key, led(erosion=5)) == 0
# 全不可选 → 报错
try:
    pick_treasure([{"kind": "hp", "hp_cost": 40, "interactable": False}], led())
    assert False, "全不可选应报错"
except ValueError:
    pass

# ---- 票决策 ----
assert ticket_decision(led(floor=21, target_floor=30)) == "continue"
assert ticket_decision(led(floor=30, target_floor=30)) == "settle"

print("深渊规划器全部单测通过")

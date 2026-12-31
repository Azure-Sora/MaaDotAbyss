"""深渊规划器（docs/research/12）：纯函数决策层——无模型、无设备依赖，可单测。

三权分立中的"大脑"：持整局账本做全部战略决策（选房/选 buff/回复房三选一/
事件拍板/续行票决策）。模型只当眼睛，剧本只当手脚。

刷新版每 100 侵蚀追加一次负面效果，HUD 为准。优先保血、攒币买金袋。
"""
import re
import unicodedata
from dataclasses import dataclass, field
from itertools import combinations

from .routes import SAFE, WEIGHTS

# 四色（游戏内组名：インパクト/ラッシュ/セーフ/リスク）
COLORS = ("impact", "rush", "safe", "risk")

FINAL_FLOOR = 30
GOLD_BAG_PRICE = 300
MIN_BAG_PRICE = 30
ROOM_WEIGHTS = dict(WEIGHTS, boss=12)


# 按楼层依次记录的房型。相同房型的房间先按各自的道路展开，不能跨列串路。
Route = tuple[str, ...]


@dataclass
class Candidate:
    """地图上一个可进入的房间（地图节点的 enterable 标记）。"""
    type: str      # elite/battle/boss/heal/event/shop/treasure
    x: int
    y: int
    floor: int
    visible: bool = True   # 屏内可见；False=视口外（需要横移或通过路径进入）
    btn_path: str | None = None
    exits: tuple[str, ...] = ()  # 沿可见道路推断的下一层房型，未知留空
    routes: tuple[Route, ...] = ()  # 从本房出去的各条路线，不含本房，最远到下一位 Boss
    node_id: int | None = field(default=None, compare=False, repr=False)  # 地图展示用，和屏幕坐标无关


@dataclass
class AbyssLedger:
    """整局账本。er keys coins floor 以 HUD 实测回填；buffs 以拾取事件累加。"""
    floor: int
    erosion: int
    keys: int                 # 宝箱钥匙（局内通货，HUD 实测回填）——开宝箱/少量事件选项专用，
    coins: int                # 与 boss 层续关的継続券是两种东西（用户指认 2026-09-03）
    buffs: dict = field(default_factory=dict)   # 各色总等级，升级也计入 Combo
    quota: dict = field(default_factory=dict)   # color -> 总等级目标
    carry_cap: int = 10        # 两档难度均为 10，持码浮层实测值优先
    target_floor: int = FINAL_FLOOR
    hp_lost_pct: int = 0        # 自上次战斗累计事件扣血（百分比点数）
    grant_ack_pending: str | None = None  # 等待确认的代码名称，避免重复计数
    levels: dict[str, int] = field(default_factory=dict)  # 同名代码共用一格
    slots: int | None = None  # 游戏中 N/M 的 N，不等于总等级
    fallen: int = 0            # 最近战斗仍倒下的角色，跨层保留，休憩或支援复活后更新

    route_plan: dict = field(default_factory=lambda: dict(SAFE, weights=WEIGHTS.copy()))
    elite_floors: set[int] = field(default_factory=set)

    def total_codes(self) -> int:
        if self.slots is not None:
            return self.slots
        return sum(self.buffs.values()) - sum(lv - 1 for lv in self.levels.values())

    def optional_slots(self) -> int:
        """本段按每层自然增加 5 侵蚀估算。预计强制拿码时留一格，升级不占格。"""
        free = self.carry_cap - self.total_codes()
        steps = min(10 - self.floor % 10, max(0, self.target_floor - self.floor))
        reserve = self.erosion % 100 + 5 * steps >= 100
        return max(0, free - int(reserve))

    def grant(self, name: str, color: str, current: int = 0) -> None:
        """确认获得或升级一次。未读到名称的直发奖励也占格，下一次 N/M 再校准。"""
        known = self.levels.get(name, 0)
        old = max(current, known)
        if old >= 3:
            return
        slots = self.total_codes()
        if self.slots is None and not known and current:
            slots += 1  # 从升级卡接手，之前未能读取 N/M
        self.slots = slots + int(old == 0)
        if name:
            self.levels[name] = old + 1
        self.buffs[color] = self.buffs.get(color, 0) + (old + 1 - known)

    def combo(self, color: str) -> int:
        """顶栏奖励条扣去冲突色总等级，持码目标仍按各色等级独立计算。"""
        opposite = {"safe": "risk", "risk": "safe", "impact": "rush", "rush": "impact"}
        return max(0, self.buffs.get(color, 0) - self.buffs.get(opposite[color], 0))

    def deficit(self, color: str) -> int:
        return self.quota.get(color, 0) - self.buffs.get(color, 0)


def _value(kind, coins, keys, hurt, plan=SAFE):
    weights = plan["weights"]
    if kind == "shop" and plan["coins"] and coins >= GOLD_BAG_PRICE:
        return weights["gold"]
    if kind == "treasure" and plan["keys"] and keys > 0:
        return weights["keyed"]
    if kind == "heal" and hurt:
        return weights["hurt"]
    return weights.get(kind, ROOM_WEIGHTS.get(kind, -1))


def room_value(c: Candidate, led: AbyssLedger) -> int:
    return _value(c.type, led.coins, led.keys, bool(led.hp_lost_pct or led.fallen), led.route_plan)


def _priority(route, led, floor):
    plan = led.route_plan
    past = {n for n in led.elite_floors if floor // 10 * 10 < n <= floor}
    upcoming = {i for i, k in enumerate(route, floor + 1) if k == "elite"}
    count = len(upcoming)
    mode = "avoid" if led.fallen and plan["retreat"] else plan["mode"]
    excess = max(0, count - max(0, plan["limit"] - len(past))) if plan["limit"] else 0
    pairs = sum(n - 1 in past or n - 1 in upcoming for n in upcoming) if plan["consecutive"] else 0
    revive = bool(led.fallen and plan["revive"] and route and route[0] == "heal")
    return (-count if mode == "avoid" else 0, revive, -excess, -pairs, count if mode == "most" else 0)


def _complete(route: Route, floor: int) -> bool:
    return bool(route and route[-1] == "boss" and len(route) == 10 - floor % 10
                and "unknown" not in route)


def _route_rank(route: Route, led: AbyssLedger, floor: int) -> tuple:
    """整段比较风险与偏好。相对普通战斗计分，沿途扣除钥匙和金袋预算。"""
    plan = led.route_plan
    keys, coins, hurt = led.keys, led.coins, bool(led.hp_lost_pct or led.fallen)
    score = 0
    last_shop, gold = None, False
    fought = False
    for i, kind in enumerate(route, floor + 1):
        if kind == "boss":
            break  # 每条完整路径的终点相同
        score += _value(kind, coins, keys, hurt, plan) - plan["weights"]["battle"]
        if kind == "treasure" and keys:
            keys -= 1
        elif kind == "shop":
            # 战斗后可能攒到小袋的钱。绝不把预期收入加入金袋预算或实购余额。
            if coins >= MIN_BAG_PRICE or fought:
                last_shop, gold = i, coins >= GOLD_BAG_PRICE
            if coins >= GOLD_BAG_PRICE:
                coins -= GOLD_BAG_PRICE
            fought = False
        elif kind in ("battle", "elite", "heal"):
            hurt = False
            fought = fought or kind in ("battle", "elite")

    if plan["last"] and last_shop and floor < led.target_floor <= floor + 10:
        # 最后一段只奖一次购物机会。同等风险下更靠近归还层的店能花掉更多战利金。
        # 金袋已有基础加分，普通末店额外奖励一次花完余款的机会。
        score += (6 if gold and plan["coins"] else 10) + max(0, 4 - (led.target_floor - last_shop))
    return _priority(route, led, floor), score, -route.count("event")


def ranked_routes(candidates: list[Candidate], led: AbyssLedger):
    """每次进房前用最新 HUD 重算。看不到 Boss 时只用已知出口，不把断路当捷径。"""
    if not candidates:
        raise ValueError("没有候选房间")

    def rank(c):
        routes = [(c.type, *tail) for tail in c.routes or ((),)]
        complete = [r for r in routes if _complete(r, led.floor)]
        if complete:
            ranked = ((_route_rank(r, led, led.floor), r) for r in complete)
            value, route = max(ranked, key=lambda pair: pair[0])
        else:
            exits = c.exits or tuple(r[1] for r in routes if len(r) > 1)
            forced = bool(exits) and all(kind == "elite" for kind in exits)
            seek = led.route_plan["mode"] == "most" and not (led.fallen and led.route_plan["retreat"])
            if seek and "elite" in exits and not (led.route_plan["limit"] or led.route_plan["consecutive"]):
                forced = True
            route = (c.type, "elite") if forced else (c.type,)
            points = room_value(c, led)
            if forced and led.route_plan["mode"] == "score":
                points += led.route_plan["weights"]["elite"] - led.route_plan["weights"]["battle"]
            near_end = 1 < led.target_floor - led.floor <= 4
            can_shop = led.coins >= (MIN_BAG_PRICE if near_end else GOLD_BAG_PRICE)
            if led.route_plan["last"] and c.type == "shop" and can_shop and near_end:
                points += 10
            elif (("shop" in exits and can_shop and led.route_plan["coins"])
                  or ("treasure" in exits and led.keys and led.route_plan["keys"])):
                points += 1
            value = (_priority(route, led, led.floor), points - led.route_plan["weights"]["battle"],
                     -route.count("event"))
        return (*value, room_value(c, led), c.visible, -c.y), c, route

    return sorted(map(rank, candidates), key=lambda result: result[0], reverse=True)


def plan_route(candidates: list[Candidate], led: AbyssLedger) -> tuple[Candidate, Route]:
    return ranked_routes(candidates, led)[0][1:]


def decisions(candidates, led, *, ranked=None):
    rows = ranked if ranked is not None else ranked_routes(candidates, led)
    plan = led.route_plan
    reasons = ["少打精英", "优先复活", "限制每段精英", "避免连战", "多打精英"]
    reason = "仅有一条路"
    if len(rows) > 1:
        first, second = rows[0][0], rows[1][0]
        reason = next((why for why, a, b in zip(reasons, first[0], second[0]) if a != b),
                      "综合收益" if first[1] != second[1] else "同分择优")
    if led.fallen and plan["retreat"]:
        reason = "减员避险 · " + reason
    return dict(name=plan["name"], key=plan["id"], floor=led.floor+1, reason=reason,
                rows=[dict(id=c.node_id, route=list(r), complete=_complete(r, led.floor),
                           score=value[1] + (len(r)-1 if _complete(r, led.floor) else 1)*plan["weights"]["battle"])
                      for value, c, r in rows])


def pick_room(candidates: list[Candidate], led: AbyssLedger) -> Candidate:
    return plan_route(candidates, led)[0]


def spend_down(led: AbyssLedger, floor: int, routes: tuple[Route, ...]) -> bool:
    """以正在购物的层为起点。目标段按当前方案看不到下一家店时，取消 300 币预留。"""
    remaining = led.target_floor - floor
    if not 0 < remaining < 10:
        return False
    complete = [r for r in routes if _complete(r, floor)]
    if complete:
        best = max(complete, key=lambda r: _route_rank(r, led, floor))
        return "shop" not in best
    # 地图不全不能断定早期店就是最后一家。临近归还才启用短视野兜底。
    return remaining <= 3 and not any("shop" in r for r in routes)


# ---- buff 弹窗（N 选 1） -----------------------------------------------------

def pick_code(options: list[dict], led: AbyssLedger, rerolls_left: int) -> tuple[str, int | None]:
    """返回 ("take", 选项下标) | ("reroll", None) | ("skip", None)。

    options: [{"color": impact/rush/safe/risk, "power": 战力增量数字}]
    优先填总等级缺口，同缺口优先升级，再看战力。满仓只接受同名升级。
    冲突对（黄红/蓝紫）同持只互减各自 combo 计数、不禁止同拿——配额为准
    （刷对应色技能点本就需要冲突对同拿，2026-09-09 用户指正，旧版误拦）。
    """
    full = not led.optional_slots()
    scored = []
    for i, opt in enumerate(options):
        c = opt["color"]
        level = max(led.levels.get(opt.get("name"), 0), opt.get("level", 0))
        if level >= 3 or (full and not level):
            continue
        # 配额控制新增代码，已有目标色升到三级不额外占格。
        if led.deficit(c) <= 0 and not (level and led.quota.get(c, 0)):
            continue
        scored.append((max(0, led.deficit(c)), bool(level), int(opt.get("power", 0)), i))
    if scored:
        scored.sort(reverse=True)
        return ("take", scored[0][-1])
    if not full and rerolls_left > 0 and any(led.deficit(c) > 0 for c in COLORS):
        return ("reroll", None)  # 配额未满足而选项都不合适——重摇有机会摇出需要的色
    return ("skip", None)


def pick_shop_code(offers: list[dict], led: AbyssLedger) -> dict | None:
    """金袋优先后，仅用超出下一只金袋预算的余额补目标色。"""
    choices = []
    for offer in offers:
        if not offer.get("code") or offer.get("sold") or not offer.get("color"):
            continue
        if not 0 < offer["price"] <= led.coins - GOLD_BAG_PRICE:
            continue
        deficit = led.deficit(offer["color"])
        level = led.levels.get(offer["name"], 0)
        if deficit <= 0 or level >= 3 or (not level and not led.optional_slots()):
            continue
        choices.append(offer)
    return min(choices, key=lambda o: (-led.deficit(o["color"]),
                                       o["name"] not in led.levels, o["price"]), default=None)


def pick_last_purchase(offers: list[dict], led: AbyssLedger, *, floor: int | None = None) -> dict | None:
    """最后一家店，先买能负担的最高档装备袋，再从其余货品中拼出最少的余款。"""
    available = [o for o in offers if not o.get("sold") and o.get("buyable", True)
                 and 0 < o["price"] <= led.coins]
    bags = [o for o in available if o.get("bag") or o.get("gold_bag")]
    if bags:
        return max(bags, key=lambda o: o["price"])

    # 只剩道具和已定色的代码。花费相同时，优先补目标色，再选常规道具。
    goods = [o for o in available if o.get("item") or (
        o.get("code") and o.get("color") and led.levels.get(o["name"], 0) < 3)]
    free = led.optional_slots()
    # 只剩归还层 Boss 时，钥匙已无开箱机会，不让它挤掉能带走的道具和可用代码。
    before_return = (led.floor if floor is None else floor) + 1 == led.target_floor

    def spare_key(offer):
        return before_return and offer.get("item") and offer["name"].endswith(("鍵", "钥匙", "鑰匙"))

    best, choice = (0, 0, 0, 0), None
    for count in range(1, len(goods) + 1):
        for bundle in combinations(goods, count):
            cost = sum(o["price"] for o in bundle)
            codes = [o for o in bundle if o.get("code")]
            if cost > led.coins or sum(o["name"] not in led.levels for o in codes) > free:
                continue
            usable = cost - sum(o["price"] for o in bundle if spare_key(o))
            rank = (usable, cost, sum(led.deficit(o["color"]) > 0 for o in codes), -len(codes))
            if rank > best:
                best = rank
                choice = next((o for o in bundle if not spare_key(o)), bundle[0])
    return choice


# ---- 侵蚀与回复房 -------------------------------------------------------------

def _debuff_rank(desc: str) -> tuple:
    """先保生存。只损失输出的选项优于未知效果，最后才考虑会多挨伤害的选项。"""
    text = unicodedata.normalize("NFKC", _RICH_TAG.sub("", desc or ""))
    text = re.sub(r"\s+", "", text).upper()
    side = re.search(r"我方|己方|友方|味方|自軍|自陣|自パーティ|仲間|敌|敵|エネミー", text)
    enemy = bool(side and side[0] in ("敌", "敵", "エネミー"))
    # 「暴击抗性」不是暴击增益，「无视防御」也不是防御增益。先分离这些复合词。
    effects = re.sub(r"(?:无视|無視)防[御禦]|防[御禦]力?(?:穿透|貫通|贯通|無視)", "穿透", text)
    effects, defense = re.subn(
        r"防[御禦]|护甲|護甲|生命|HP|体力|(?:暴[击擊]|会心|クリティカル)?(?:抗性|耐性|抵抗)|"
        r"护盾|護盾|屏障|バリア|シールド|被ダメージ|受けるダメージ|被伤|受伤|"
        r"(?:承受|受到)[^，。、]{0,8}[伤傷]害|[被受](?:暴[击擊]|会心|クリティカル)|"
        r"减伤|減傷|减免|減免|ダメージ(?:軽減|カット)|回避|格挡|格擋", "", effects)
    healing = re.search(r"回復|回复|恢复|治疗|治療|吸血|再生", effects)
    offense = re.search(r"攻[撃击擊]|攻速|暴[击擊]|会心|クリティカル|与ダメージ|造成|增伤|增傷|"
                        r"命中|穿透|貫通|贯通", effects)
    if not defense and re.search(r"伤害|傷害|ダメージ", effects):
        offense = True
    pct = max((float(x) for x in re.findall(r"(\d+(?:\.\d+)?)%", text)), default=100)
    if side:
        if (enemy and offense) or (not enemy and defense):
            return 3, pct, not enemy
        if not enemy and healing:
            return 2, pct, False
        if (enemy and (defense or healing)) or (not enemy and offense):
            return 0, enemy, pct
    return 1, pct, False


def pick_debuff(options: list[dict]) -> int:
    """侵蚀强制三选一。战力为零的强化敌方卡也要按实际效果比较。"""
    return min(range(len(options)), key=lambda i: _debuff_rank(options[i].get("desc")))


def pick_heal(led: AbyssLedger) -> str:
    return "rest" if led.fallen or led.hp_lost_pct else "purify"


UNKNOWN_EROSION_COST = 40
_RICH_TAG = re.compile(r"<[^>]+>")
_HALF_FULL = {"％": "%"}   # 实测 'HP20％回復'（全角）与 'HP40%減少'（半角）并存


def parse_event_desc(desc: str) -> dict:
    """事件效果标签 → 结构化代价/收益（纯函数，可单测）。

    树文本自带 rich text 颜色标签（数字常被标签包着），先剥离再匹配。
    含「浸食」关键词却解析不出任何侵蚀数字 → erosion_unknown=True（文案变体
    如「浸食率がMAXまで上昇」），调用方必须按 UNKNOWN_EROSION_COST 保守处理，
    绝不可当 0。
    """
    d = _RICH_TAG.sub("", desc).replace("侵蝕", "浸食").replace("侵食", "浸食").replace("侵蚀", "浸食")
    for k, v in _HALF_FULL.items():
        d = d.replace(k, v)
    def amount(*patterns):
        for pattern in patterns:
            m = re.search(pattern, d, re.I)
            if m:
                return int(m[1])
        return 0

    erosion = r"浸食率?\s*(?:が|を)?\s*"
    health = r"(?:HP|生命值?|血量|体力)\s*(?:が|を)?\s*"
    number = r"\s*(\d+)\s*%?\s*"
    up = r"(?:上昇|増加|增加|上升|提升|\+|＋)"
    down = r"(?:減少|减少|降低|下降|消耗|扣除|损失|失去|[-−－])"
    heal = r"(?:回復|恢复|回复)"
    ec = amount(erosion + number + up, erosion + up + number)
    eg = amount(erosion + number + down, erosion + down + number)
    hp = amount(health + number + down, health + down + number, down + number + health)
    hp_gain = amount(health + number + heal, health + heal + number, heal + number + health)

    def resource(name, verb):
        # 效果行可能只翻译道具名，或把动词移到数量前。不要把下一项的数字记到上一项。
        qty = r" *(\d+) *[個个枚把]? *"
        start = r"(?:^|[\r\n，,、])\s*"
        return amount(name + qty + verb, verb + qty + name, start + verb + " *" + name + qty,
                      start + name + " *" + verb + qty)

    currency = r"(?:コイン|深渊币|(?:深渊)?(?:硬币|金币))"
    key = r"(?:ナゾの鍵|(?:神秘)?钥匙)"
    gain, spend = r"(?:獲得|获得)", r"(?:消費|消耗)"
    chance = re.search(r"成功(?:確率|概率|几率|機率|率)\s*[:：]?\s*(\d{1,3})\s*%", d)
    # 实测「カオスコード付与」会直接塞入随机负面码，没有侵蚀三选一的机会。
    compact = re.sub(r"\s+", "", unicodedata.normalize("NFKC", d))
    chaos = bool(re.search(r"カオスコードを?(?:\d+個)?(?:付与|獲得)|"
                           r"(?:获得|獲得|赋予|賦予|附加)(?:[一\d]+[个個张張])?混沌代[码碼]|"
                           r"混沌代[码碼](?:付与|赋予|获得|\+1)", compact))
    return {
        "chaos_code": chaos,
        "success_pct": int(chance[1]) if chance and int(chance[1]) <= 100 else None,
        "coin_gain": resource(currency, gain), "coin_cost": resource(currency, spend),
        "key_gain": resource(key, gain), "key_cost": resource(key, spend),
        "hp_cost": hp, "hp_gain": hp_gain,
        "erosion_cost": ec, "erosion_gain": eg,
        # 'アビスコイン30獲得' 含「コ」但不含「コード」——不可用 'コ' in d 判拿码
        "code_gain": not chaos and ("コード" in d or "代码" in d) and bool(re.search(gain, d)),
        "item_gain": bool(re.search(r"(?:アイテム|道具)(?:獲得|获得)|获得(?:道具|物品)", compact)),
        "special_battle": "特殊なバトル開始" in d or "特殊战斗" in d,
        "erosion_unknown": ("浸食" in d) and not ec and not eg,
    }


def effective_erosion_cost(o: dict) -> int:
    """侵蚀代价的保守视图：unknown 按 UNKNOWN_EROSION_COST 计，负值当 0。"""
    c = int(o.get("erosion_cost", 0) or 0)
    if o.get("erosion_unknown") and c <= 0:
        return UNKNOWN_EROSION_COST
    return max(0, c)


def _can_use_event_key(led: AbyssLedger, routes: tuple[Route, ...]) -> bool:
    """事件房的后续路径不含本层。只在能看到归还层时下调无处开箱的钥匙收益。"""
    floor = led.floor + 1
    if not (0 < led.target_floor - floor < 10 and routes and all(_complete(r, floor) for r in routes)):
        return True
    best = max(_priority(r, led, floor) for r in routes)
    return any("treasure" in r and _priority(r, led, floor) == best for r in routes)


def event_score(o: dict, led: AbyssLedger, *, routes: tuple[Route, ...] = ()) -> float:
    """同等血量代价下比较收益。侵蚀跨档会多选一次负面效果，但不会终止探索。"""
    cost = effective_erosion_cost(o)
    gain = min(led.erosion, o.get("erosion_gain", 0))
    crosses = (led.erosion % 100 + cost - gain) // 100
    score = -0.5 * cost - 15 * max(0, crosses) + 0.5 * gain
    if o.get("erosion_unknown"):
        score -= 50
    if o.get("special_battle"):
        score -= 25
    if o.get("success_pct") is not None:
        # 轮盘只标成功率，失败会强塞混沌代码。可免费离开时不把这种选项当无代价。
        score -= 100 - o["success_pct"]
    if o.get("code_gain") and any(
            led.deficit(c) > 0 for c in COLORS):
        score += 45
    if o.get("item_gain"):
        score += 40
    score += o.get("hp_gain", 0)
    if o.get("key_gain") and not led.keys and _can_use_event_key(led, routes):
        score += 35 * o["key_gain"]
    score += o.get("coin_gain", 0) - o.get("coin_cost", 0)
    return score


def event_order(options: list[dict], led: AbyssLedger, *, routes: tuple[Route, ...] = ()) -> list[int]:
    """先保血。同等扣血时，宁可进特殊战斗，也不要被直接塞入混沌代码。"""
    return sorted(range(len(options)), key=lambda i: (
        options[i].get("hp_cost", 0), bool(options[i].get("chaos_code")),
        -event_score(options[i], led, routes=routes)))


def pick_event(options: list[dict], led: AbyssLedger, *, routes: tuple[Route, ...] = ()) -> int:
    return event_order(options, led, routes=routes)[0]


def pick_treasure(options: list[dict], led: AbyssLedger) -> int:
    """可选性以弹窗为准，优先用钥匙，其次侵蚀，最后扣血。"""
    priority = {"key": 0, "erosion": 1, "hp": 2}
    return min((i for i, o in enumerate(options)
                if o.get("interactable") and o.get("kind") in priority),
               key=lambda i: priority[options[i]["kind"]])


def ticket_decision(led: AbyssLedger) -> str:
    """"continue"（续行，倍率默认 1 倍）| "settle"（帰還する 结算）。"""
    return "continue" if led.floor < min(FINAL_FLOOR, led.target_floor) else "settle"

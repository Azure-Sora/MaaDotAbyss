"""旧版深渊的规划规则。侵蚀达到 100 会失败，按持码数量分配配额。"""
from dataclasses import dataclass, field

from .abyss_plan import (COLORS, Candidate, effective_erosion_cost, parse_event_desc)

# 沿用旧版界面可设置的楼层范围。已解锁检查点以游戏选择页为准。
MAX_TARGET = 200
CHECKPOINTS = (1, *range(10, 101, 10))
ROOM_WEIGHTS = {"elite": 10, "event": 6, "battle": 4, "treasure": 1,
                "shop": 0, "boss": 8, "heal": 0}


@dataclass
class AbyssLedger:
    """整局账本。er keys coins floor 以 HUD 实测回填；buffs 以拾取事件累加。"""
    floor: int
    erosion: int
    keys: int                 # 宝箱钥匙（局内通货，HUD 实测回填）——开宝箱/少量事件选项专用，
    coins: int                # 与 boss 层续关的継続券是两种东西（用户指认 2026-09-03）
    buffs: dict = field(default_factory=dict)   # color -> count
    quota: dict = field(default_factory=dict)   # color -> 目标数量
    carry_cap: int = 31        # 总携带上限：基础 31，随科技树提升（GUI 可设）
    target_floor: int = 30
    hp_lost_pct: int = 0        # 自上次战斗累计事件扣血（百分比点数）
    hp_budget_pct: int = 30     # 两场战斗之间允许的累计扣血
    erosion_safe: int = 80      # 侵蚀安全线（到线回复房价值飙升）
    grant_ack_pending: str | None = None  # 弹窗拿码后待获得页消费（防重复计数，非规划态）
    held_extra: int = 0         # 续局恢复时未定位到色的持码余量（总数真值-分色实读；
                                # 虚拟列表末行 1-4 个不可知）——只进 total_codes 的
                                # 满仓判定，不参与分色缺口；分色真值回填后清零

    def total_codes(self) -> int:
        return sum(self.buffs.values()) + self.held_extra

    def deficit(self, color: str) -> int:
        return self.quota.get(color, 0) - self.buffs.get(color, 0)

    def hp_budget_left(self) -> int:
        return max(0, self.hp_budget_pct - self.hp_lost_pct)

    def grant(self, name: str, color: str, current: int = 0) -> None:
        # 旧版同名拾取也独立计数。
        self.buffs[color] = self.buffs.get(color, 0) + 1



def erosion_step(buff_counts: dict, second_blue: bool = False) -> int:
    """预估进一层的侵蚀增量（可为负）。账面值永远以 HUD 为准。"""
    r = 5
    if buff_counts.get("safe", 0) >= 5:
        r -= 5                      # 5 蓝 Combo
    if second_blue:
        r -= 5                      # 另一同效果蓝码（勘探确认具体码后启用）
    if buff_counts.get("risk", 0) >= 5:
        r += 5                      # 紫 Combo
    return r


def room_value(c: Candidate, led: AbyssLedger) -> float:
    v = ROOM_WEIGHTS.get(c.type, 1.0)
    if c.type == "heal":
        # 动态价值：安全线以上飙升；projected 超硬顶则近乎必选
        projected = led.erosion + erosion_step(led.buffs)
        if led.erosion >= led.erosion_safe:
            v = 20.0
        elif projected >= 100 - 10:
            v = 50.0
        else:
            v = 2.0
    elif c.type == "event" and led.erosion >= led.erosion_safe - 20:
        # 高侵蚀时事件房降权：事件强制选一项，常含侵蚀/扣血代价（41F 事故：
        # 侵蚀 60 仍进事件房连吃 +20）。此区间战斗/回复优先，事件让位。
        v = min(v, 2.0)
    return v


def pick_room(candidates: list[Candidate], led: AbyssLedger) -> Candidate:
    """候选贪心：价值最大者平手取先出现。候选来自箭头/光圈识别。"""
    if not candidates:
        raise ValueError("没有候选房间")
    return max(candidates, key=lambda c: (room_value(c, led), -c.y))


def pick_code(options: list[dict], led: AbyssLedger, rerolls_left: int) -> tuple[str, int | None]:
    """返回 ("take", 选项下标) | ("reroll", None) | ("skip", None)。

    options: [{"color": impact/rush/safe/risk, "power": 战力增量数字}]
    规则：配额缺口最大的色优先 → 同色内战力增量最高；全不合适→有余量先
    リロール；配额全满不拿（受け取らない），不追求溢出。
    冲突对（黄红/蓝紫）同持只互减各自 combo 计数、不禁止同拿——配额为准
    （刷对应色技能点本就需要冲突对同拿，2026-09-09 用户指正，旧版误拦）。
    """
    if led.total_codes() >= led.carry_cap:
        return ("skip", None)
    scored = []
    for i, opt in enumerate(options):
        c = opt["color"]
        if led.deficit(c) <= 0:
            continue
        scored.append((led.deficit(c), int(opt.get("power", 0)), i))
    if scored:
        scored.sort(reverse=True)
        return ("take", scored[0][2])
    if rerolls_left > 0 and any(led.deficit(c) > 0 for c in COLORS):
        return ("reroll", None)  # 配额未满足而选项都不合适——重摇有机会摇出需要的色
    return ("skip", None)


def pick_heal(led: AbyssLedger) -> str:
    """浄化(侵蚀-30) / 休憩(HP+30%) / 変換(换码)。默认浄化——侵蚀只涨不跌。"""
    if led.hp_lost_pct >= 50:
        return "rest"      # 战斗基本回满血，走到这一步说明事件连续扣血且没打战斗
    return "purify"


def event_score(o: dict, led: AbyssLedger) -> float:
    """事件选项打分（pick_event 内部用；锁定了 HP/侵蚀硬约束后也可单独比较选项）。"""
    s = 0.0
    if o.get("code_gain") and any(led.deficit(c) > 0 for c in COLORS):
        s += 100.0
    if o.get("item_gain"):
        s += 40.0
    if o.get("hp_gain"):
        s += 0.5 * o["hp_gain"]
    if o.get("erosion_gain"):
        s += 30.0 + o["erosion_gain"]
    s -= 2.0 * effective_erosion_cost(o)
    s -= 0.5 * o.get("coin_cost", 0)
    return s


def pick_event(options: list[dict], led: AbyssLedger) -> int:
    """事件必须选一项（X 不可跳过）。返回选项下标。

    options: [{"hp_cost": 扣血%, "erosion_cost": 侵蚀+, "erosion_gain": 侵蚀-,
               "hp_gain": 回血%, "code_gain": bool, "item_gain": bool,
               "coin_cost": int, "erosion_unknown": bool}]
    三级过滤（2026-09-03 收紧——41F 侵蚀 60 时连选两个 +侵蚀事件直接爆线）：
    - HP 代价 ≤ 战斗间剩余预算（战斗后清零——战斗基本回满，唯一死法是事件连扣归零）；
    - 侵蚀投影 < 100 硬顶（暴毙线，无可协商）；
    - 侵蚀安全线：有侵蚀代价的选项，投影 ≥ erosion_safe（默认 80）即不可行——
      安全线以上只留给「到线回复房价值飙升」的被动兜底，绝不主动吃侵蚀贴线。
    另：erosion_unknown（效果文案读不懂，如「浸食率がMAXまで上昇」）直接排除——
    41F 教训：读不懂的卡连收益描述都可能是错的，不做低侵蚀赌博；least-bad 兜底。
    通过过滤后按 event_score 打分；
    全不可行时 least-bad：先保 HP 再看侵蚀（事件强制选择，必须有产出）。
    """
    def projected_erosion(o: dict) -> int:
        return led.erosion - o.get("erosion_gain", 0) + effective_erosion_cost(o)

    def cost(o: dict) -> int:
        return effective_erosion_cost(o)

    feasible = [i for i, o in enumerate(options)
                if o.get("hp_cost", 0) <= led.hp_budget_left()
                and projected_erosion(o) < 100
                and not (cost(o) > 0 and projected_erosion(o) >= led.erosion_safe)
                and not o.get("erosion_unknown")]
    if feasible:
        return max(feasible, key=lambda i: event_score(options[i], led))
    # 全不可行（逼近死局）：先保 HP 再看侵蚀
    return min(range(len(options)),
               key=lambda i: (options[i].get("hp_cost", 0),
                              cost(options[i])))


def event_order(options: list[dict], led: AbyssLedger) -> list[int]:
    """先应用旧版侵蚀及血量预算，再在可用卡片中选择。"""
    remaining = list(range(len(options)))
    order = []
    while remaining:
        idx = pick_event([options[i] for i in remaining], led)
        order.append(remaining.pop(idx))
    return order


def pick_treasure(options: list[dict], led: AbyssLedger) -> int:
    """宝箱开箱方式三选一（消耗钥匙-1 / HP-40% / 浸食+40）——必答题。
    2026-09-03 实测改约：X 离开=弹窗关而房不完成，Front 层候选全锁且弹窗不重弹
    （候选 0 卡死），唯一出路是选卡+確定。

    options: [{"kind": "key"|"hp"|"erosion", "key_cost"/"hp_cost"/"erosion_cost":
               int, "interactable": bool}]，返回选项下标。
    奖励是垃圾（选房权重垫底），本决策纯止损——挑伤最轻的出门方式：
    1. 钥匙：局内宝箱钥匙（HUD 实测回填），开宝箱/少量事件选项专用，结算即废；
       与 boss 层续关的継続券是两种东西（用户指认 2026-09-03）——有就优先烧，
       HP/侵蚀零代价，白嫖局内通货；
    2. HP 且战后缓冲够（hp_lost_pct+cost ≤ 60，进下一战 ≥40% 血）——战斗回满，
       HP 是可再生成本，永久性代价（侵蚀）能省则省；
    3. 侵蚀投影 < 安全线（与事件同规则：绝不主动吃侵蚀贴线）；
    4. 侵蚀投影 < 100（越线但未暴毙——到线回复房价值飙升，有兜底）；
    5. HP 兜底（血线赌战斗）；6. 硬着头皮选第一个可选卡。
    """
    feas = [i for i, o in enumerate(options) if o.get("interactable")]
    if not feas:
        raise ValueError("宝箱没有可选卡")

    def cost(o: dict, kind: str) -> int:
        return int(o.get(f"{kind}_cost", 0) or 0)

    def by_kind(kind: str) -> list[int]:
        return [i for i in feas if options[i].get("kind") == kind]

    key_ok = by_kind("key")
    if key_ok:
        return key_ok[0]
    for i in by_kind("hp"):
        if led.hp_lost_pct + cost(options[i], "hp") <= 60:
            return i
    for i in by_kind("erosion"):
        if led.erosion + cost(options[i], "erosion") < led.erosion_safe:
            return i
    for i in by_kind("erosion"):
        if led.erosion + cost(options[i], "erosion") < 100:
            return i
    if by_kind("hp"):
        return by_kind("hp")[0]
    return feas[0]


def pick_shop_code(offers: list[dict], led: AbyssLedger) -> dict | None:
    """旧版按缺口和价格买码，无金袋预留。"""
    if led.total_codes() >= led.carry_cap:
        return None
    choices = [o for o in offers if o.get("code") and not o.get("sold")
               and o.get("color") and led.deficit(o["color"]) > 0
               and 0 < o["price"] <= led.coins]
    return min(choices, key=lambda o: (-led.deficit(o["color"]), o["price"]), default=None)


def ticket_decision(led: AbyssLedger) -> str:
    """"continue"（续行，倍率默认 1 倍）| "settle"（帰還する 结算）。"""
    return "continue" if led.floor < led.target_floor else "settle"

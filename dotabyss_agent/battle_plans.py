"""连锁策略的本地数据和决策。只根据可见的战况做选择，不接触设备或编队。"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Callable


class BattleStrategy(str, Enum):
    AUTO = "auto"
    COLLAPSE = "collapse"

    @property
    def label(self):
        return "自动战斗" if self is self.AUTO else "崩坏连打"


SLOTS = {"assist": "支援", "back": "后排", "front": "前排"}
SCOPES = {"all": "全部战斗", "battle": "普通房", "boss": "Boss 房", "elite": "精英房",
          "event": "事件战", "intercept": "迎击战", "forces": "势力任务", "expedition": "探索队"}
MAX_RULES = 24
MAX_CONDITIONS = 24


@dataclass(frozen=True)
class Crystal:
    slot: str
    name: str
    cost: int
    members: int
    effect: str
    aliases: tuple[str, ...] = ()

    def matches(self, preview: str) -> bool:
        # 只取标题结尾完整的技能名，避免误认带相同词的另一颗水晶。
        name = preview.strip()
        match = re.search(r"(?:【([^【】]+)】|\[([^\[\]]+)\])$", name)
        if match:
            name = (match[1] or match[2]).strip()
        return name == self.name or name in self.aliases


# 来自编队的原价、人数上限和技能类型。强度随研究等级而变，实际消耗每次看战斗标价。
CRYSTALS = {
    "heal": Crystal("assist", "回复", 3, 2, "为全队恢复生命", ("回復",)),
    "vigor": Crystal("assist", "活力", 5, 3, "提升全队攻击力和防御力"),
    "revive": Crystal("assist", "复活", 6, 3, "随机复活一名队友并治疗全队", ("復活", "蘇生")),
    "cleanse": Crystal("assist", "解除", 4, 3, "治疗全队并随机清除一个异常状态"),
    "defense": Crystal("back", "金刚", 3, 2, "提升全队防御力", ("金剛",)),
    "collapse": Crystal("back", "崩坏", 4, 4, "攻击全体敌人并降低防御力", ("崩壊", "崩壞")),
    "void": Crystal("back", "虚空", 4, 4, "攻击全体敌人并提升其受到的伤害", ("虛空",)),
    "poison": Crystal("back", "猛毒", 5, 5, "攻击全体敌人并施加中毒"),
    "smash": Crystal("front", "破坏", 3, 2, "攻击全体敌人", ("破壊", "破壞")),
    "power": Crystal("front", "刚力", 5, 5, "提升全队攻击力", ("剛力",)),
    "gale": Crystal("front", "烈风", 3, 4, "攻击并击退全体敌人", ("烈風",)),
}


def _integer(value, lo, hi, field):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError(f"{field}应为 {lo} 至 {hi} 的整数")


def _choice(value, choices, field):
    if not isinstance(value, str) or value not in choices:
        raise ValueError(f"{field}无效")


@dataclass(frozen=True)
class ConditionSpec:
    name: str
    unit: str = ""
    minimum: int = 0
    maximum: int | str = 0
    default: int = 0
    op: str = ""


# 比较方向、初值与上下限由编辑器和策略校验共用。固定语义的条件没有可选比较符。
CONDITIONS = {
    "lowest": ConditionSpec("最低血量", "%", 1, 100, 50, "le"),
    "average": ConditionSpec("平均血量", "%", 1, 100, 70, "le"),
    "fallen": ConditionSpec("倒下人数", "人", 0, 10, 1, "ge"),
    "shield": ConditionSpec("紫盾中"),
    "before": ConditionSpec("首次开盾前"),
    "last": ConditionSpec("剩余时间", "秒", 1, 999, 10, "le"),
    "mana": ConditionSpec("当前能量", "点", 0, 10, 6, "ge"),
    "members": ConditionSpec("参与人数", "人", 1, "members", 3, "ge"),
    "discount": ConditionSpec("费用降低"),
    "cut": ConditionSpec("降费至少", "点", 1, "cost", 3),
    "max": ConditionSpec("当前费用 ≤", "点", 0, "cost", 0),
}
PRICE_CONDITIONS = ("discount", "cut", "max")


@dataclass(frozen=True)
class Condition:
    kind: str
    value: int = 0
    op: str = ""

    def check(self, crystal: Crystal):
        _choice(self.kind, CONDITIONS, "触发条件")
        spec = CONDITIONS[self.kind]
        _choice(self.op, ("le", "ge") if spec.op else ("",), f"{spec.name}的比较方式")
        maximum = getattr(crystal, spec.maximum) if isinstance(spec.maximum, str) else spec.maximum
        _integer(self.value, spec.minimum, maximum, spec.name)

    def matches(self, ctx: Situation, members: int, price: int, base: int, used: bool) -> bool:
        if self.kind in PRICE_CONDITIONS:
            if used:
                return False  # 同一段降费只能插入一次，其他独立分支仍可触发。
            if self.kind == "discount":
                return price < base
            if self.kind == "cut":
                return base - price >= self.value
            return price <= self.value
        if self.kind == "shield":
            return ctx.shield
        if self.kind == "before":
            return ctx.before
        if self.kind == "lowest" and self.op == "ge" and not ctx.complete_hp:
            # 部分血条可证明有人低血，却不能证明全队都安全。
            return False
        if self.kind == "members":
            actual = members
        elif self.kind == "last":
            actual = ctx.remaining
        else:
            actual = getattr(ctx, self.kind)
        return actual is not None and (actual <= self.value if self.op == "le" else actual >= self.value)


def _legacy_conditions(data: dict):
    """旧版的单个时机和费用限制同时生效，读取时合并到同一组。"""
    trigger, threshold = data.pop("trigger", "always"), data.pop("threshold", 0)
    price, amount = data.pop("price", "any"), data.pop("amount", 0)
    _choice(trigger, ("always", "lowest", "average", "fallen", "shield", "before", "last"), "触发条件")
    _choice(price, ("any", *PRICE_CONDITIONS), "费用条件")
    group = []
    if trigger == "always":
        _integer(threshold, 0, 0, "触发阈值")
    else:
        if trigger == "fallen":
            _integer(threshold, 1, 10, "倒下人数")
        group.append(Condition(trigger, threshold, CONDITIONS[trigger].op))
    if price == "any":
        _integer(amount, 0, 0, "费用条件")
    else:
        group.append(Condition(price, amount))
    return (tuple(group),) if group else ()


@dataclass(frozen=True)
class Rule:
    slot: str
    members: int = 1
    mana: int = 0
    scope: str = "all"
    # 组内全部满足，组间满足任意一组。没有条件时仍必须满足释放门槛。
    groups: tuple[tuple[Condition, ...], ...] = ()
    cooldown: int = 0
    limit: int = 0
    reserve: bool = False
    advance: bool = False
    enabled: bool = True

    @classmethod
    def parse(cls, row):
        if not isinstance(row, dict):
            raise ValueError("连锁规则格式无效")
        data = dict(row)
        if "groups" in data:
            raw = data.pop("groups")
            if (not isinstance(raw, list) or not all(isinstance(g, list) and g for g in raw)
                    or sum(map(len, raw)) > MAX_CONDITIONS):
                raise ValueError(f"条件组不能为空，每条规则最多 {MAX_CONDITIONS} 个条件")
            groups = tuple(tuple(Condition(**item) for item in group) for group in raw)
        else:
            groups = _legacy_conditions(data)
        return cls(groups=groups, **data)

    def export(self):
        data = asdict(self)
        data["groups"] = [list(g) for g in data["groups"]]
        return data

    def check(self, crystal: Crystal, rotation: bool):
        _integer(self.members, 1, crystal.members, f"{crystal.name}的参与人数")
        _integer(self.mana, 0, 10, "最低能量")
        _choice(self.scope, SCOPES, "战斗范围")
        for group in self.groups:
            for condition in group:
                condition.check(crystal)
        _integer(self.cooldown, 0, 999, "间隔秒数")
        _integer(self.limit, 0, 99, "单场次数")
        if any(type(v) is not bool for v in (self.reserve, self.advance, self.enabled)):
            raise ValueError("规则开关无效")
        if rotation and self != Rule(self.slot, self.members, self.mana):
            raise ValueError("轮换步骤只设置位置、参与人数和最低能量")


@dataclass(frozen=True)
class Plan:
    value: str
    label: str
    gems: tuple[str, str, str]
    priority: tuple[Rule, ...]
    rotation: tuple[Rule, ...]

    def crystal(self, slot: str) -> Crystal:
        return CRYSTALS[self.gems[tuple(SLOTS).index(slot)]]

    def export(self) -> dict:
        return dict(id=self.value, name=self.label, gems=dict(zip(SLOTS, self.gems)),
                    priority=[r.export() for r in self.priority], rotation=[r.export() for r in self.rotation])

    @classmethod
    def parse(cls, data: dict) -> Plan:
        if not isinstance(data, dict):
            raise ValueError("策略格式无效")
        key, name, gems = data.get("id"), data.get("name"), data.get("gems")
        if not isinstance(key, str) or not re.fullmatch("plan_[a-f0-9]{32}", key):
            raise ValueError("策略编号无效")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 20 or not name.isprintable():
            raise ValueError("策略名需为 1 至 20 个可显示的字符")
        if not isinstance(gems, dict) or set(gems) != set(SLOTS):
            raise ValueError("请选择三个位置的水晶")
        for slot, gem in gems.items():
            _choice(gem, CRYSTALS, "水晶")
            if CRYSTALS[gem].slot != slot:
                raise ValueError(f"{SLOTS[slot]}不支持这颗水晶")

        def read(group):
            rows = data.get(group)
            if not isinstance(rows, list) or len(rows) > MAX_RULES:
                raise ValueError(f"每组最多 {MAX_RULES} 条")
            for row in rows:
                try:
                    rule = Rule.parse(row)
                except TypeError as exc:
                    raise ValueError("连锁规则格式无效") from exc
                _choice(rule.slot, SLOTS, "水晶位置")
                rule.check(CRYSTALS[gems[rule.slot]], group == "rotation")
                yield rule

        plan = cls(key, name.strip(), tuple(gems[s] for s in SLOTS),
                   tuple(read("priority")), tuple(read("rotation")))
        if not plan.rotation and not any(rule.enabled for rule in plan.priority):
            raise ValueError("请保留至少一条启用的优先规则或一个轮换步骤")
        return plan


Strategy = BattleStrategy | Plan
StrategySource = Strategy | Callable[[], Strategy]


def resolve(choice) -> Strategy:
    """配置读取阶段已将编号转换为不可变策略，战斗轮询无需访问磁盘。"""
    if callable(choice):
        choice = choice()
    return choice if isinstance(choice, Plan) else BattleStrategy(choice)


@dataclass(frozen=True)
class SlotState:
    price: int | None
    members: int
    clickable: bool


@dataclass(frozen=True)
class Situation:
    mana: int | None
    slots: dict[str, SlotState]
    room: str = ""
    lowest: int | None = None
    average: float | None = None
    fallen: int | None = None
    remaining: int | None = None
    shield: bool = False
    before: bool = False
    complete_hp: bool = True


@dataclass(frozen=True)
class Action:
    rule: Rule
    index: int
    rotation: bool
    price: int

    @property
    def name(self):
        return f"{'轮换' if self.rotation else '优先'} {self.index + 1}"


class PlanState:
    """每场独立。插队不改变轮换进度，只有实际确认后才累计次数和间隔。"""

    def __init__(self, plan: Plan):
        self.plan = plan
        self.cursor = 0
        self.uses = [0] * len(plan.priority)
        self.last = [float("-inf")] * len(plan.priority)
        self.blocked: set[str] = set()
        self.discount_used: set[str] = set()
        self.waiting = ""

    def matches(self, rule: Rule, ctx: Situation, *, portraits: int | None = None) -> bool:
        """选招、试算、预览核对共用。预览时以实际出现的角色数为准。"""
        if not rule.enabled or rule.slot in self.blocked or rule.scope not in ("all", ctx.room):
            return False
        state = ctx.slots[rule.slot]
        members = state.members if portraits is None else portraits
        if members < rule.members or state.price is None or not 0 <= state.price <= 10:
            return False
        base = self.plan.crystal(rule.slot).cost
        used = rule.slot in self.discount_used
        return not rule.groups or any(
            all(c.matches(ctx, members, state.price, base, used) for c in group) for group in rule.groups
        )

    def choose(self, ctx: Situation, elapsed: float) -> Action | None:
        self.waiting = ""
        if ctx.remaining == 0:
            self.waiting = "倒计时已结束"
            return None
        if ctx.mana is None or not 0 <= ctx.mana <= 10:
            self.waiting = "等待能量读数"
            return None
        for slot, state in ctx.slots.items():
            if state.price is not None and state.price >= self.plan.crystal(slot).cost:
                self.discount_used.discard(slot)
        for i, rule in enumerate(self.plan.priority):
            if ((rule.limit and self.uses[i] >= rule.limit) or elapsed - self.last[i] < rule.cooldown
                    or not self.matches(rule, ctx)):
                continue
            state = ctx.slots[rule.slot]
            gem = self.plan.crystal(rule.slot)
            required = max(rule.mana, state.price)
            if ctx.mana < required:
                if rule.reserve:
                    self.waiting = f"{gem.name}蓄能至 {required}"
                    return None
                continue
            if state.clickable:
                return Action(rule, i, False, state.price)
        if self.plan.rotation:
            rule = self.plan.rotation[self.cursor]
            gem = self.plan.crystal(rule.slot)
            state = ctx.slots[rule.slot]
            if rule.slot in self.blocked:
                self.waiting = "轮换水晶不符"
            elif state.members < rule.members:
                self.waiting = f"{gem.name}等 {rule.members} 人"
            elif state.price is None or not 0 <= state.price <= 10:
                self.waiting = f"等待{gem.name}"
            elif ctx.mana < max(rule.mana, state.price):
                self.waiting = f"{gem.name}蓄能至 {max(rule.mana, state.price)}"
            elif state.clickable:
                return Action(rule, self.cursor, True, state.price)
            else:
                self.waiting = f"等待{gem.name}"
        return None

    def confirm(self, action: Action, elapsed: float, *, members: int, mana: int) -> bool:
        """返回插入技能是否也满足并推进了当前轮换步骤。"""
        advance = False
        if not action.rotation:
            self.uses[action.index] += 1
            self.last[action.index] = elapsed
            if action.rule.advance and self.plan.rotation:
                step = self.plan.rotation[self.cursor]
                advance = (step.slot == action.rule.slot and members >= step.members and mana >= step.mana)
        if action.rotation or advance:
            self.cursor = (self.cursor + 1) % len(self.plan.rotation)
        if action.price < self.plan.crystal(action.rule.slot).cost:
            self.discount_used.add(action.rule.slot)
        return advance

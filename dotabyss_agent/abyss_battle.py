"""深渊、训练场和日常战斗共用的战斗 HUD 识别与连锁控制。"""
import re
import time
from dataclasses import dataclass
from enum import Enum
from typing import Callable

from .battle_plans import (SLOTS, Action, BattleStrategy, Plan, PlanState, Situation,
                           SlotState, Strategy, StrategySource, resolve)
from .telemetry import publish
from .ui_tree import loading


MAX_MANA = 10
RESERVE_CAP = 6
LOW_MEMBER_HP = 50
LOW_TEAM_HP = 70
PAIR_DELAY = 2.0
REVIVE_COST = 6
AFTER_LOSS_DELAY = 4.0
RESULT_GRACE = 15.0
RESULT_LOAD_TIMEOUT = 45.0


class BattleError(RuntimeError):
    """战斗界面与预期不符，停止代点。"""


class _CheckBattleEnd(BattleError):
    """战斗操作无法继续，允许只读核对本场结算。"""


class Chain(Enum):
    CUSTOM = "custom"
    BACK = "back"
    PAIR = "pair"
    REVIVE = "revive"
    FREE_FRONT = "free_front"


@dataclass(frozen=True)
class Target:
    path: str
    x: int
    y: int


@dataclass(frozen=True)
class BattleHUD:
    auto: bool
    toggle: Target | None
    mana: int | None
    cost: int | None
    members: int
    crystal: Target | None
    preview: bool
    name: str
    portraits: int
    confirm: Target | None
    cancel: Target | None
    remaining: int | None
    markers: int
    shield: bool
    fallen: tuple[int, ...] | None
    assist: Target | None
    assist_cost: int | None
    assist_members: int
    front: Target | None
    front_cost: int | None
    front_members: int
    lowest_hp: int | None
    average_hp: float | None

    @property
    def available(self) -> bool:
        return (not self.preview and not self.auto and self.crystal is not None
                and self.mana is not None and self.cost is not None and self.mana >= self.cost > 0)

    @property
    def ready(self) -> bool:
        return self.available and self.members > 2

    @property
    def low_hp(self) -> bool:
        return ((self.lowest_hp is not None and self.lowest_hp <= LOW_MEMBER_HP)
                or (self.average_hp is not None and self.average_hp <= LOW_TEAM_HP))

    @property
    def free_front(self) -> bool:
        return (not self.preview and not self.auto and self.front is not None
                and self.front_cost == 0 and self.front_members > 0)


def _children(node):
    return (c for c in node.get("children", ()) if c.get("active", True))


def _find(node, path):
    for part in path.split("/"):
        node = next((c for c in _children(node) if c["name"] == part), {})
    return node


def _active(node):
    yield node
    for child in _children(node):
        yield from _active(child)


def _target(node) -> Target | None:
    button = node.get("button", {})
    path, box = button.get("path"), node.get("screen")
    if not path or not button.get("interactable") or not box:
        return None
    x0, y0, x1, y1 = box
    if x1 - x0 < 20 or y1 - y0 < 20:
        return None  # 按钮在动画中缩成一点，但 interactable 仍会为真
    return Target(path, (x0 + x1) // 2, (y0 + y1) // 2)


def _number(node) -> int | None:
    value = (node.get("text") or "").strip()
    return int(value) if value.isdecimal() else None


def _time_left(ui) -> int | None:
    timer = _find(ui, "UIExplore_TopRight_ver2/TimeBase/Text Count").get("text") or ""
    match = re.fullmatch(r"(\d{1,2}):([0-5]\d)", timer.strip())
    return int(match[1]) * 60 + int(match[2]) if match else None


def _result_effect(ui) -> bool:
    return any(n["name"].startswith("Result_") for n in _children(_find(ui, "UIQuest_CutIn")))


def _gem(root, slot):
    # 03 支援、02 后排、01 前排。每个槽只数一次，不按颜色或发光特效计数。
    button = _find(root, "ManaGemSlot/BaseManaGemSlotSet_Ver3_" + slot + "/Root_Button")
    cost = _number(_find(button, "Bg_On/Mana/Mana/TextMana"))
    parts = _find(button, "Bg_On/ChainList Variant")
    members = sum(1 for p in _children(parts) if p["name"].startswith("ChainParts")
                  and _find(p, "On"))
    return _target(button), cost, members


def _preview_cost(root, slot):
    # 预览将槽位整体隐藏，TextMana 仍保留本次标价。仅复核自己打开的预览，
    # 不允许从失活的槽位获取点击目标，缺失或重复时也不按免费处理。
    slots = [v for v in _find(root, "ManaGemSlot").get("children", ())
             if v["name"] == "BaseManaGemSlotSet_Ver3_" + slot]
    if len(slots) == 1:
        return _number(_find(slots[0], "Root_Button/Bg_On/Mana/Mana/TextMana"))
    return None


def _party(ui):
    """只统计出战头像。阵亡者不拉低存活队员的血线，旧版桥缺少血量时不猜测。"""
    line = _find(ui, "UIExplore_BottomLeft_ver3/Root/Bottom/StatIconLine")
    party = [_find(n, "Anim") for n in _children(line) if n["name"] == "StatBase(Clone)"]
    if not party or not all(_find(n, "HpGauge") for n in party):
        return None, None, None
    fallen = tuple(i for i, n in enumerate(party, 1) if _find(n, "Death"))
    hp = []
    for i, n in enumerate(party, 1):
        if i not in fallen:
            value = _find(n, "HpGauge/Gauge").get("hpPercent")
            if type(value) is int and 0 <= value <= 100:
                hp.append(value)
    average = sum(hp) / len(hp) if hp and len(hp) == len(party) - len(fallen) else None
    return fallen, min(hp, default=None), average


def read_battle(tree: dict) -> BattleHUD | None:
    """读取同一帧的按钮和槽位，忽略失活的模板、重复导出的子画布和其他战斗场景。"""
    if tree.get("scene") not in ("ExplorationBattle", "DisasterBattle"):
        return None
    canvases = {c["name"]: c for c in tree.get("canvases", ()) if c.get("active", True)}
    if sum(1 for _ in _active(canvases.get("Transition", {}))) > 5:
        return None
    if any(n.get("name", "").startswith(("Loading(Clone)", "Popup_"))
           for n in _active(canvases.get("Front", {}))):
        return None
    ui = canvases.get("UICanvas", {})
    root = _find(ui, "UIExplore_BottomRight_ver2/Root")
    if _result_effect(ui) or not _find(root, "PauseSelect/BaseButton_S_Explore_PauseOff"):
        return None
    # 归零时可能已经不能点水晶了，但在此之前打开的预览仍可释放或取消。
    cancel = _find(root, "CancelButton/Button_Oblique_L")
    remaining = _time_left(ui)
    if remaining == 0 and not cancel:
        return None
    on = _find(root, "AutoSelect/BaseButton_S_Explore_AutoOn")
    off = _find(root, "AutoSelect/BaseButton_S_Explore_AutoOff")
    if bool(on) == bool(off):
        return None

    gauge = _find(root, "ManaGage")
    mana = _number(_find(gauge, "Text"))
    if mana is None and _find(gauge, "GFontMax"):
        # 满槽时数字文本隐藏，读激活的能量格。
        mana = sum(bool(re.fullmatch(r"Mana\d+", n["name"])) for n in _children(_find(gauge, "Mana")))

    back, cost, members = _gem(root, "02")
    assist, assist_cost, assist_members = _gem(root, "03")
    front, front_cost, front_members = _gem(root, "01")

    center = _find(ui, "UIExplore_Center/Button")
    preview = bool(cancel or center)
    if preview:
        cost = _preview_cost(root, "02")
        assist_cost = _preview_cost(root, "03")
        front_cost = _preview_cost(root, "01")
    name = _find(ui, "UIExplore_ManaGemStat/BG/ManaGemName/ManaGemName").get("text") or ""
    portraits = sum(1 for n in _children(_find(center, "Circle/CutIn"))
                    if _find(n, "ForceChain_CutIn_ManaSelect"))
    # 只读血条下的实际标记。AssaultMarkerRoot 内还有隐藏模板，白点数量也因 Boss 而异。
    boss = _find(ui, "UIExplore_TopBossHp/Root/HPButton/HPGroup")
    bar = _find(boss, "BossHpBar/BossBg/BarBg")
    markers = sum(n["name"] == "AssaultMarker(Clone)" for n in _children(bar))
    # 20F 登场首帧也会激活 AssaultHpBar，但血条还是橙色。实际开盾有入场特效，
    # 随后 BgOver 亮起。破盾后 BgOver 也会残留，必须同时有盾条。
    shield = bool(_find(boss, "AssaultHpBar") and (
        _find(boss, "AssaultInParticle") or _find(boss, "BgOver")))
    fallen, lowest, average = _party(ui)
    return BattleHUD(bool(on), _target(on or off), mana, cost, members, back,
                     preview, name, portraits, _target(center), _target(cancel),
                     remaining, markers, shield, fallen, assist, assist_cost, assist_members,
                     front, front_cost, front_members, lowest, average)


def _tap(device, target: Target):
    """只走射线点击。确认和取消都用已验证过的实际按钮矩形。"""
    try:
        hit = device.click_ui(target.x, target.y)
    except Exception as exc:
        # PointerClickAt 在这几种情况下没有派发事件。连接超时或命中别的按钮不能这样处理。
        if str(exc).endswith(("无 UI 命中", "无 PointerClick 处理器", "无 EventSystem")):
            raise _CheckBattleEnd(f"战斗按钮点击失败：{exc}") from exc
        raise BattleError(f"战斗按钮点击失败：{exc}") from exc
    if hit != target.path and not (hit or "").startswith(target.path + "/"):
        raise BattleError(f"战斗按钮命中异常：{hit}，停止操作")


class BattleController:
    """每场独立。每帧最多发出一次点击，只处理自己打开的预览。"""

    def __init__(self, *, reserve_for_shield: bool = False, allow_revive: bool = False, room: str = ""):
        self.opened_at = None
        self.closed_at = None
        self.pair_since = None
        self.pending: Chain | None = None
        self.toggle_at = None
        self.wrong_crystal = False
        self.casts = 0
        self.front_casts = 0
        self.front_used = False
        self.hud = None
        self.remaining = None
        self.reserve_for_shield = reserve_for_shield
        self.shield_seen = False
        self.peak_markers = 0
        self.hold_until = 0
        self.allow_revive = allow_revive and not reserve_for_shield
        self.fallen = None
        self.pressure_until = 0
        self.revive_pending = ()
        self.saving_for_revive = False
        self.room = room or ("boss" if reserve_for_shield else "battle" if allow_revive else "")
        self.strategy: Strategy | None = None
        self.plan_state: PlanState | None = None
        self._plans: dict[str, PlanState] = {}
        self.action: Action | None = None
        self.slot_casts = dict.fromkeys(SLOTS, 0)
        self.custom_used = False
        self.elapsed = 0.0
        self.last_clock = None

    @property
    def count(self):
        return sum(self.slot_casts.values()) if self.custom_used else self.casts

    @property
    def plan_status(self):
        state = self.plan_state
        if not state:
            return ""
        if self.action:
            return f"{self.action.name} · {state.plan.crystal(self.action.rule.slot).name}"
        if state.waiting:
            return state.waiting
        if state.blocked:
            return "、".join(SLOTS[s] for s in SLOTS if s in state.blocked) + "水晶不符"
        if state.plan.rotation:
            return f"轮换 {state.cursor + 1}/{len(state.plan.rotation)}"
        return "等待条件"

    @property
    def reviving(self):
        return self.pending is Chain.REVIVE

    @property
    def pair_preview(self):
        return self.pending is Chain.PAIR

    def _open(self, device, target, chain, now):
        _tap(device, target)
        self.pending = chain
        self.pair_since = None
        self.opened_at = now

    def step(self, device, tree: dict, strategy: Strategy, now: float, log=print) -> float:
        """返回下次检查前的间隔。技能播放、读条和切换过程均以游戏状态为准。"""
        self.hud = hud = read_battle(tree)
        self.remaining = hud.remaining if hud else None
        # 只累计连续、可点击的满能量双人状态。普通预览临时掉到 2 人不享受保底。
        pair = (strategy is BattleStrategy.COLLAPSE and hud is not None and hud.available
                and self.opened_at is None and hud.mana == MAX_MANA and hud.members == 2)
        if not pair:
            self.pair_since = None
        elif self.pair_since is None:
            self.pair_since = now
        if not hud:
            return 0.15

        # 预览归打开它的策略所有。热切换时先取消旧动作，绝不以新策略确认旧预览。
        if strategy != self.strategy:
            if self.opened_at is not None:
                if hud.preview:
                    if hud.cancel:
                        _tap(device, hud.cancel)
                        self._close(now)
                        log("  [战斗] 已切换策略，取消上一个策略的预览")
                    return 0.08
                if now - self.opened_at < 2:
                    return 0.08
                self._close(now)
            self.strategy = strategy
            self.plan_state = None
            if isinstance(strategy, Plan):
                # 同一场切回未修改过的策略时，保留轮换、间隔、次数和已确认的错配。
                state = self._plans.get(strategy.value)
                if state is None or state.plan != strategy:
                    state = self._plans[strategy.value] = PlanState(strategy)
                self.plan_state = state
            self.custom_used |= self.plan_state is not None
            self.hold_until = 0
            self.saving_for_revive = False
        # 优先用游戏倒计时计算技能间隔。加速和暂停演出均不会改变间隔的语义。
        if self.last_clock:
            last, stamp = self.last_clock
            if last is not None and hud.remaining is not None:
                self.elapsed += max(0, last - hud.remaining)
            else:
                self.elapsed += max(0, now - stamp)
        self.last_clock = hud.remaining, now
        use_auto = strategy is BattleStrategy.AUTO
        self._track_party(hud, now, log)
        self.peak_markers = max(self.peak_markers, hud.markers)
        if hud.shield and not self.shield_seen:
            self.shield_seen = True
            self.hold_until = 0
            if self.reserve_for_shield and strategy is BattleStrategy.COLLAPSE:
                log(f"  [崩坏连打] 紫盾已出现，解除预留，当前能量 {hud.mana}")
        pressure = hud.low_hp or now < self.pressure_until
        if use_auto or pressure:
            self.hold_until = 0
            self.saving_for_revive = False
        if hud.preview:
            if self.opened_at is not None:
                if self.pending is Chain.CUSTOM:
                    self._custom_preview(device, hud, now, log)
                else:
                    self._preview(device, hud, use_auto, now, log)
            elif self.closed_at is not None and now - self.closed_at > 3:
                raise _CheckBattleEnd("连锁预览仍未关闭，已停止重复点击")
            return 0.08
        self.closed_at = None
        if self.opened_at is not None:
            if now - self.opened_at < 2:
                return 0.08
            # 点击时战况可能已变化，未打开预览则重新核对人数和能量。
            self.opened_at = None
            self.pending = None
            self.action = None

        # 同一段免费状态只使用一次。动画中价格暂时消失不代表重新获得减免。
        if hud.front_cost is not None and hud.front_cost > 0:
            self.front_used = False
        if hud.auto != use_auto:
            if hud.toggle and (self.toggle_at is None or now - self.toggle_at >= 1):
                _tap(device, hud.toggle)
                self.toggle_at = now
                log(f"  [战斗] {strategy.label}，{'开启' if use_auto else '关闭'} AUTO")
            return 0.1
        if self.plan_state:
            return self._custom_step(device, hud, now)
        if use_auto or self.wrong_crystal:
            return 0.4
        if not pressure and self._try_revive(device, hud, now, log):
            return 0.1
        pair_ready = self.pair_since is not None and now - self.pair_since >= PAIR_DELAY
        back = (hud.ready or pair_ready) and not self.saving_for_revive
        threshold = self._reserve_threshold(hud) if back and not pressure else 0
        hold = threshold if threshold and hud.mana < threshold else 0
        if hold and hold != self.hold_until:
            log(f"  [崩坏连打] 紫盾前最多攒到 {hold} 点，当前 {hud.mana}，血条标记 {hud.markers} 个")
        self.hold_until = hold

        # 免费前排可穿插在攒能或后排缺人时。低血线、开盾、即将超时或已攒到
        # 6 点时，可释放的崩坏优先，不能让前排动画挤掉抬血和破盾的机会。
        urgent = (pressure or hud.shield or (hud.remaining is not None and hud.remaining <= 10)
                  or (hud.mana is not None and hud.mana >= RESERVE_CAP))
        if back and not hold and (urgent or self.front_used or not hud.free_front):
            if hud.low_hp:
                log(f"  [崩坏连打] 存活队员最低血量 {hud.lowest_hp}%，优先后排抬血")
            self._open(device, hud.crystal, Chain.PAIR if pair_ready else Chain.BACK, now)
            return 0.08
        if hud.free_front and not self.front_used and not pair:
            self._open(device, hud.front, Chain.FREE_FRONT, now)
            self.front_used = True
            return 0.08
        return 0.08 if hold else 0.12

    def _situation(self, hud):
        slots = {
            "assist": SlotState(hud.assist_cost, hud.assist_members, hud.assist is not None),
            "back": SlotState(hud.cost, hud.members, hud.crystal is not None),
            "front": SlotState(hud.front_cost, hud.front_members, hud.front is not None),
        }
        return Situation(hud.mana, slots, room=self.room, lowest=hud.lowest_hp, average=hud.average_hp,
                         fallen=None if hud.fallen is None else len(hud.fallen), remaining=hud.remaining,
                         shield=hud.shield, before=bool(hud.markers) and not self.shield_seen,
                         complete_hp=hud.average_hp is not None)

    def _custom_step(self, device, hud, now):
        action = self.plan_state.choose(self._situation(hud), self.elapsed)
        if not action:
            return 0.12
        target = {"assist": hud.assist, "back": hud.crystal, "front": hud.front}[action.rule.slot]
        self._open(device, target, Chain.CUSTOM, now)
        self.action = action
        return 0.08

    def _custom_preview(self, device, hud, now, log):
        if not hud.cancel:
            return
        state, action = self.plan_state, self.action
        rule = action.rule
        slot = rule.slot
        gem = state.plan.crystal(slot)
        situation = self._situation(hud)
        price = situation.slots[slot].price
        correct = gem.matches(hud.name)
        # 只确认自己点开的同一报价。优惠消失或临时显示不完整时绝不补付原价。
        if (correct and not hud.auto and hud.confirm
                and price == action.price and hud.mana is not None and max(rule.mana, price) <= hud.mana <= MAX_MANA
                and state.matches(rule, situation, portraits=hud.portraits)):
            _tap(device, hud.confirm)
            step = state.cursor + 1
            advance = state.confirm(action, self.elapsed, members=hud.portraits, mana=hud.mana)
            self.slot_casts[slot] += 1
            discount = f"（原 {gem.cost}）" if price != gem.cost else ""
            credit = f" · 计入轮换 {step}" if advance else ""
            log(f"  [{state.plan.label} · {action.name}] {SLOTS[slot]} {gem.name} · {price} 费{discount}"
                f" · {hud.portraits} 人 · 能量 {hud.mana}{credit}")
        elif now - self.opened_at < 0.65:
            return
        else:
            _tap(device, hud.cancel)
            if hud.name.strip() and not correct:
                state.blocked.add(slot)
                log(f"  [战斗] {SLOTS[slot]}需要「{gem.name}」，实际为「{hud.name}」，已取消并停用该位置")
            else:
                log(f"  [{state.plan.label}] {gem.name}预览未通过核对，已取消，保留轮换进度")
        self._close(now)

    def _track_party(self, hud, now, log):
        if hud.fallen is None or hud.fallen == self.fallen:
            return
        if self.fallen is not None and set(hud.fallen).difference(self.fallen):
            # 正在连续减员时先用崩坏压制。进场就倒下的角色来自上一战，可以直接救。
            self.pressure_until = now + AFTER_LOSS_DELAY
        self.fallen = hud.fallen
        if self.revive_pending and set(self.revive_pending).difference(self.fallen):
            self.revive_pending = ()
            log(f"  [支援复活] 已确认起身，仍倒下 {len(self.fallen)} 人")

    def _try_revive(self, device, hud, now, log):
        """只在普通房、无人刚倒下时为支援留能。未确认起身前不重复复活。"""
        if (not self.allow_revive or not hud.fallen or self.revive_pending
                or self.peak_markers or hud.shield
                or (hud.remaining is not None and hud.remaining <= 10)
                or hud.assist_cost != REVIVE_COST or not hud.assist_members or hud.mana is None):
            self.saving_for_revive = False
            return False
        if hud.mana < REVIVE_COST:
            if not self.saving_for_revive:
                log(f"  [支援复活] 倒下 {len(hud.fallen)} 人，普通战斗预留 {REVIVE_COST} 点能量")
            self.saving_for_revive = True
            return False  # 攒复活能量时仍可用零费前排
        self.saving_for_revive = False
        if not hud.assist:
            return False  # 支援被封印或不可用时不挡住崩坏
        self._open(device, hud.assist, Chain.REVIVE, now)
        return True

    def _reserve_threshold(self, hud: BattleHUD) -> int:
        """仅在可以点水晶时判断。开盾、标记消失、倒计时将尽都不再预留。"""
        if (not self.reserve_for_shield or self.shield_seen or not hud.markers
                or (hud.remaining is not None and hud.remaining <= 10)):
            return 0
        # 首次正常叠层。白点减少后也不提高上限，给回复能量的技能留出空间。
        return min(RESERVE_CAP, 2 * hud.cost) if self.casts else 0

    def _preview(self, device, hud, use_auto, now, log):
        if not hud.cancel:
            return
        elapsed = now - self.opened_at
        collapse = re.search(r"崩[坏壊壞]", hud.name)
        pair = self.pair_preview and hud.portraits == 2 and hud.mana == MAX_MANA
        revive_name = re.search(r"(?:^|【|\[)(?:复活|復活|蘇生)(?:】|\]|$)", hud.name)
        if self.pending is Chain.FREE_FRONT:
            valid = hud.front_cost == 0 and hud.name.strip() and hud.portraits > 0
        elif self.reviving:
            valid = (revive_name and hud.fallen and hud.portraits and hud.mana is not None
                     and hud.mana >= REVIVE_COST and not hud.low_hp and now >= self.pressure_until)
        else:
            valid = collapse and (hud.portraits > 2 or pair)
        if not use_auto and not hud.auto and valid and hud.confirm:
            _tap(device, hud.confirm)
            if self.pending is Chain.FREE_FRONT:
                self.slot_casts["front"] += 1
                self.front_casts += 1
                log(f"  [免费前排] 已释放「{hud.name}」，前排 {hud.portraits} 人，消耗 0")
            elif self.reviving:
                self.slot_casts["assist"] += 1
                self.revive_pending = hud.fallen
                log(f"  [支援复活] 已释放「{hud.name}」，等待确认起身")
            else:
                self.slot_casts["back"] += 1
                self.casts += 1
                reason = "（满能量双人保底）" if pair else ""
                log(f"  [崩坏连打] 第 {self.casts} 次，后排 {hud.portraits} 人，能量 {hud.mana}{reason}")
        else:
            # 动画刚挂载时名字和立绘可能不齐，等片刻再作取消决定。
            if not use_auto and elapsed < 0.65:
                return
            _tap(device, hud.cancel)
            if use_auto or hud.auto:
                log("  [战斗] 切换自动战斗，取消本次预览")
            elif self.pending is Chain.FREE_FRONT:
                log("  [免费前排] 未能核实零费连锁预览，已取消")
            elif self.reviving and (hud.low_hp or now < self.pressure_until):
                log("  [支援复活] 血线偏低或刚有减员，取消复活，优先后排抬血")
            elif self.reviving:
                self.allow_revive = False
                log(f"  [支援复活] 未确认复活条件（水晶「{hud.name}」），已取消，本场继续崩坏")
            elif hud.name and not collapse:
                self.wrong_crystal = True
                log(f"  [战斗] 后排装备的是「{hud.name}」，已取消。本场暂停连打，可切换自动战斗")
            else:
                log("  [战斗] 未确认崩坏或预览未达到释放条件，已取消")
        self._close(now)

    def _close(self, now):
        self.pending = None
        self.action = None
        self.opened_at = None
        self.closed_at = now


def _wait_for_result(device, battle_strategy, battle_scene, result_scene, deadline) -> bool:
    """击破时射线可能先消失，旧 HUD 仍在，Result_ 特效要过几帧才出现。只读等待，不补点。"""
    started = time.monotonic()
    until = min(deadline, started + RESULT_GRACE)
    finishing = False
    while time.monotonic() < until:
        if callable(battle_strategy):
            resolve(battle_strategy)  # 日常任务在这里检查停止请求
        tree = device.ui_tree(max_nodes=10 if finishing else 16000)
        scene = tree.get("scene")
        if scene == result_scene:
            return True
        if not finishing:
            canvases = (c for c in tree.get("canvases", ())
                        if c.get("name") == "UICanvas" and c.get("active", True))
            if scene == battle_scene and any(_result_effect(c) or _time_left(c) == 0 for c in canvases):
                # 已看到收尾演出，此后只查场景，沿用原战斗超时上限。
                finishing = True
                until = deadline
            elif loading(tree):
                # 可能直接切到加载画面，未采到通关特效。加载本身不能证明结算成功。
                finishing = True
                until = min(deadline, started + RESULT_LOAD_TIMEOUT)
        time.sleep(0.2)
    return False


def play_battle(device, battle_strategy: StrategySource = BattleStrategy.AUTO, *, log=print,
                timeout: float = 300, result_scene: str = "ExplorarionNetherResult",
                reserve_for_shield: bool = False, allow_revive: bool = False,
                on_fallen: Callable[[int], None] | None = None, room: str = "") -> int:
    """战斗至结算。内置策略返回崩坏次数，使用自定义策略时统计全部确认的连锁。

    训练场结算场景为 ExploreResult。深渊单场倒计时可能超过 5 分钟，演出也会暂停计时。
    """
    # 每次只认指定任务对应的一对场景。不会从深渊循环接管迎击战，反之亦然。
    battle_scene = "DisasterBattle" if result_scene == "DisasterResult" else "ExplorationBattle"
    progress_at = next_full_check = time.monotonic()
    lowest_time = None
    controller = BattleController(reserve_for_shield=reserve_for_shield, allow_revive=allow_revive,
                                  room="intercept" if battle_scene == "DisasterBattle" else room)
    last_fallen = None
    battle_started = progress_at
    publish("battle_start")

    def finished():
        publish("battle_end", casts=controller.count, seconds=round(time.monotonic()-battle_started, 1))
        return controller.count

    while time.monotonic() - progress_at < timeout:
        strategy = resolve(battle_strategy)
        # AUTO 时优先读独立开关画布，定期复查倒计时。切入手动时立即恢复全量读取。
        if (strategy is BattleStrategy.AUTO and controller.opened_at is None
                and time.monotonic() < next_full_check):
            probe = device.ui_tree(canvas="BaseButton_S_Explore_AutoOn", max_nodes=16)
            if probe.get("scene") == result_scene:
                return finished()
            if probe.get("scene") != battle_scene or any(
                    c["name"] == "BaseButton_S_Explore_AutoOn" and c.get("active", True)
                    for c in probe.get("canvases", ())):
                time.sleep(0.4)
                continue
        tree = device.ui_tree(max_nodes=16000)
        if tree.get("scene") == result_scene:
            return finished()
        if tree.get("scene") != battle_scene:
            time.sleep(0.2)
            continue
        now = time.monotonic()
        next_full_check = now + min(2 if on_fallen else 15, timeout / 3)
        # UI 导出期间可能切换策略或收到停止请求，点击前再取一次。
        if callable(battle_strategy):
            strategy = resolve(battle_strategy)
        try:
            opening = controller.pending
            delay = controller.step(device, tree, strategy, now, log)
            hud = controller.hud
            if hud:
                preview_chain = opening if hud.preview else controller.pending
                publish("battle", active=True, mana=hud.mana, cost=hud.cost,
                        members=hud.portraits if hud.preview and preview_chain in (Chain.BACK, Chain.PAIR)
                        else hud.members,
                        remaining=hud.remaining, casts=controller.count, auto=hud.auto,
                        strategyLabel=strategy.label, custom=controller.custom_used,
                        slotCasts=controller.slot_casts.copy(), planStatus=controller.plan_status,
                        fallen=None if hud.fallen is None else len(hud.fallen),
                        lowestHp=hud.lowest_hp, lowHp=hud.low_hp, frontCasts=controller.front_casts,
                        freeFront=preview_chain is Chain.FREE_FRONT,
                        shield=hud.shield, hold=controller.hold_until,
                        reviving=controller.reviving or controller.saving_for_revive,
                        preview=hud.preview)
            if on_fallen and controller.fallen is not None and controller.fallen != last_fallen:
                last_fallen = controller.fallen
                on_fallen(len(last_fallen))
            # 加载时倒计时仍是模板值（实测 01:54），不能把它当作开场剩余时间。
            remaining = controller.remaining
            if remaining and (lowest_time is None or remaining < lowest_time):
                lowest_time = remaining
                progress_at = now
        except _CheckBattleEnd as exc:
            log(f"  [战斗] {exc}，等待结算，不再点击战斗按钮")
            if _wait_for_result(device, battle_strategy, battle_scene, result_scene, progress_at + timeout):
                return finished()
            raise BattleError(f"{exc}，未等到结算页，停止点击") from exc
        time.sleep(delay)
    raise BattleError("战斗长时间无进展，未进入结算页")

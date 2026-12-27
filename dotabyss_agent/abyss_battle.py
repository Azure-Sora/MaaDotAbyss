"""深渊、训练场和日常战斗共用的战斗 HUD 识别与后排连锁控制。"""
import re
import time
from dataclasses import dataclass
from enum import Enum
from typing import Callable

from .telemetry import publish


MAX_MANA = 10
PAIR_DELAY = 2.0
REVIVE_COST = 6
AFTER_LOSS_DELAY = 4.0


class BattleStrategy(str, Enum):
    AUTO = "auto"
    COLLAPSE = "collapse"

    @property
    def label(self):
        return "自动战斗" if self is self.AUTO else "崩坏连打"


# GUI 可在战斗中更改策略。CLI 直接传枚举。
StrategySource = BattleStrategy | Callable[[], BattleStrategy]


class BattleError(RuntimeError):
    """战斗界面与预期不符，停止代点。"""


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

    @property
    def available(self) -> bool:
        return (not self.preview and not self.auto and self.crystal is not None
                and self.mana is not None and self.cost is not None and self.mana >= self.cost > 0)

    @property
    def ready(self) -> bool:
        return self.available and self.members > 2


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


def _fallen(ui) -> tuple[int, ...] | None:
    """只看出战角色头像的 Death。支援位、模板和暂时无法参与连锁的角色不算阵亡。"""
    line = _find(ui, "UIExplore_BottomLeft_ver3/Root/Bottom/StatIconLine")
    party = [_find(n, "Anim") for n in _children(line) if n["name"] == "StatBase(Clone)"]
    if not party or not all(_find(n, "HpGauge") for n in party):
        return None
    return tuple(i for i, n in enumerate(party, 1) if _find(n, "Death"))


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

    center = _find(ui, "UIExplore_Center/Button")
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
    return BattleHUD(bool(on), _target(on or off), mana, cost, members, back,
                     bool(cancel or center), name, portraits, _target(center), _target(cancel),
                     remaining, markers, shield, _fallen(ui), assist, assist_cost, assist_members)


def _tap(device, target: Target):
    """只走射线点击。确认和取消都用已验证过的实际按钮矩形。"""
    try:
        hit = device.click_ui(target.x, target.y)
    except Exception as exc:
        raise BattleError(f"战斗按钮点击失败：{exc}") from exc
    if hit != target.path and not (hit or "").startswith(target.path + "/"):
        raise BattleError(f"战斗按钮命中异常：{hit}，停止操作")


class BattleController:
    """每场独立。每帧最多发出一次点击，只处理自己打开的预览。"""

    def __init__(self, *, reserve_for_shield: bool = False, allow_revive: bool = False):
        self.opened_at = None
        self.closed_at = None
        self.pair_since = None
        self.pair_preview = False
        self.toggle_at = None
        self.wrong_crystal = False
        self.casts = 0
        self.hud = None
        self.remaining = None
        self.reserve_for_shield = reserve_for_shield
        self.shield_seen = False
        self.peak_markers = 0
        self.hold_until = 0
        self.allow_revive = allow_revive and not reserve_for_shield
        self.fallen = None
        self.pressure_until = 0
        self.reviving = False
        self.revive_pending = ()
        self.saving_for_revive = False

    def step(self, device, tree: dict, strategy: BattleStrategy, now: float, log=print) -> float:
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

        use_auto = strategy is BattleStrategy.AUTO
        self._track_party(hud, now, log)
        self.peak_markers = max(self.peak_markers, hud.markers)
        if self.reserve_for_shield and hud.shield and not self.shield_seen:
            self.shield_seen = True
            self.hold_until = 0
            if not use_auto:
                log(f"  [崩坏连打] 紫盾已出现，解除预留，当前能量 {hud.mana}")
        if use_auto:
            self.hold_until = 0
        if hud.preview:
            if self.opened_at is not None:
                self._preview(device, hud, use_auto, now, log)
            elif self.closed_at is not None and now - self.closed_at > 3:
                raise BattleError("连锁预览仍未关闭，已停止重复点击")
            return 0.08
        self.closed_at = None
        if self.opened_at is not None:
            if now - self.opened_at < 2:
                return 0.08
            # 点击时战况可能已变化，未打开预览则重新核对人数和能量。
            self.opened_at = None
            self.pair_preview = False
            self.reviving = False

        if hud.auto != use_auto:
            if hud.toggle and (self.toggle_at is None or now - self.toggle_at >= 1):
                _tap(device, hud.toggle)
                self.toggle_at = now
                log(f"  [战斗] {strategy.label}，{'开启' if use_auto else '关闭'} AUTO")
            return 0.1
        if use_auto:
            return 0.4
        if self._try_revive(device, hud, now, log):
            return 0.1
        if self.wrong_crystal:
            return 0.3
        pair_ready = self.pair_since is not None and now - self.pair_since >= PAIR_DELAY
        if hud.ready or pair_ready:
            threshold = self._reserve_threshold(hud)
            if hud.mana < threshold:
                if self.hold_until != threshold:
                    if hud.markers < self.peak_markers:
                        log(f"  [崩坏连打] 已过首个白点，等紫盾或满能量再放，当前 {hud.mana}")
                    else:
                        log(f"  [崩坏连打] 为紫盾留 {hud.cost} 点能量，当前 {hud.mana}，血条标记 {hud.markers} 个")
                self.hold_until = threshold
                return 0.08
            self.hold_until = 0
            _tap(device, hud.crystal)
            self.pair_preview = pair_ready
            self.pair_since = None
            self.opened_at = now
            return 0.08
        return 0.12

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
                or self.peak_markers or hud.shield or now < self.pressure_until
                or (hud.remaining is not None and hud.remaining <= 10)
                or hud.assist_cost != REVIVE_COST or not hud.assist_members or hud.mana is None):
            self.saving_for_revive = False
            return False
        if hud.mana < REVIVE_COST:
            if not self.saving_for_revive:
                log(f"  [支援复活] 倒下 {len(hud.fallen)} 人，普通战斗预留 {REVIVE_COST} 点能量")
            self.saving_for_revive = True
            return True
        self.saving_for_revive = False
        if not hud.assist:
            return False  # 支援被封印或不可用时不挡住崩坏
        _tap(device, hud.assist)
        self.opened_at = now
        self.reviving = True
        self.pair_since = None
        return True

    def _reserve_threshold(self, hud: BattleHUD) -> int:
        """仅在可以点水晶时判断。开盾、标记消失、倒计时将尽都不再预留。"""
        if (not self.reserve_for_shield or self.shield_seen or not hud.markers
                or (hud.remaining is not None and hud.remaining <= 10)):
            return 0
        # 首个白点消失后，技能动画可能跨过开盾时刻。即使够两发也暂缓，满槽则放行。
        if hud.markers < self.peak_markers:
            return MAX_MANA
        # 先放一次叠层，之后保留一发的消耗。
        return min(MAX_MANA, 2 * hud.cost) if self.casts else 0

    def _preview(self, device, hud, use_auto, now, log):
        if not hud.cancel:
            return
        elapsed = now - self.opened_at
        collapse = re.search(r"崩[坏壊壞]", hud.name)
        pair = self.pair_preview and hud.portraits == 2 and hud.mana == MAX_MANA
        revive_name = re.search(r"(?:^|【|\[)(?:复活|復活|蘇生)(?:】|\]|$)", hud.name)
        if self.reviving:
            valid = (revive_name and hud.fallen and hud.portraits and hud.mana is not None
                     and hud.mana >= REVIVE_COST)
        else:
            valid = collapse and (hud.portraits > 2 or pair)
        if not use_auto and not hud.auto and valid and hud.confirm:
            _tap(device, hud.confirm)
            if self.reviving:
                self.revive_pending = hud.fallen
                log(f"  [支援复活] 已释放「{hud.name}」，等待确认起身")
            else:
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
            elif self.reviving:
                self.allow_revive = False
                log(f"  [支援复活] 未确认复活条件（水晶「{hud.name}」），已取消，本场继续崩坏")
            elif hud.name and not collapse:
                self.wrong_crystal = True
                log(f"  [战斗] 后排装备的是「{hud.name}」，已取消。本场暂停连打，可切换自动战斗")
            else:
                log("  [战斗] 未确认崩坏或预览未达到释放条件，已取消")
        self.pair_preview = False
        self.reviving = False
        self.opened_at = None
        self.closed_at = now


def play_battle(device, battle_strategy: StrategySource = BattleStrategy.AUTO, *, log=print,
                timeout: float = 300, result_scene: str = "ExplorarionNetherResult",
                reserve_for_shield: bool = False, allow_revive: bool = False,
                on_fallen: Callable[[int], None] | None = None) -> int:
    """战斗至指定结算场景，返回确认释放崩坏的次数。timeout 限制无进展时长。

    训练场结算场景为 ExploreResult。深渊单场倒计时可能超过 5 分钟，演出也会暂停计时。
    """
    # 每次只认指定任务对应的一对场景。不会从深渊循环接管迎击战，反之亦然。
    battle_scene = "DisasterBattle" if result_scene == "DisasterResult" else "ExplorationBattle"
    progress_at = next_full_check = time.monotonic()
    lowest_time = None
    controller = BattleController(reserve_for_shield=reserve_for_shield, allow_revive=allow_revive)
    last_fallen = None
    finishing = False
    publish("battle_start")

    def finished():
        publish("battle_end", casts=controller.casts)
        return controller.casts

    while time.monotonic() - progress_at < timeout:
        strategy = BattleStrategy(battle_strategy() if callable(battle_strategy) else battle_strategy)
        if finishing:
            if device.ui_tree(max_nodes=10).get("scene") == result_scene:
                return finished()
            time.sleep(0.2)
            continue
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
            strategy = BattleStrategy(battle_strategy())
        try:
            delay = controller.step(device, tree, strategy, now, log)
            hud = controller.hud
            if hud:
                publish("battle", active=True, mana=hud.mana, cost=hud.cost,
                        members=hud.portraits if hud.preview and "崩坏" in hud.name else hud.members,
                        remaining=hud.remaining, casts=controller.casts, auto=hud.auto,
                        fallen=None if hud.fallen is None else len(hud.fallen),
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
        except BattleError:
            # 点下的瞬间可能正好击破 Boss，先复读一帧，绝不在结算动画上补点。
            fresh = device.ui_tree(max_nodes=16000)
            if fresh.get("scene") == result_scene:
                return finished()
            if not any(_result_effect(c) or _time_left(c) == 0
                       for c in fresh.get("canvases", ()) if c["name"] == "UICanvas"):
                raise
            finishing = True
            delay = 0.2
        time.sleep(delay)
    raise BattleError("战斗长时间无进展，未进入结算页")

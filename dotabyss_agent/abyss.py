"""两版深渊共用的执行器。入口决定版本，地图标题负责交叉核对。

旧版从起点或检查点出发，刷新版按设置选择难度 1 或 2。两版共用转场检测、战斗和
奖励交互，决策及持码账本分别由各自的规划器维护。
"""
import json
import re
import time
from dataclasses import dataclass

from .abyss_battle import BattleError, BattleStrategy, StrategySource, play_battle
from .abyss_modes import AbyssMode, Ledger
from .abyss_plan import Candidate, FINAL_FLOOR, GOLD_BAG_PRICE, Route, pick_debuff
from .abyss_ui import VIEW_H, VIEW_W, _walk_path, hud_from_tree, read_candidates, shop_routes
from .abyss_vision import CodeVision, received_region
from .config import LOCAL_DIR
from .device_bridge import BridgeError
from .telemetry import publish
from . import harvest
from .ui_tree import loading, observe_buttons, wait_transition_done, walk as _walk_active


class AbyssStop(RuntimeError):
    """等待超时或资源核验失败，禁止继续点击或交给模型重试。"""


def _ready_tree(device, predicate, label, timeout=25.0, quiet=0.3):
    """等目标状态连续稳定且转场消失。只读轮询，不靠固定延迟猜加载时间。"""
    deadline = time.monotonic() + timeout
    since = last = None
    while time.monotonic() < deadline:
        tree = device.ui_tree(max_nodes=30000)
        key = None if loading(tree) else predicate(tree)
        now = time.monotonic()
        if not key or key != last:
            since = now
            last = key
        if key and now - since >= quiet:
            return tree
        time.sleep(0.2)
    raise AbyssStop(f"等待{label}超时，停止点击")


def _button(tree, suffix):
    for n, on in _walk_active_tree(tree):
        b = n.get("button")
        if on and b and b.get("interactable") and b["path"].endswith(suffix):
            return b["path"]
    return None


def _caption(text):
    """只归一化 TMP 排版，保留数字、标点和动作本身，方便完整核对提示。"""
    return re.sub(r"<[^>]*>|\s+", "", text or "")


def _map_mode(tree):
    """同为 Nether 场景，只读全局页头。旧版覆盖层可能暂时隐藏页头。"""
    if tree.get("scene") != "Nether":
        return None
    for c in tree.get("canvases", []):
        if c["name"] != "Front":
            continue
        for n, path in _walk_path(c):
            if not path.endswith("/HeaderRoot/SubHeader/Default/TextTitle"):
                continue
            title = _caption(n.get("text"))
            if "禁踏" in title:
                return AbyssMode.REFRESH
            if title in ("深渊", "深淵"):
                return AbyssMode.CLASSIC
    return None


def _check_map_mode(tree, mode, required=False):
    actual = _map_mode(tree)
    if actual and actual is not mode:
        raise AbyssStop(f"当前进度属于{actual.label}，请从对应入口继续。未进行操作")
    if required and not actual:
        raise AbyssStop("无法识别当前地图的深渊版本，请先回到可见地图")


def _map_ready(tree, mode=None):
    if tree.get("scene") != "Nether":
        return None
    try:
        hud = hud_from_tree(tree)
    except (RuntimeError, ValueError):
        return None
    mode = mode or _map_mode(tree) or AbyssMode.REFRESH
    if (not isinstance(hud.get("floor"), int) or not 0 <= hud["floor"] <= mode.max_floor
            or any(not 0 <= hud.get(k, -1) < 999999 for k in ("keys", "coins", "erosion"))):
        return None
    return hud


def _unlocked(tree):
    return any(on and n.get("button", {}).get("interactable")
               and "/Front/MapFloor_" in n["button"]["path"]
               for n, on in _walk_active_tree(tree))


def enter_room(device, room: Candidate, log=print) -> None:
    """进房：屏内房间（含贴边半露房，点击点已裁到可见区）用射线式真实点击
    （部分房间入口只挂指针事件管线，onClick.Invoke 是空操作——实测 2026-08-30）；
    全屏外房间只能按路径 Invoke。等候选锁定后再判定房间状态。"""
    m = re.search(r"MapFloor_\w+?\(Clone\)", room.btn_path or "")
    room_token = m.group(0) if m else None
    attempts = []
    if room.visible:
        attempts += [("ray", room.x, room.y)]
    if room.btn_path:
        attempts.append(("path", room.btn_path, None))
    if not room.visible and not room.btn_path:
        attempts.append(("click", room.x, room.y))
    last_err = "无可用点击方式"
    for kind, a, b in attempts:
        try:
            if kind == "ray":
                p = device.click_ui(a, b)
                if "PullOut" in p or "Retreat" in p:
                    raise AbyssStop(f"射线命中撤退按钮 {p}——立即停止")
                if room_token and room_token not in p:
                    raise AbyssStop(f"射线命中非目标房间 {p}，暂停检查")
            elif kind == "path":
                device.click_by_path(a)
            else:
                device.click(a, b)
        except AbyssStop:
            raise
        except Exception as e:
            last_err = f"{kind}: {e}"
            continue
        # 移动镜头期间候选先锁定，之后才挂弹窗或切到战斗。锁定后绝不补点。
        time.sleep(PACING)
        _ready_tree(device, lambda t: (
            t.get("scene") != "Nether" or _overlay_popup_open(t) or not _unlocked(t)),
            "进房响应", timeout=35, quiet=0.2)
        if room.type in ("battle", "elite", "boss"):
            return
        _ready_tree(device, _overlay_popup_open, "房间弹窗")
        return
    raise RuntimeError(f"进房失败：{room.type} @ ({room.x},{room.y})——{last_err}")


def resolve_room(device, room: Candidate, led: Ledger, brain, log=print, *,
                 battle_strategy: StrategySource = BattleStrategy.AUTO) -> None:
    """按类型解决房间并更新账本。战斗类执行选定策略与结算流（含代码弹窗）。
    层数统一在这里 +1（进房即推进；事件内置的战斗不再多加）。"""
    if room.type in ("battle", "elite", "boss"):
        refresh = AbyssMode.for_ledger(led) is AbyssMode.REFRESH
        resolve_battle(device, led, brain, log=log, battle_strategy=battle_strategy,
                       reserve_for_shield=refresh and room.type == "boss",
                       allow_revive=refresh and room.type == "battle", room=room.type)
    elif room.type == "heal":
        _resolve_heal(device, led, log=log)
    elif room.type == "event":
        _resolve_event(device, led, brain, log, battle_strategy=battle_strategy, routes=room.routes)
    elif room.type == "treasure":
        _open_treasure(device, led, brain, log)
    elif room.type == "shop":
        _resolve_shop(device, led, brain, log, routes=room.routes)
    led.floor += 1


# ---- 战斗/结算流（实测 2026-08-30） ------------------------------------------

PACING = 0.45   # 点击后节流：点太快会卡 LOADING（用户实测反馈）

# 深渊代码名称 → 颜色（impact黄/rush红/safe蓝/risk紫）。
# 来源：拿码后结算页明写「XXコード系統の恩恵ゲージ…」——自证后入册；
# 未知名走 LLM 视觉定色（大方块=颜色种类，小菱形=效果种类，用户纠正 2026-08-30）。
CODE_COLORS = {
    "疫壳": "risk",
    "危险循环": "risk",    # 名带「危险」= リスク系（侵蚀≥70% 充能效率）
    "安全释放": "safe",    # 名带「安全」= セーフ系（安全代码研究点+15%）
    # 31F 特殊战斗掉落（监督定色 2026-08-30）：
    "后排偏斜": "impact",
    "深渊视界": "risk",
    "狙击热忱": "rush",
}


def _scene(device) -> str:
    return device.ui_tree(max_nodes=10).get("scene", "")


def _code_popup_present(tree) -> bool:
    """三选一或满码替换页在场时，不能穿透去点底层结算按钮。"""
    for n, on in _walk_active_tree(tree):
        if on and n["name"].startswith("Popup_AbyssCodeSelect"):
            return True
        if on and n["name"] == "Popup_NetherAbyssCodeList(Clone)" and _replacement_layout(tree):
            return True
    return False


def resolve_battle(device, led: Ledger, brain, log=print, timeout: float = 300.0, *,
                   battle_strategy: StrategySource = BattleStrategy.AUTO,
                   reserve_for_shield: bool = False, allow_revive: bool = False, room: str = "event") -> None:
    """每场单独同步 AUTO，技能控制在战斗场景结束时退出，之后沿用结算流程。"""
    def update_fallen(count):
        led.fallen = count

    refresh = AbyssMode.for_ledger(led) is AbyssMode.REFRESH
    started = time.monotonic()
    try:
        casts = play_battle(device, battle_strategy, log=log, timeout=timeout,
                            reserve_for_shield=reserve_for_shield, allow_revive=allow_revive,
                            on_fallen=update_fallen if refresh else None, room=room)
    except BattleError as exc:
        raise AbyssStop(str(exc)) from exc
    detail = f"，确认连锁 {casts} 次" if casts else ""
    if refresh and led.fallen:
        detail += f"，倒下 {led.fallen} 人"
    log(f"  战斗结束（{time.monotonic() - started:.1f}s{detail}），进入结算流")
    led.hp_lost_pct = 0
    for _ in range(24):
        tree = _ready_tree(device, _result_state, "战斗结算", timeout=45, quiet=0.55)
        if _settled_floor(tree):
            return
        if _loss_prompt(tree):
            return
        if _gate_present(tree) or (tree.get("scene") == "Nether"
                                   and not _code_popup_present(tree) and not _overlay_present(tree)):
            log("  回到地图")
            return
        _result_step(device, led, brain, log=log, tree=tree)
        time.sleep(PACING)
    raise AbyssStop("结算流超时未回地图")


def _result_state(tree):
    if _settled_floor(tree):
        return "settled"
    if _loss_prompt(tree):
        return "loss"
    if _code_popup_present(tree):
        return "code"
    if _overlay_present(tree):
        return "overlay"
    if _gate_present(tree):
        return "gate"
    if tree.get("scene") == "Nether":
        return _map_ready(tree)
    if tree.get("scene") == "ExplorarionNetherResult" and not _overlay_popup_open(tree):
        return _next_button(tree)


def _next_button(tree):
    for suffix in ("/Button_Next", "/Button_ToExploration", "/Button_ToNextQuest"):
        path = _button(tree, suffix)
        if path:
            return path


# 僵尸弹窗（2026-09-02 实测定性）：代码弹窗偶发带着冻结的开场动画出生——
# 整体不可见、三卡同亮「選択中」、確認不亮；内部按钮逻辑还活着（选卡/リロール
# 有反应）但关闭链路全死（確認/キャンセル/左上角均不退场），全屏卡片还吃掉所有
# 射线点击 = 输入彻底锁死。唯一解法是重启游戏。诱因是上一个浮层跳过/弹窗关闭
# 动画进行中时下一个弹窗抢生（拿码后连掉两码时必现）。
ZOMBIE_POPUP_MSG = (
    "深渊代码弹窗变僵尸（开场动画冻结：不可见且確認/キャンセル均无法关闭，"
    "输入已被锁死）——请重启游戏后从地图继续"
)


def _code_popup_on_screen(device) -> bool:
    return _code_popup_present(device.ui_tree(max_nodes=30000))


def _card_names(popup):
    return tuple(n["text"] for area, on in _walk_active(popup) if on and area["name"] == "AbyssCodeName"
                 for n, visible in _walk_active(area)
                 if visible and n["name"] in ("Text_Hap", "Text") and n.get("text"))


def _wait_popup_gone(device, timeout: float, previous) -> bool:
    """确认上一组卡已退场。连发代码时下一组可能沿用相同的弹窗路径。"""
    names = _card_names(previous)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        time.sleep(0.25)
        tree = device.ui_tree(max_nodes=30000)
        if _replacement_layout(tree) and any(on and n["name"] == "Text_Hap"
                                             for n, on in _walk_active(previous)):
            return True  # 三选一仍留在替换页底下，不再补点
        _check_code_replacement(tree)
        if not _code_popup_present(tree):
            return True
        current = _code_options(tree)
        if current and len(names) == 3 and tuple(o["name"] for o in current[0]) != names:
            return True
    return False


def _settle_after_popup(device) -> dict:
    """下一张卡或确认页可能延迟挂出，等待目标状态稳定。"""
    return _ready_tree(device, _result_state, "代码弹窗退场", quiet=0.6)


def _ray_click_popup_btn(device, popup, suffix: str, log=print) -> bool:
    """射线真实点击弹窗内指定按钮（onClick.Invoke 不走交互事件层，个别状态只认射线）。"""
    tree = device.ui_tree(max_nodes=30000)
    popups = [n for n, on in _walk_active_tree(tree)
              if on and n["name"].startswith("Popup_") and n["name"].endswith("(Clone)")]
    # 补点前复查最上层和卡名，防止误点新发的三选一、替换列表或战败保全确认。
    if (not popups or popups[-1]["name"] != popup["name"] or _loss_prompt(tree)
            or _card_names(popups[-1]) != _card_names(popup) or not _code_options(tree)):
        return False
    for n, on in _walk_active(popups[-1]):
        b = n.get("button")
        if on and b and b.get("interactable") and b["path"].endswith(suffix) and n.get("screen"):
            cx = (n["screen"][0] + n["screen"][2]) // 2
            cy = (n["screen"][1] + n["screen"][3]) // 2
            try:
                device.click_ui(cx, cy)
                log(f"  射线点击 {suffix} @ ({cx},{cy})")
                return True
            except Exception:
                return False
    return False


def _close_out_popup(device, popup, log=print) -> dict:
    """核验选卡退场或进入强制替换页，返回稳定后的界面。
    不退先射线补点 確定（Invoke 不走交互事件层，个别状态只认射线），再不退试
    キャンセル；两条路都关不掉 = 僵尸弹窗（2026-09-02 实测定性，见
    ZOMBIE_POPUP_MSG）——输入已被全屏卡片锁死，继续任何点击都无效甚至更乱，
    立刻抛错止损等人工重启。"""
    if _wait_popup_gone(device, 6.0, popup):
        return _settle_after_popup(device)
    log("  確定后弹窗未退场，射线补点 確定")
    _ray_click_popup_btn(device, popup, "ButtonSet/Button_Confirm", log=log)
    if _wait_popup_gone(device, 5.0, popup):
        return _settle_after_popup(device)
    if any(on and n["name"] == "Text_Hap" for n, on in _walk_active(popup)):
        raise AbyssStop("侵蚀选择未关闭，请人工检查")
    _ray_click_popup_btn(device, popup, "ButtonSet/Button_Cancel", log=log)
    if _wait_popup_gone(device, 4.0, popup):
        return _settle_after_popup(device)
    raise RuntimeError(ZOMBIE_POPUP_MSG)


def _overlay_popup_open(tree) -> bool:
    """PopupService 下是否有弹窗本体（商店/宝箱等覆盖层开着时场景名仍是 Nether）。"""
    if _front_popups(tree):
        return True
    for n, on in _walk_active_tree(tree):
        b = n.get("button")
        if on and b and "PopupService" in b.get("path", "") and "Popup_" in b.get("path", ""):
            return True
    return False


_TREASURE = "Popup_NetherTreasure(Clone)"
_REPLACED = "Popup_FullScreen_AbyssCodeReplace(Clone)"
_NETHER_RESULTS = {
    _REPLACED: "深渊代码替换结果",
    "Popup_NetherRewards(Clone)": "深渊奖励",
    "Popup_HintBoxNetherEvent(Clone)": "事件结果",
    "Popup_FullScreen_AbyssCodeReceived(Clone)": "获得深渊代码",
    "Popup_FullScreen_AbyssCodeLvUp(Clone)": "深渊代码升级",
    _TREASURE: "开箱结果",
}


def _front_popups(tree):
    """按桥返回的显示顺序读取前景弹窗，包含暂时还没有按钮的遮挡层。"""
    return [n for c in tree.get("canvases", ()) if c["name"] == "Front"
            for n, on in _walk_active(c) if on and n["name"].startswith("Popup_")
            and n["name"].endswith("(Clone)")]


def _result_layer(popups):
    """返回顶层的 (弹窗名, 关闭路径)。已识别但按钮未就绪时路径为空，禁止穿透。"""
    if not popups or popups[-1]["name"] not in _NETHER_RESULTS:
        return None
    name = popups[-1]["name"]
    key = "FullScreenButton" if name == _TREASURE else "FullScreenCloseButton"
    buttons = [n["button"] for n, on in _walk_active(popups[-1])
               if on and n["name"] == key and n.get("button")]
    if name == _TREASURE:
        # 选择页与结果页共用弹窗。等待选卡确认键退场和全屏翻页键挂出。
        if not buttons or any(on and n["name"] == "Button_Confirm" for n, on in _walk_active(popups[-1])):
            return None
    if (len(buttons) == 1 and buttons[0].get("interactable")
            and sum(p["name"] == name for p in popups) == 1):
        path = buttons[0].get("path", "")
        if f"/{name}/" in path and path.endswith("/" + key):
            return name, path
    return name, None


def _overlay_close_btn(tree) -> str | None:
    """覆盖层自带关闭按钮的完整路径：shim 记忆优先，其次弹窗层级内名字含 Close 的
    interactable 按钮（Button_Close/Popup_Close/FullScreenCloseButton——拿码获得
    弹窗 Popup_FullScreen_AbyssCodeReceived 的关就是后者，2026-09-03 实战 LLM 兜底
    点它成功）。只认路径带 Popup 的：底下结算页的同名按钮 Invoke 会穿透（§14.4），
    全树裸找不安全。"""
    layer = _result_layer(_front_popups(tree))
    if layer:
        return layer[1]
    key = None
    # 上层奖励可叠在事件或商店上，不能关闭底层弹窗。
    nodes = [n for n, on in _walk_active_tree(tree) if on]
    for n in reversed(nodes):
        b = n.get("button")
        if b and "/Popup_" in b.get("path", ""):
            key = b["path"].split("/Popup_")[1].split("/")[0]
            break
    if key:
        shim = _load_shims().get(key)
        if shim and "Close" in shim and _button(tree, shim):
            return shim
    for n in reversed(nodes):
        b = n.get("button")
        if b and b.get("interactable") and "close" in n["name"].lower() \
                and (not key or f"/Popup_{key}/" in b.get("path", "")) \
                and ("Popup" in b.get("path", "") or "FullScreen" in n["name"]):
            return b["path"]
    return None


# 覆盖层关闭解法记忆：{弹窗节点名: 完整按钮路径}。LLM 兜底成功后沉淀，下次直接重放。
SHIMS_PATH = LOCAL_DIR / "abyss_shims.json"


def _load_shims() -> dict:
    try:
        return json.loads(SHIMS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_shim(key: str, path: str) -> None:
    shims = _load_shims()
    shims[key] = path
    try:
        SHIMS_PATH.parent.mkdir(parents=True, exist_ok=True)
        SHIMS_PATH.write_text(json.dumps(shims, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


def _close_overlay(device, log=print) -> None:
    """关闭当前覆盖层弹窗（商店/宝箱等）：浮层自带关闭按钮（shim 记忆优先）→ 左上角。
    关闭按钮从树里拿完整路径再点（覆盖层开着时底下地图按钮全变灰，路径重试必失败）。"""
    path = _overlay_close_btn(device.ui_tree(max_nodes=30000))
    if path:
        device.click_by_path(path)
        log(f"  关闭覆盖层 → {path[-50:]}")
        return
    if _skip_overlay_by_corner(device, log=log):
        return
    raise RuntimeError("覆盖层既无关闭按钮也无法左上角跳过")


def _skip_overlay_by_corner(device, log=print) -> bool:
    """无按钮浮层的唯一安全关法：点屏幕最左上角整页跳过。这类页面（確認して次へ/
    拿码确认页）的文本不是射线目标，直接点文本或 Invoke 底层按钮都会穿透（实测
    2026-08-30/09-01）；左上角只会命中全屏接管层。click_ui 优先（全屏层未必是
    Button），click 兜底。
    跳过前留 1.2s 生成窗再复查：跳过瞬间正是下一个代码弹窗的挂出时刻，抢跳会让
    它带着冻结的开场动画出生（僵尸弹窗，ZOMBIE_POPUP_MSG）。发现弹窗即放弃跳过，
    交回调用方循环先处理弹窗。"""
    time.sleep(1.2)
    if _code_popup_on_screen(device):
        log("  左上角跳过前发现代码弹窗挂出，改为先处理弹窗")
        return False
    for call in (device.click_ui, device.click):
        try:
            p = call(0, 0)
        except Exception:
            continue
        if "PullOut" in p or "Retreat" in p:   # 铁律：绝不碰撤退
            raise RuntimeError(f"射线命中撤退按钮 {p}——立即停止")
        log(f"  左上角跳过 (0,0) → {p[-40:]}")
        if not wait_transition_done(device):
            raise RuntimeError("跳过转场疑似卡死（LOADING 不退）——停止点击等待人工")
        return True
    log("  左上角 (0,0) 两次尝试均未命中可点击层（浮层多半自带关闭按钮，下轮改点它）")
    return False


def _ack_received_page(device, led: Ledger, brain, log=print, tree: dict | None = None) -> None:
    """获得页优先读系統文字。同一张卡只入账一次，直发奖励在此认领。"""
    tree = tree or device.ui_tree(max_nodes=30000)
    popup = next((n for n, on in _walk_active_tree(tree)
                  if on and n["name"].startswith("Popup_FullScreen_AbyssCodeReceived")), None)
    if not popup:
        return
    active = [n for n, on in _walk_active(popup) if on]
    labels = {x["name"]: x["text"] for n in active if n["name"] == "AbyssCodeName"
              for x, on in _walk_active(n)
              if on and x["name"] in ("Text", "Text_Hap") and x.get("text")}
    name = labels.get("Text_Hap") or labels.get("Text", "")
    color = next((color for color, prefixes in _CODE_SKILL_COLORS.items()
                  if any(x["name"] == "Text2" and _caption(x.get("text")).startswith(prefixes)
                         for x in active)), None)
    pending = led.grant_ack_pending
    led.grant_ack_pending = None
    if pending and (not name or name == pending):
        log("  拿码确认页（选择时已计入）")
        return
    if "Text_Hap" in labels:
        desc = next((x["text"] for n in active if n["name"] == "TextArea"
                     for x, on in _walk_active(n) if on and x["name"] == "Text" and x.get("text")), "")
        log(f"  [混沌代码] 直接获得 {name} {desc}".rstrip())
    if color:
        if name:
            CODE_COLORS[name] = color
        led.grant(name, color)
        log(f"  获得代码入账: {name} {color}（系統）")
        return
    frame = device.screenshot()
    h, w = frame.shape[:2]
    m = CodeVision().match_code_color(frame, received_region(active, w, h))
    if m:
        color, score = m
        log(f"  获得代码入账: {color}（模板 {score:.2f}）")
    elif brain is not None:
        crop = frame[int(h * 0.1):int(h * 0.8), int(w * 0.2):int(w * 0.8)]
        try:
            data = brain.read_json_from_image(
                crop,
                "这是游戏获得深渊代码的确认页特写。代码图标的主色代表颜色种类："
                "黄=impact、红=rush、蓝=safe、紫=risk。只输出 JSON："
                '{"color": "impact|rush|safe|risk 之一"}', scene="abyss_code")
            c = str(data.get("color", "")).lower()
            if c in ("impact", "rush", "safe", "risk"):
                color = c
                log(f"  获得代码入账: {color}（LLM 视觉）")
        except Exception as e:
            log(f"  获得页视觉定色失败: {e.__class__.__name__}")
    if color:
        led.grant(name, color)
    else:
        led.grant(name, "unknown")
        log("  获得代码页定色失败，先计入总数")


def _inspect_rewards(device, tree, source, floor, log=print):
    """发奖浮层只读图标。战斗结算页可打开详情，返回原页后才允许翻页。"""
    cells = harvest.read_cells(device, tree, source)
    if not cells:
        return tree
    scene = tree.get("scene")
    parents = [n["name"] for n in _front_popups(tree)]
    action = _next_button(tree) if source == "battle" else _result_layer(_front_popups(tree))
    targets = [key for key, _ in cells]

    def original(t):
        if t.get("scene") != scene or [n["name"] for n in _front_popups(t)] != parents:
            return False
        if source == "battle":
            if parents or not action or _result_state(t) != action:
                return False
        elif not action or action[0] != "Popup_NetherRewards(Clone)" or _result_layer(_front_popups(t)) != action:
            return False
        return [harvest.target(n, p) for n, p, _ in harvest.slots(t, source)] == targets

    # 截图与读树之间也可能切页，不能拿截图前的坐标直接点。
    tree = _ready_tree(device, original, "核对奖励格", timeout=3, quiet=0)
    entries = [entry for _, entry in cells]
    origin = "unknown"
    if source == "reward":
        # Popup_NetherRewards 的 Block 会盖住仍标为 interactable 的缩略图。
        # 只读角标，返回后由 _result_step 按原流程关闭已核对的顶层奖励页。
        harvest.name_bags(entries, getattr(device, "_weapon_names", {}))
        if len(parents) >= 2:
            origin = {"Popup_NetherEvent(Clone)": "event", _TREASURE: "treasure"}.get(parents[-2], "unknown")
    elif source == "battle":
        tree = _inspect_battle_items(device, tree, cells, original, log)
    publish("items", source=source, floor=floor, entries=entries, origin=origin)
    labels = [f'{e["tier"]}{e["name"]} ×{e["count"]}' for e in entries if e["bag"] or source == "battle"]
    if labels:
        log("  [收获] " + "、".join(labels))
    return tree


def _inspect_battle_items(device, tree, cells, original, log):
    def detail(t):
        popups = _front_popups(t)
        if t.get("scene") == "ExplorarionNetherResult" and len(popups) == 1:
            name = popups[0]["name"]
            if name in (harvest.DETAIL, "Popup_ItemDetail(Clone)"):
                return _button(t, "/" + name + "/Box/Popup_Close")

    known = getattr(device, "_weapon_names", {})
    targets = [key for key, _ in cells]
    for key, entry in cells:
        mark = entry["mark"]
        if entry["bag"] and mark and mark in known:
            entry["name"] = known[mark]
            continue
        if not key:
            continue
        y, x, path = key
        if not (0 < x < VIEW_W and 0 < y < VIEW_H) or targets.count(key) != 1:
            continue
        try:
            hit = device.click_ui(x, y)
        except BridgeError as exc:
            # 仅处理桥明确在分发点击之前拒绝的遮挡。断连、误点或切页不能推断为成功。
            if str(exc) != f"({x},{y}) 命中 Block，但无 PointerClick 处理器":
                raise
            tree = _ready_tree(device, original, "核对被遮挡的结算页", timeout=3)
            harvest.name_bags([entry], known)
            log("  [收获] 奖励格被遮挡，按图标记录")
            continue
        if hit != path and not (hit or "").startswith(path + "/"):
            raise AbyssStop("奖励格命中异常，未继续点击")
        try:
            tree = _ready_tree(device, detail, "奖励道具详情", timeout=3, quiet=.25)
        except AbyssStop:
            # 部分奖励图标可命中但无详情。只有仍在原页时才允许继续。
            tree = _ready_tree(device, original, "核对原奖励页", timeout=2)
            log("  [收获] 无详情，保留奖励格记录")
            continue
        popup = _front_popups(tree)[-1]
        name = harvest.detail_name(popup)
        if name and (not entry["bag"] or "袋" in name):
            entry["name"] = name
            if entry["bag"] and mark:
                known[mark] = name
        if entry["bag"] and entry["tier"] in ("未知", "普通"):
            # 小图的蓝白问号可能盖过少量袋身颜色，再用详情大图确认。
            tier = harvest.detail_tier(device, popup)
            if tier != "未知":
                entry["tier"] = tier
        device.click_by_path(detail(tree))
        tree = _ready_tree(device, original, "返回原奖励页", timeout=6, quiet=.2)
    device._weapon_names = known
    return tree


def _result_step(device, led: Ledger, brain, log=print, tree: dict | None = None) -> bool:
    """先处理顶层结果，再处理选码、旧版提示和结算按钮。返回是否有动作。
    每个点击后等转场播完再返回——点太快打断 CommonLoad 会卡 LOADING（2026-09-01）。"""
    tree = tree or device.ui_tree(max_nodes=30000)
    # 事件确认后可能先发奖，再单独显示事件说明。退场前不重复点，也不跳过到下一层。
    layer = _result_layer(_front_popups(tree))
    if layer:
        name = layer[0]
        label = _NETHER_RESULTS[name]

        def ready(t):
            current = _result_layer(_front_popups(t))
            if not current or current[0] != name:
                return "changed"
            return current[1]

        fresh = _ready_tree(device, ready, label + "关闭按钮", quiet=0.45)
        close = ready(fresh)
        if close == "changed":
            return False
        if name == "Popup_FullScreen_AbyssCodeReceived(Clone)":
            _ack_received_page(device, led, brain, log=log, tree=fresh)
        elif name == "Popup_FullScreen_AbyssCodeLvUp(Clone)":
            # 升级在选卡时已经记账，下一次直接掉落不能沿用这次的去重标记。
            led.grant_ack_pending = None
        if name == "Popup_NetherRewards(Clone)" and AbyssMode.for_ledger(led) is AbyssMode.REFRESH:
            fresh = _inspect_rewards(device, fresh, "reward", led.floor, log)
        device.click_by_path(close)
        if name not in ("Popup_HintBoxNetherEvent(Clone)", _TREASURE):
            publish("grid", tree=fresh, source="reward", floor=led.floor)
        log(f"  关闭{label} → {close[-60:]}")
        if name != _TREASURE:  # 宝箱可能连续两页使用同一翻页键
            _ready_tree(device, lambda t: ready(t) == "changed", label + "退场", quiet=0)
        if name == _REPLACED:
            _ready_tree(device, lambda t: not _inventory_popup(t) and _result_state(t),
                        "替换列表退场", timeout=10, quiet=.6)
        return True
    # 1) 深渊代码三选一弹窗（elite/boss 常规 + 战斗房稀有掉落同构）
    if _code_popup_present(tree):
        if _replacement_layout(tree):
            _replace_debuff(device, led, tree, log)
        else:
            _handle_code_popup(device, led, brain, log=log)
        return True
    # 2) 无按钮浮层（確認して次へ/拿码确认页 アビスコードを獲得しました 等）——必须
    #    先于结算按钮：浮层挂着时底下 Button_Next 仍 interactable，Invoke 会穿透到
    #    下层页面而浮层卡死（2026-09-01 实战；此前 12000 截断时代 Button_Next 恰好
    #    不可见，歪打正着走左上角）
    if _overlay_present(tree):
        close = _overlay_close_btn(tree)
        if close:
            fresh = _ready_tree(device, _result_state, "奖励浮层", quiet=0.45)
            if _code_popup_present(fresh) or _overlay_close_btn(fresh) != close:
                return False
            device.click_by_path(close)
            publish("grid", tree=fresh, source="reward", floor=led.floor)
            log(f"  关闭浮层 → {close[-50:]}")
            return True
        return _skip_overlay_by_corner(device, log=log)
    # 3) Button_Next 在转场中已亮。Front/Loading(Clone) 直到发奖才消失。
    path = _next_button(tree)
    if path and _result_state(tree) == path:
        fresh = _ready_tree(device, _result_state, "结算按钮")
        if _result_state(fresh) != path:
            return False
        if fresh.get("scene") == "ExplorarionNetherResult" and AbyssMode.for_ledger(led) is AbyssMode.REFRESH:
            fresh = _inspect_rewards(device, fresh, "battle", led.floor, log)
        device.click_by_path(path)
        log(f"  点击 {path.rsplit('/', 1)[-1]}")
        _ready_tree(device, lambda t: t.get("scene") != tree.get("scene") or _result_state(t) != path,
                    "结算后回图", timeout=45)
        if fresh.get("scene") == "ExplorarionNetherResult":
            publish("grid", tree=fresh, source="battle", floor=led.floor)
        return True
    return False


def _code_level(node):
    """卡片上的等级菱形。新码为 0，升级标签至少表示已持有一级。"""
    active = [x for x, on in _walk_active(node) if on]
    lv = next((x for x in active if x["name"] == "AbyssCodeLv"), None)
    count = sum(1 for x, on in _walk_active(lv) if on and x["name"] == "On") if lv else 0
    return max(count, int(any(x["name"] == "Label_LvUp" for x in active)))


def _sync_slots(popup, led) -> bool:
    for area, visible in _walk_active(popup):
        if not visible or area["name"] != "Amount_AbyssCode":
            continue
        for n, active in _walk_active(area):
            if not active or n["name"] != "Text":
                continue
            m = re.fullmatch(r"(\d+)\s*/\s*(\d+)", (n.get("text") or "").strip())
            if m and 0 <= int(m[1]) <= int(m[2]) and int(m[2]) > 0:
                total, led.carry_cap = map(int, m.groups())
                if AbyssMode.for_ledger(led) is AbyssMode.CLASSIC:
                    led.held_extra = max(0, total - sum(led.buffs.values()))
                else:
                    led.slots = total
                return True
    return False


def _code_options(tree):
    """只读可见卡片。开场动画中的 +9999999、隐藏负面标题和半组卡片都不能用于选择。"""
    popups = _front_popups(tree)
    if popups and not popups[-1]["name"].startswith("Popup_AbyssCodeSelect"):
        return None
    popup = next((n for n, active in _walk_active_tree(tree)
                  if active and n["name"].startswith("Popup_AbyssCodeSelect")), None)
    if not popup:
        return None
    options = []
    rerolls = 0
    for n, active in _walk_active(popup):
        if not active:
            continue
        if n["name"] == "Button_Reroll" and n.get("button", {}).get("interactable"):
            rerolls = next((int(x["text"]) for x, on in _walk_active(n)
                            if on and x["name"] == "Value" and (x.get("text") or "").isdigit()), 0)
        m = re.fullmatch(r"Code_([123])", n["name"])
        if not m:
            continue
        name = desc = power = ""
        hap = False
        for x, on in _walk_active(n):
            if not on:
                continue
            if x["name"] == "AbyssCodeName":
                for label, visible in _walk_active(x):
                    if visible and label["name"] in ("Text", "Text_Hap"):
                        name = (label.get("text") or "").strip()
                        hap = label["name"] == "Text_Hap"
                        if hap:
                            break
            if x["name"] == "TextArea":
                desc = next((v["text"] for v, visible in _walk_active(x)
                             if visible and v["name"] == "Text" and v.get("text")), "")
            if x["name"] == "PowerUP":
                power = next(((v["text"] or "").replace(",", "").strip()
                              for v, visible in _walk_active(x)
                              if visible and v["name"] == "Value" and v.get("text")), "")
        if not name or (hap and not desc) or not re.fullmatch(r"-?\d+", power):
            return None
        options.append(dict(idx=int(m[1]), level=_code_level(n), name=name, debuff=hap,
                            desc=desc, power=int(power), screen=n.get("screen"),
                            icon=next((x.get("screen") for x, on in _walk_active(n)
                                       if on and x["name"] == "Sprite_AbyssSkill2"), None),
                            color=CODE_COLORS.get(name)))
    if len(options) != 3 or len({o["debuff"] for o in options}) != 1:
        return None
    return sorted(options, key=lambda o: o["idx"]), rerolls


def _handle_code_popup(device, led: Ledger, brain, log=print) -> None:
    """侵蚀卡按效果强制选取，普通卡按颜色和等级选择。"""
    tree = _ready_tree(device, _code_options, "三张代码及效果加载")
    popup = next(n for n, on in _walk_active_tree(tree)
                 if on and n["name"].startswith("Popup_AbyssCodeSelect"))
    _sync_slots(popup, led)
    options, rerolls = _code_options(tree)
    mode = AbyssMode.for_ledger(led)
    debuff = options[0]["debuff"]
    if debuff and mode is AbyssMode.CLASSIC:
        raise AbyssStop("旧版出现刷新版负面代码，暂停检查")
    unknown = [o for o in options if not o["color"]]
    if unknown:
        if debuff:
            # 颜色只影响账本。即使截图失败，仍能按描述选择负面效果。
            try:
                _classify_codes_vision(device, unknown, None, log=log)
            except Exception as exc:
                log(f"  负面代码定色失败（{type(exc).__name__}），按效果选取")
        else:
            _classify_codes_vision(device, unknown, brain, log=log)
    if debuff:
        verb, idx = "take", pick_debuff(options)
        log("  [侵蚀] 优先保生存，候选 " + " / ".join(o["desc"] for o in options))
        log(f"  [侵蚀] 选择 {options[idx]['name']}：{options[idx]['desc']}")
    else:
        verb, idx = mode.planner.pick_code(options, led, rerolls)
    log(f"  代码弹窗: {[(o['name'], o['color'], o['power']) for o in options]} → {verb}")
    if verb == "skip" and led.total_codes() >= led.carry_cap:
        log(f"  持码 {led.total_codes()}/{led.carry_cap}，无可选升级")
    elif verb == "skip" and mode is AbyssMode.REFRESH and not led.optional_slots():
        log("  预计本段侵蚀将跨过整百，为强制负面代码留 1 格")
    if verb == "reroll":
        device.click_by_path(_popup_btn(popup, "Button_Reroll"))

        def rerolled(t):
            current = _code_options(t)
            return current if current and current[1] < rerolls else None

        _ready_tree(device, rerolled, "重摇完成")
        return
    if verb == "skip":
        device.click_by_path(_popup_btn(popup, "Button_Cancel"))   # 受け取らない
        _close_out_popup(device, popup, log=log)
        return
    o = options[idx]
    device.click_by_path(_popup_btn(popup, f"Code_{o['idx']}/AbyssCode_{o['idx']}"))
    confirm = _popup_btn(popup, "Button_Confirm")
    _ready_tree(device, lambda t: _button(t, confirm), "代码确认")
    device.click_by_path(confirm)
    color = o["color"] or "unknown"
    settled = _close_out_popup(device, popup, log=log)
    if _replacement_layout(settled):
        if not debuff:
            raise AbyssStop("普通代码进入替换页，未自动替换")
        _replace_debuff(device, led, settled, log, expected=o)
        return
    led.grant(o["name"], color, o["level"])
    led.grant_ack_pending = o["name"]
    if debuff:
        publish("debuff", floor=led.floor, name=o["name"], description=o["desc"])
    level = f" Lv.{led.levels[o['name']]}" if mode is AbyssMode.REFRESH else ""
    log(f"  拿码 {o['name']}{level}（{color}，战力 {o['power']}）")


def _popup_btn(popup, suffix: str) -> str:
    for n, active in _walk_active(popup):
        if active and "button" in n and n["button"]["path"].endswith(suffix):
            return n["button"]["path"]
    raise RuntimeError(f"弹窗内未找到 {suffix}")


def _classify_codes_vision(device, options, brain, log=print) -> None:
    """未知名代码定色：主图标模板匹配（快、零 token）→ 不中的才 LLM 视觉兜底。
    同色系主图标完全相同（图鉴四系实測，docs/12 §14.11），只有右下菱形（效果）与
    边框（稀有度）因码而异——图鉴每系取一纯净竖条做模板即可代表全系。"""
    if not options:
        return
    frame = device.screenshot()
    vision = CodeVision()
    rest = []
    for o in options:
        if not o.get("screen"):
            continue
        x0, y0, x1, y1 = o["screen"]
        color = vision.icon_color(frame, o["icon"]) if o.get("icon") else None
        if color:
            o["color"] = color
            if o.get("name"):
                CODE_COLORS[o["name"]] = color
            log(f"  图标定色: {o['name']} → {color}")
            continue
        w, h = x1 - x0, y1 - y0
        m = vision.match_code_color(frame, (x0 + int(w * .03), y0 + int(h * .03),
                                            x1 - int(w * .03), y0 + int(h * .7)))
        if m:
            color, score = m
            o["color"] = color
            if o["name"]:
                CODE_COLORS[o["name"]] = color
            log(f"  模板定色: {o['name']} → {color}（{score:.2f}）")
        else:
            rest.append(o)
    if not rest or brain is None:
        return
    for o in rest:
        if not o.get("screen"):
            continue
        x0, y0, x1, y1 = o["screen"]
        crop = frame[y0 + 20:y0 + 170, x0 + 150:x1 - 150]   # 大方块图标区（卡片上部中央）
        if crop.ndim != 3 or crop.shape[0] < 20 or crop.shape[1] < 20:
            continue
        try:
            data = brain.read_json_from_image(
                crop,
                "这是游戏深渊代码（buff）卡片的图标特写。大方块图标的边框/主色代表颜色种类："
                "黄=impact、红=rush、蓝=safe、紫=risk。只输出 JSON："
                '{"color": "impact|rush|safe|risk 之一"}', scene="abyss_code")
            color = str(data.get("color", "")).lower()
            if color in ("impact", "rush", "safe", "risk"):
                o["color"] = color
                if o["name"]:
                    CODE_COLORS[o["name"]] = color
                log(f"  视觉定色: {o['name']} → {color}（已入注册表）")
        except Exception as e:
            log(f"  视觉定色失败 {o['name']}: {e.__class__.__name__}")


def _walk_all(tree):
    for c0 in tree.get("canvases", []):
        def walk(n):
            yield n
            for c in n.get("children", []):
                yield from walk(c)
        yield from walk(c0)


def _choice_target(tree, suffix, labels):
    """只在目标按钮下找完整标题。早期界面只提供文字时也必须有唯一的可见坐标。"""
    popups = _front_popups(tree)
    if len(popups) > 1:
        return None
    nodes = [n for n, on in (_walk_active(popups[0]) if popups else _walk_active_tree(tree)) if on]
    buttons = [n for n in nodes if n.get("button", {}).get("path", "").endswith(suffix)]
    expected = None
    if buttons:
        if len(buttons) != 1 or not buttons[0]["button"].get("interactable"):
            return None
        expected = buttons[0]["button"]["path"]
        nodes = [n for n, on in _walk_active(buttons[0]) if on]
    else:
        group = suffix.rsplit("/", 1)[0] + "/"
        if any(group in n.get("button", {}).get("path", "") for n in nodes):
            return None  # 按钮组存在但目标缺失，不能借用另一个按钮的同名文字
        # 缺少按钮层级的旧界面沿用原日文。通用的“返回”“继续”“确定”必须核对按钮路径。
        labels = labels[:1]
    targets = set()
    for n in nodes:
        s = n.get("screen")
        label = _caption(n.get("text"))
        if (label in labels and s and 0 <= s[0] < s[2] <= VIEW_W and 0 <= s[1] < s[3] <= VIEW_H):
            targets.add(((s[0] + s[2]) // 2, (s[1] + s[3]) // 2, label, expected))
    return targets.pop() if len(targets) == 1 else None


def _click_choice(device, target, log):
    x, y, label, expected = target
    hit = device.click_ui(x, y) or ""
    if ("PullOut" in hit or "Retreat" in hit
            or (expected and hit != expected and not hit.startswith(expected + "/"))):
        raise AbyssStop(f"『{label}』射线命中异常：{hit}，停止点击")
    log(f"  点击『{label}』({x},{y})")


def _loss_prompt(tree) -> str | None:
    """战败弹窗不能交给通用奖励逻辑关闭，也不能因恰好在目标层就报归还成功。"""
    game_over = False
    for n, on in _walk_active_tree(tree):
        if on and n["name"] == "Popup_Confirm_Insurance(Clone)":
            return "insurance"
        if on and n["name"] == "Popup_NetherGameOver(Clone)":
            game_over = True
    return "defeated" if game_over else None


def _gate_present(tree) -> bool:
    # 归还二次确认、持码列表都把续行页留在下层，按钮仍可交互。
    popups = _front_popups(tree)
    if popups:
        return len(popups) == 1 and bool(re.fullmatch(
            r"Popup_Co[nm]firm_ExploreContinue(?:_New)?\(Clone\)", popups[0]["name"]))
    # “返回”“继续”在多个页面通用，缺少弹窗标识的旧界面只接受原有日文组合。
    labels = {_caption(n["text"]) for n, on in _walk_active_tree(tree) if on and n.get("text")}
    return {"続行する", "帰還する"} <= labels


def _resolve_heal(device, led: Ledger, log=print) -> None:
    """回复房三选一（浄化-30侵蚀 / 休憩+30%HP / 変換）——按 pick_heal 选卡+確定。"""
    verb = AbyssMode.for_ledger(led).planner.pick_heal(led)
    card, labels = {"purify": ("Cleanse", ("浄化", "净化")), "rest": ("Rest", ("休憩", "休息")),
                    "convert": ("Change", ("変換", "转换"))}[verb]
    suffix = f"/Anim/Contnet/{card}/Button"

    def target(t, confirm=False):
        popups = _front_popups(t)
        if popups and (len(popups) != 1 or popups[0]["name"] != "Popup_NetherRecover(Clone)"):
            return None
        if not confirm:
            return _choice_target(t, suffix, labels)
        if popups:
            # 新版的确定键三张卡共用，选中标记也必须落在预期卡片上。
            cards = [n for n, on in _walk_active(popups[0])
                     if on and "/Anim/Contnet/" in n.get("button", {}).get("path", "")]
            selected = [n["button"]["path"] for n in cards
                        if any(on and x["name"] == "Selected" for x, on in _walk_active(n))]
            if cards and (len(selected) != 1 or not selected[0].endswith(suffix)):
                return None
        if _button(t, "/Button_Confirm"):
            return _choice_target(t, "/Anim/ButtonSet/Button_Confirm", ("確定", "确定"))

    for confirm, label in ((False, labels[1]), (True, "确认")):
        tree = _ready_tree(device, lambda t: target(t, confirm), "回复房" + label)
        _click_choice(device, target(tree, confirm), log)
    if verb == "rest":
        led.hp_lost_pct = max(0, led.hp_lost_pct - 30)
        if AbyssMode.for_ledger(led) is AbyssMode.REFRESH and led.fallen:
            log(f"  [回复房] 倒下 {led.fallen} 人，已选择休憩回血复活")
            led.fallen = 0
    if verb == "purify":
        led.erosion = max(0, led.erosion - 30)


def _event_popup(tree):
    return next((n for n, on in _walk_active_tree(tree)
                 if on and n["name"] == "Popup_NetherEvent(Clone)"), None)


def _event_overlay_present(tree) -> bool:
    return _event_popup(tree) is not None


def _walk_node(n):
    yield n
    for c in n.get("children", []):
        yield from _walk_node(c)


def _is_locked_text(t: str) -> bool:
    """locked 常驻层文案（与效果行同 screen 叠加，26F/28F 勘探实测）——非效果行。"""
    return bool(re.search(r"条件を満たしていないため|選択できません|未满足条件|条件未满足|无法选择|不能选择", _caption(t)))


def _collect_event_options(tree) -> tuple[list[dict], dict]:
    """从 UI 树收集事件选项卡，返回 (options, btn_map)。

    options: [{"title", "desc", "screen"}]（屏外装饰卡已排除）
    btn_map: title -> button info dict（selectable 判定/確定用）

    效果行收集规则（2026-09-03 重做，26F/28F 勘探 dump 实锤）：效果文本挂在选项卡
    Button 子树内；而弹窗外的 HUD/图例/活动倒计时（'MAXまで'）/角色名（'アリシア'）
    等 Text 节点遍布全树——旧版全树取 Text 按 x 邻域（±20）归组、y 无上界，把这些
    统统串进 desc（41F 事故 desc 出现 'MAXまでMAX'），真实「浸食率20上昇/HP減少」
    行反而可能因中心 x 偏出邻域被漏、代价当 0。现按卡子树收集：y 排序拼接；卡子树
    无效果行（直挂布局，42F 实测）回退 popup 子树内 x 邻域法（限定 popup + y 上界
    =卡底+60 + y 排序）。
    """
    def _subtree_desc(root) -> str:
        parts = [(c["screen"][1], c["text"])
                 for c, visible in _walk_active(root)
                 if visible and c.get("name") == "Text" and c.get("text")
                 and c.get("screen") and not _is_locked_text(c["text"])]
        return "".join(t for _, t in sorted(parts))

    popup = _event_popup(tree)
    if popup is None:
        return [], {}
    popup_nodes = [n for n, on in _walk_active(popup) if on]
    cards = []      # (树节点, button dict, title, title screen)
    for n in popup_nodes:
        b = n.get("button")
        if not b:
            continue
        tnode = next((c for c, visible in _walk_active(n)
                      if visible and c.get("name") == "TitleText" and (c.get("text") or "").strip()), None)
        if tnode:
            cards.append((n, b, tnode.get("text"), tnode.get("screen")))
    options, btn_map = [], {}
    for node, b, tt, tscr in cards:
        if not tscr or not (0 <= tscr[0] < tscr[2] <= VIEW_W and 0 <= tscr[1] < tscr[3] <= VIEW_H):
            continue            # 仍在滑入或未完成布局，不能拿标题坐标点击
        desc = _subtree_desc(node)
        if not desc:
            s0, s1 = tscr[0], tscr[2]
            ytop, ybot = tscr[1], tscr[3] + 60
            parts = sorted((x["screen"][1], x["text"])
                           for x in popup_nodes
                           if x.get("name") == "Text" and x.get("text")
                           and x.get("screen") and not _is_locked_text(x["text"])
                           and s0 - 20 <= (x["screen"][0] + x["screen"][2]) / 2 <= s1 + 20
                           and ytop <= x["screen"][1] <= ybot)
            desc = "".join(t for _, t in parts)
        # 免费离开卡只有标题，缺失效果行也要参与比较。
        options.append({"title": tt, "desc": desc, "screen": tscr})
        btn_map[tt] = b
    return options, btn_map


_EVENT_CONFIRM = "/Popup_NetherEvent(Clone)/Anim/ButtonSet/Button_Confirm"


def _event_blocked(tree):
    # 事件可留在获码、奖励等其他弹窗后面，按钮仍显示为可用。
    return any(on and n["name"].startswith("Popup_") and n["name"].endswith("(Clone)")
               and n["name"] != "Popup_NetherEvent(Clone)" for n, on in _walk_active_tree(tree))


def _event_choices_ready(tree):
    """事件外壳先于卡片出现。可用选项、代价和点击位置都要稳定，不能隔着动画按确认。"""
    popup = _event_popup(tree)
    if not popup or _event_blocked(tree):
        return None
    active = [n for n, on in _walk_active(popup) if on]
    if any(n["name"] == "SkipButton" for n in active):
        return None
    options, buttons = _collect_event_options(tree)
    # 只数当前激活的卡槽。四门事件可有 4 张，其他事件经常只有 2 或 3 张。
    slots = sum(bool(re.fullmatch(r"Choice\d+", n["name"])) for n in active)
    paths = [n["button"]["path"] for n in active if n.get("button")
             and re.search(r"/Choice\d+/Button$", n["button"]["path"])]
    if (not options or len(options) != len(buttons) or len(options) != len(set(paths))
            or (slots and slots != len(options)) or not any(b.get("interactable") for b in buttons.values())):
        return None
    return tuple((o["title"], o["desc"], buttons[o["title"]]["path"],
                  buttons[o["title"]]["interactable"], tuple(o["screen"])) for o in options)


def _wait_event_choices(device):
    return _ready_tree(device, _event_choices_ready, "事件卡片加载并可选", timeout=30, quiet=0.4)


def _selected_event_paths(tree):
    """旧界面若没有 Selected 标记则返回 None，空集合表示尚未选中。"""
    popup = _event_popup(tree)
    if not popup:
        return None
    selected = set()
    marked = False
    for n, on in _walk_active(popup):
        b = n.get("button")
        if not on or not b or not re.search(r"/Choice\d+/Button$", b["path"]):
            continue
        for x, visible in _walk_active(n):
            if x["name"] == "Selected":
                marked = True
                if visible:
                    selected.add(b["path"])
    return selected if marked else None


def _choose_event_card(device, tree, title, log=print):
    """只点击当前卡片的标题区域。命中别的卡片时绝不提交。"""
    options, buttons = _collect_event_options(tree)
    button = buttons.get(title)
    if not button or not button.get("interactable"):
        raise AbyssStop(f"事件选项『{title}』不可用")
    path = button["path"]
    selected = _selected_event_paths(tree)
    if selected != {path}:
        card = next(o for o in options if o["title"] == title)
        x0, y0, x1, y1 = card["screen"]
        x, y = (x0 + x1) // 2, (y0 + y1) // 2
        log(f"  选择事件『{title}』({x},{y})")
        try:
            hit = device.click_ui(x, y) or ""
        except Exception as exc:
            raise AbyssStop("事件卡片点击失败，未确认") from exc
        hit_card = re.search(r"/Choice\d+/Button(?:/|$)", hit or "")
        if "PullOut" in hit or "Retreat" in hit or (hit_card and not path.endswith(hit_card[0].rstrip("/"))):
            raise AbyssStop(f"未点中『{title}』，未确认")

    def confirmed(t):
        confirm = _button(t, _EVENT_CONFIRM)
        if not confirm or _event_blocked(t):
            return None
        picked = _selected_event_paths(t)
        if picked is None and selected is None:
            return confirm
        if picked and picked != {path}:
            raise AbyssStop(f"事件选中项与『{title}』不符，未确认")
        if picked == {path} and _collect_event_options(t)[1].get(title, {}).get("path") == path:
            return confirm

    ready = _ready_tree(device, confirmed, "事件选项选中", timeout=8)
    device.click_by_path(_button(ready, _EVENT_CONFIRM))
    log("  点击 確定")


def _event_result(device, before, led, brain, log, *, battle_strategy: StrategySource = BattleStrategy.AUTO):
    """同场景空白帧不算完成。先处理叠在事件上的掉码，再比较下一轮卡片。"""
    before_ids = [(o["title"], o["desc"]) for o in _collect_event_options(before)[0]]

    def outcome(t):
        sc = t.get("scene")
        if sc in ("ExplorationBattle", "ExplorarionNetherResult"):
            return sc
        if _code_popup_present(t) or _overlay_present(t):
            return "reward"
        if _event_overlay_present(t):
            # 选中和退场动画会平移卡片，位置变化不代表下一轮。
            cards = _event_choices_ready(t)
            if cards and [row[:2] for row in cards] != before_ids and not _button(t, _EVENT_CONFIRM):
                return cards
            return None
        return _map_ready(t) if _unlocked(t) and not _overlay_popup_open(t) else None

    for _ in range(12):
        result = _ready_tree(device, outcome, "事件结果", timeout=45)
        if result.get("scene") != "Nether":
            resolve_battle(device, led, brain, log=log, battle_strategy=battle_strategy)
            return "settled"
        if _code_popup_present(result) or _overlay_present(result):
            _result_step(device, led, brain, log=log, tree=result)
            continue
        return "next_round" if _event_overlay_present(result) else "back_map"
    raise AbyssStop("事件结果浮层未关闭")


def _resolve_event(device, led: Ledger, brain, log=print, *,
                   battle_strategy: StrategySource = BattleStrategy.AUTO, routes=()) -> None:
    """事件房按卡片收集并解析效果，可疑时用模型复核，再按当前版本规则排序。
    事件可能连续多轮（31F 实测：第一轮確定后又弹第二轮营地事件），逐轮处理直到
    回图或触发内置战斗。"""
    from .abyss_plan import effective_erosion_cost, parse_event_desc

    def one_round(tree):
        options, btn_map = _collect_event_options(tree)
        parsed = [parse_event_desc(o["desc"]) for o in options]
        risky = any(p["erosion_unknown"] for p in parsed)
        if brain is not None and risky:
            try:
                frame = device.screenshot()
                titles_line = "、".join(o["title"] for o in options)
                data = brain.read_json_from_image(
                    frame,
                    "这是深渊事件弹窗截图，选项卡标题从左到右：" + titles_line + "。"
                    "逐个读出每个选项卡内标注的效果行（绿=收益/橙=代价）。只输出 JSON："
                    '{"options": [{"title": "标题", "hp_cost": 0, "erosion_cost": 0, '
                    '"erosion_gain": 0, "hp_gain": 0, "coin_cost": 0, '
                    '"code_gain": false, "item_gain": false}]}；数值没有就填 0，'
                    "布尔没有就填 false，不要漏掉任何一张卡。",
                    scene="abyss_event")
                by_title = {str(x.get("title", "")).strip(): x
                            for x in data.get("options", []) if isinstance(x, dict)}
                n_hit = 0
                for o, p in zip(options, parsed):
                    j = by_title.get(o["title"])
                    if not j:
                        continue
                    n_hit += 1
                    p["erosion_cost"] = max(p["erosion_cost"], int(j.get("erosion_cost") or 0))
                    p["hp_cost"] = max(p["hp_cost"], int(j.get("hp_cost") or 0))
                    p["coin_cost"] = max(p["coin_cost"], int(j.get("coin_cost") or 0))
                    p["erosion_gain"] = int(j.get("erosion_gain") or 0) or p["erosion_gain"]
                    p["hp_gain"] = int(j.get("hp_gain") or 0) or p["hp_gain"]
                    p["code_gain"] = not p["chaos_code"] and bool(p["code_gain"] or j.get("code_gain"))
                    p["item_gain"] = bool(p["item_gain"] or j.get("item_gain"))
                    if p["erosion_unknown"] and (p["erosion_cost"] or p["erosion_gain"]):
                        p["erosion_unknown"] = False
                log(f"  [事件] LLM 复读 {n_hit}/{len(options)} 卡，代价取并集较大值")
            except Exception as e:
                log(f"  [事件] LLM 复读失败（{e.__class__.__name__}）——按树读保守值决策")

        def _p_summary(p: dict) -> str:
            seg = []
            if p.get("success_pct") is not None:
                seg.append(f"成功率{p['success_pct']}%")
            if p["hp_cost"]:
                seg.append(f"HP-{p['hp_cost']}%")
            if p["hp_gain"]:
                seg.append(f"HP+{p['hp_gain']}%")
            if p["erosion_cost"]:
                seg.append(f"侵+{p['erosion_cost']}")
            if p["erosion_gain"]:
                seg.append(f"侵-{p['erosion_gain']}")
            if p["erosion_unknown"]:
                seg.append("侵?未知")
            if p["coin_gain"]:
                seg.append(f"币+{p['coin_gain']}")
            if p["coin_cost"]:
                seg.append(f"币-{p['coin_cost']}")
            if p["chaos_code"]:
                seg.append("强制混沌代码")
            elif p["code_gain"]:
                seg.append("码")
            if p["item_gain"]:
                seg.append("物")
            if p["special_battle"]:
                seg.append("特殊战斗")
            if p["key_gain"]:
                seg.append(f"钥匙+{p['key_gain']}")
            if p["key_cost"]:
                seg.append(f"钥匙-{p['key_cost']}")
            return "+".join(seg) or "无额外代价或奖励"

        log("  [事件解析] " + "；".join(
            f"『{o['title']}』{_p_summary(p)}" for o, p in zip(options, parsed)))

        # 以按钮可操作状态为准，锁定提示可能在模板里常驻。
        selected = [i for i, o in enumerate(options) if btn_map[o["title"]].get("interactable")]
        mode = AbyssMode.for_ledger(led)
        choices = [parsed[i] for i in selected]
        if mode is AbyssMode.REFRESH:
            k = selected[mode.planner.pick_event(choices, led, routes=routes)]
        else:
            k = selected[mode.planner.pick_event(choices, led)]
        title, p = options[k]["title"], parsed[k]
        log(f"  事件『{title}』效果={p!r}")
        _choose_event_card(device, tree, title, log)
        publish("event_choice", coins=p["coin_gain"], keys=p["key_gain"])
        led.hp_lost_pct = max(0, led.hp_lost_pct + p["hp_cost"] - p["hp_gain"])
        led.erosion = max(0, led.erosion - p["erosion_gain"] + effective_erosion_cost(p))
        led.coins = max(0, led.coins + p["coin_gain"] - p["coin_cost"])
        led.keys = max(0, led.keys + p["key_gain"] - p["key_cost"])
        return _event_result(device, tree, led, brain, log, battle_strategy=battle_strategy)

    for _round in range(6):
        if one_round(_wait_event_choices(device)) != "next_round":
            return
    raise AbyssStop("事件连续超过 6 轮，请人工检查")


def _collect_shop_offers(tree) -> tuple[list[dict], int | None]:
    """余额仅认弹窗头部。300 币也可能是鉴定透镜，必须核对激活的装备缩略图。"""
    offers, coins = [], None
    popup = next((n for n, on in _walk_active_tree(tree)
                  if on and n.get("name") == "Popup_NetherShop(Clone)"), None)
    if popup is None:
        return offers, 0
    for n, on in _walk_active(popup):
        if on and n.get("name") == "NetherCoinHeader":
            for x in _walk_node(n):
                if x.get("name") == "Coin":
                    for v in _walk_node(x):
                        if v.get("name") == "Value" and v.get("text"):
                            m = re.search(r"(\d+)", str(v["text"]).replace(",", ""))
                            if m:
                                coins = int(m.group(1))
    listings = (n for n, on in _walk_active(popup) if on and n["name"].startswith("List_NetherShop"))
    for slot, lst in enumerate(listings):
        if not lst.get("children"):
            continue
        active = [x for x, on in _walk_active(lst) if on]
        btn = next((x for x in active if x["name"] == "Button_Price" and x.get("button")), None)
        if not btn:
            continue
        name = next((x["text"] for x in active if x["name"] == "TextName" and x.get("text")), "")
        price = next((int(x["text"]) for x in active
                      if x["name"] == "Text" and (x.get("text") or "").isdigit()), 0)
        equipment = any(x["name"] == "EquipmentNether" for x in active)
        code = not equipment and any(x["name"] == "AbyssCode" for x in active)
        bag = equipment and "袋" in name
        item = not equipment and not code and any(x["name"] == "Thumbnail_Item_Value" for x in active)
        offers.append({"name": name, "price": price, "code": code, "item": item, "slot": slot,
                       "buyable": bool(btn["button"].get("interactable")),
                       "color": CODE_COLORS.get(name) if code else None,
                       "icon": next((x.get("screen") for x in active
                                     if x["name"] == "Sprite_AbyssSkill2"), None),
                       "bag": bag, "gold_bag": bag and price == GOLD_BAG_PRICE,
                       "sold": any(x["name"] == "SoldOut" for x in active),
                       "screen": btn.get("screen"), "btn": btn["button"]["path"]})
    return offers, coins


def _shop_confirm_btn(tree) -> str | None:
    return _button(tree, "Popup_Confirm_NetherShop(Clone)/Box/Contents/"
                   "Popup_ButtonSet2/Button_Confirm")


def _verify_purchase(tree, offer, coins, mode=AbyssMode.REFRESH, *, final_shop=False):
    popup = next((n for n, on in _walk_active_tree(tree)
                  if on and n["name"] == "Popup_Confirm_NetherShop(Clone)"), None)
    if not popup:
        return False
    price = offer["price"]
    if offer.get("sold") or not offer.get("buyable", True) or not 0 < price <= coins:
        return False
    refresh = mode is AbyssMode.REFRESH
    reserve = GOLD_BAG_PRICE if refresh and not final_shop else 0
    if refresh and offer.get("gold_bag") and price == GOLD_BAG_PRICE:
        kind = "EquipmentNether"
    elif refresh and final_shop and offer.get("bag"):
        kind = "EquipmentNether"
    elif refresh and final_shop and offer.get("item"):
        kind = "Thumbnail_Item_Value"
    elif offer.get("code") and offer.get("color") and price <= coins - reserve:
        kind = "AbyssCode"
    else:
        return False
    nodes = [n for n, on in _walk_active(popup) if on]
    amounts = {n["name"]: (n.get("text") or "").replace(",", "") for n in nodes
               if n["name"] in ("ValueBefore", "ValueAfter")}
    return (any(n["name"] == kind for n in nodes)
            and any(n.get("text") == offer["name"] for n in nodes)
            and amounts.get("ValueBefore") == str(coins)
            and amounts.get("ValueAfter") == str(coins - price))


def _shop_buy_one(device, offer: dict, led: Ledger, log=print, *, final_shop=False) -> None:
    coins = led.coins
    # 两行第一格同路径，Invoke 会买错。射线点实际格子后再校验品名和余额。
    x0, y0, x1, y1 = offer["screen"]
    device.click_ui((x0 + x1) // 2, y1 - 30)
    tree = _ready_tree(device, _shop_confirm_btn, "商店购买确认")
    if not _verify_purchase(tree, offer, coins, AbyssMode.for_ledger(led), final_shop=final_shop):
        raise AbyssStop("商品类型、名称或扣款金额不符，未确认购买")
    device.click_by_path(_shop_confirm_btn(tree))
    log(f"  商店购买 {offer['name']}（{offer['price']} 深渊币）")

    def purchased(t):
        if _shop_confirm_btn(t):
            return None
        if _overlay_present(t):
            return "reward"
        items, balance = _collect_shop_offers(t)
        if items and balance == coins - offer["price"] and any(
                x["sold"] and x["name"] == offer["name"] and x["price"] == offer["price"]
                and x["slot"] == offer["slot"] for x in items):
            return "sold"

    tree = _ready_tree(device, purchased, "商店发奖")
    reward = {}
    if _overlay_present(tree):
        close = _overlay_close_btn(tree)
        if not close or "/Popup_NetherShop(" in close:
            raise AbyssStop("商店奖励页未找到关闭按钮")
        if offer.get("bag") and AbyssMode.for_ledger(led) is AbyssMode.REFRESH:
            bags = [entry for _, entry in harvest.read_cells(device, tree, "reward") if entry["bag"]]
            if len(bags) == 1:
                reward = dict(tier=bags[0]["tier"], mark=bags[0]["mark"])
        device.click_by_path(close)
        _ready_tree(device, lambda t: purchased(t) == "sold", "商品售罄")
    led.coins = coins - offer["price"]
    publish("purchase", floor=led.floor, name=offer["name"], price=offer["price"],
            code=offer["code"], bag=offer.get("bag", False), **reward)
    if offer["code"]:
        led.grant(offer["name"], offer["color"])


def _resolve_shop(device, led: Ledger, brain, log=print, *, routes: tuple[Route, ...] | None = None) -> None:
    """刷新版末店取消金袋预算。旧版仍按原配额直接买码。"""
    mode = AbyssMode.for_ledger(led)
    refresh = mode is AbyssMode.REFRESH
    final_shop = False
    floor = led.floor

    def stocked(t):
        if _shop_confirm_btn(t):
            raise AbyssStop("商店已有购买确认，请先人工检查")
        items, coins = _collect_shop_offers(t)
        if items and coins is not None and all(o["sold"] or (o["name"] and o["price"]) for o in items):
            return items, coins

    for turn in range(7):  # 货架最多 6 格，每次购买后重新读取库存和余额
        tree = _ready_tree(device, stocked, "商店货架")
        offers, led.coins = _collect_shop_offers(tree)
        if refresh and turn == 0:
            # 进房时账本尚未 +1，从弹窗接手时则已经对过账。优先用现场层数和道路。
            floor = (_map_ready(tree, mode) or {}).get("floor", led.floor + int(routes is not None))
            future = shop_routes(tree) or routes or ()
            final_shop = mode.planner.spend_down(led, floor, future)
            policy = "预计最后一家，先买装备袋再用余款" if final_shop else "优先金袋，预留下一只金袋预算"
            log(f"  商店 {floor}F，目标 {led.target_floor}F，{policy}")

        available = [o for o in offers if o["buyable"] and not o["sold"] and o["screen"]
                     and 0 < o["price"] <= led.coins]
        reserve = GOLD_BAG_PRICE if refresh and not final_shop else 0
        codes = [o for o in available if o["code"] and o["price"] <= led.coins - reserve]
        # 买得起装备袋时无需先截图识别代码。买后重新读货架，按实际余额继续决策。
        offer = next((o for o in available if refresh and o["gold_bag"]), None)
        if not offer:
            unknown = [o for o in codes if not o["color"]]
            if unknown and not (final_shop and any(o["bag"] for o in available)):
                _classify_codes_vision(device, unknown, brain, log=log)
            offer = (mode.planner.pick_last_purchase(available, led, floor=floor) if final_shop
                     else mode.planner.pick_shop_code(codes, led))
        if offer:
            _shop_buy_one(device, offer, led, log=log, final_shop=final_shop)
            continue
        if refresh and codes and led.total_codes() < led.carry_cap and not led.optional_slots():
            log("  预计本段侵蚀将跨过整百，为强制负面代码留 1 格")
        log(f"  商店结束，剩余 {led.coins} 币")
        _close_shop(device, log=log)
        return
    raise AbyssStop("商店购买次数异常")


def _close_shop(device, log=print) -> None:
    """商店按 X 走人（用户确认）——走通用覆盖层关闭（shim 记忆→关闭按钮→左上角）。"""
    _close_overlay(device, log=log)


def _collect_treasure_options(tree) -> tuple[list[dict], dict]:
    """宝箱弹窗三卡（Popup_NetherTreasure/Anim/Contnet/Select/{Key,Hp,Abyss}，Contnet
    是游戏内拼写）→ (options, btn_map)。kind=key/hp/erosion，代价数字从卡内文本提取
    （'HP-40%'/'浸食+40'/Value'-1'），读不到按 9999 保守（只会沦为最后兜底）。"""
    popup = next((n for n, on in _walk_active_tree(tree)
                  if on and n["name"].startswith("Popup_NetherTreasure")), None)
    if popup is None:
        return [], {}
    kind_map = {"key": "key", "hp": "hp", "abyss": "erosion"}
    sel = next((n for n in _walk_node(popup)
                if n.get("name") == "Select"
                and any(c.get("name", "").lower() in kind_map
                        for c in n.get("children", []))), None)
    if sel is None:
        return [], {}
    options, btn_map = [], {}
    for node in sel.get("children", []):
        kind = kind_map.get(node.get("name", "").lower())
        btn = next((x.get("button") for x, on in _walk_active(node) if on and x.get("button")), None)
        if kind is None or btn is None:
            continue
        blob = "".join(x.get("text") or "" for x in _walk_node(node) if x.get("text"))
        m = re.search(r"(\d+)", blob)
        n = int(m.group(1)) if m else 9999
        options.append({"kind": kind,
                        "key_cost": n if kind == "key" else 0,
                        "hp_cost": n if kind == "hp" else 0,
                        "erosion_cost": n if kind == "erosion" else 0,
                        "interactable": bool(btn.get("interactable"))})
        btn_map[kind] = btn["path"]
    return options, btn_map


def _open_treasure(device, led, brain, log=print) -> None:
    """宝箱房（2026-09-03 实测改约）：开箱方式三选一是必答题——旧版先点 X 离开不可行，
    X 关掉弹窗但房不完成，Front 层候选全锁且弹窗不重弹（候选 0 卡死，现场复现）。
    流程：等弹窗选项卡挂全 → 规划器选卡 → 確定 → 排空开箱结算回图。"""
    tree = _ready_tree(device, lambda t: _collect_treasure_options(t)[0], "宝箱选项")
    options, btn_map = _collect_treasure_options(tree)
    log("  [宝箱] " + "；".join(
        f"{o['kind']}-{o['key_cost'] + o['hp_cost'] + o['erosion_cost']}"
        + ("" if o["interactable"] else "×不可选") for o in options))
    k = AbyssMode.for_ledger(led).planner.pick_treasure(options, led)
    o = options[k]
    device.click_by_path(btn_map[o["kind"]])
    log(f"  宝箱选卡 → {o['kind']}")
    suffix = "/Popup_NetherTreasure(Clone)/Anim/ButtonSet/Button_Confirm"
    tree = _ready_tree(device, lambda t: _button(t, suffix), "宝箱确认")
    device.click_by_path(_button(tree, suffix))
    log("  宝箱確定")
    if o["kind"] == "hp":
        led.hp_lost_pct += o["hp_cost"]
    elif o["kind"] == "erosion":
        led.erosion += o["erosion_cost"]      # HUD 对账会以实测回填
    else:
        led.keys = max(0, led.keys - o["key_cost"])   # 宝箱钥匙（HUD 对账回填）
    def outcome(t):
        if _code_popup_present(t) or _overlay_present(t):
            return "reward"
        if _unlocked(t) and not _overlay_popup_open(t):
            return "map"

    for _ in range(10):
        tree = _ready_tree(device, outcome, "开箱结果", quiet=0.5)
        state = outcome(tree)
        if state == "map":
            return
        _result_step(device, led, brain, log=log, tree=tree)
        time.sleep(PACING)
    raise AbyssStop("开箱后未能回图")


def _multipliers(tree) -> list[str]:
    """倍率弹窗的倍率值列表（"1"/"2"/"3"…）。旧版 UI=『1倍』整文本；2026-09 版=
    数值 Value 节点与『倍』单位节点相邻成对（Value 在左，包围盒略重叠）。读不到 []。"""
    active = [n for n, on in _walk_active_tree(tree) if on and n.get("text")]
    texts = [n["text"].strip() for n in active]
    old = [t for t in texts if re.fullmatch(r"\d+\s*倍", t)]
    if old:
        return [m[:-1].strip() for m in old]
    vals = []
    for b in (n for n in active
              if n["text"].strip() == "倍" and n.get("screen")):
        bs = b["screen"]
        near = [n for n in active
                if n.get("name") == "Value" and n.get("screen")
                and abs(n["screen"][3] - bs[3]) < 20       # 与『倍』同行
                and -25 <= bs[0] - n["screen"][2] < 45]    # 紧贴其左
        vals.extend(n["text"].strip() for n in near)
        if not near:
            return []  # 倍率单位已出现，数值仍未就绪
    return vals


def _settled_floor(tree):
    if tree.get("scene") != "NetherTop":
        return None
    for n, on in _walk_active_tree(tree):
        if on and n["name"] == "Scene_NetherResult":
            for x, path in _walk_path(n):
                if path.endswith("/ScoreList/FloorScore/Base/Value"):
                    text = (x.get("text") or "").strip()
                    if text.isdigit() and 1 <= int(text) <= AbyssMode.CLASSIC.max_floor:
                        return int(text)
    return None


def _gate_floor(tree, mode):
    _check_map_mode(tree, mode)
    hud = _map_ready(tree, mode)
    if not hud:
        raise AbyssStop("续行页未读到层数，未使用入场券")
    floor = hud["floor"]
    # 旧版某些页面 HUD 已显示下一层，按续行窗口标明的层号校对。
    if mode is AbyssMode.CLASSIC:
        popups = _front_popups(tree)
        for n, on in (_walk_active(popups[-1]) if popups else _walk_active_tree(tree)):
            if not on or not n.get("text"):
                continue
            match = re.match(r"(?:次のフロア|下一(?:楼)?层)[（(：:第]*(\d+)", _caption(n["text"]))
            if match and floor == int(match[1]):
                floor -= 1
                break
    if not 1 <= floor <= mode.max_floor or floor % 10:
        raise AbyssStop("续行页层数异常，未使用入场券")
    return floor


_SEND_POPUP = "Popup_SelectItemSendBase(Clone)"
_SEND_BUTTONS = f"/{_SEND_POPUP}/Anim/Contnet/ItemList/Popup_ButtonSet2/"


@dataclass(frozen=True)
class _SendBox:
    capacity: int
    filled: int
    choices: tuple[tuple[int, int, str], ...]  # y、x、按钮路径，按实际画面排序
    confirm: str | None
    cancel: str


def _read_send_box(tree) -> _SendBox | None:
    """只处理独立的安全箱。格子从上方 ItemN 读取，候选仅取下方列表可见的格子。"""
    popups = [n for n, on in _walk_active_tree(tree)
              if on and n["name"].startswith("Popup_") and n["name"].endswith("(Clone)")]
    if len(popups) != 1 or popups[0]["name"] != _SEND_POPUP:
        return None

    def child(parent, name):
        return next((n for n in parent.get("children", ()) if n.get("active", True)
                     and n["name"] == name), {})

    content = child(child(popups[0], "Anim"), "Contnet")
    slots = [n for n in child(content, "SelectItem").get("children", ())
             if n.get("active", True) and re.fullmatch(r"Item\d+", n["name"])]
    # 实机选中后 Empty 仍作为底图显示。只看 Item 判定占用，并与下方 Select 数量核对。
    if not slots or any(not (child(n, "Empty") or child(n, "Item")) for n in slots):
        return None
    filled = sum(bool(child(n, "Item")) for n in slots)
    cancel = _button(tree, _SEND_BUTTONS + "Button_Cancel")
    confirm = _button(tree, _SEND_BUTTONS + "Button_Confirm")
    if not cancel or (filled and not confirm):
        return None

    area = child(child(content, "ItemList"), "List")
    if child(area, "Empty") and not filled:
        return _SendBox(len(slots), 0, (), None, cancel)
    scroll = child(area, "ScrollerV")
    if not scroll.get("screen"):
        return None
    left, top, right, bottom = scroll["screen"]
    choices = []
    selected = 0
    for row in child(scroll, "Container").get("children", ()):
        if not row.get("active", True) or row["name"] != "CellView(Clone)":
            continue
        for tile in row.get("children", ()):
            if not tile.get("active", True) or not tile["name"].startswith("Thumbnail_ContentAll_Nether"):
                continue
            if child(tile, "Select"):
                selected += 1
                continue
            for n, on in _walk_active(tile):
                btn = n.get("button", {})
                path = btn.get("path", "")
                if not (on and btn.get("interactable") and n.get("screen")
                        and "/ItemList/List/ScrollerV/Container/" in path and path.endswith("/Waiting/Button")):
                    continue
                x0, y0, x1, y1 = n["screen"]
                x, y = (x0 + x1) // 2, (y0 + y1) // 2
                if left < x < right and top < y < bottom and min(x1 - x0, y1 - y0) >= 20:
                    choices.append((y, x, path))
                break
    if filled != selected or not (choices or filled):
        return None  # 仍在加载、选中状态未同步，不能把空白帧当空列表
    return _SendBox(len(slots), filled, tuple(sorted(choices)), confirm, cancel)


def _send_items(device, log=print) -> None:
    """游戏已将稀有物品排在前面。每选一件，都等待安全箱格数和列表选中状态同步。"""
    tree = _ready_tree(device, _read_send_box, "安全箱物品加载")
    box = _read_send_box(tree)
    visible = dict(harvest.read_cells(device, tree, "send")) if box.choices else {}
    selected = []
    while box.filled < box.capacity and box.choices:
        y, x, path = box.choices[0]
        hit = device.click_ui(x, y)
        if hit != path and not (hit or "").startswith(path + "/"):
            raise AbyssStop(f"安全箱选择命中异常：{hit}，未寄送")

        def advanced(t):
            current = _read_send_box(t)
            if current and current.capacity == box.capacity and current.filled == box.filled + 1:
                return current

        tree = _ready_tree(device, advanced, "安全箱选中物品", quiet=0.2)
        box = _read_send_box(tree)
        if (y, x, path) in visible:
            selected.append(visible[(y, x, path)])
        log(f"  [安全箱] 已放入 {box.filled}/{box.capacity}")
    if box.filled and box.confirm:
        device.click_by_path(box.confirm)
        log(f"  [安全箱] 寄送 {box.filled} 格物品")
    else:
        device.click_by_path(box.cancel)
        log("  [安全箱] 没有可寄送的物品")
    _ready_tree(device, lambda t: not any(on and n["name"] == _SEND_POPUP
                                         for n, on in _walk_active_tree(t)), "安全箱关闭")
    if box.filled and box.confirm:
        publish("sent", count=box.filled, entries=selected)


_RETURN_CONFIRM = "/Popup_Confirm_Button2(Clone)/Box/Contents/Popup_ButtonSet2/Button_Confirm"


def _return_confirmation(tree):
    """归还的二次确认与其他操作共享弹窗。仅核对最上层正文，不接受下层的“返回”。"""
    popups = _front_popups(tree)
    if not popups or popups[-1]["name"] != "Popup_Confirm_Button2(Clone)":
        return None
    active = [n for n, on in _walk_active(popups[-1]) if on]
    buttons = [n for n in active if n.get("button", {}).get("path", "").endswith(_RETURN_CONFIRM)]
    if len(buttons) != 1 or not buttons[0]["button"].get("interactable"):
        return None
    labels = [_caption(n["text"]) for n in active if n.get("text")]
    if any(re.search(r"DMM|購入|消費|购买|消耗|宝石|魔晶石|撤退|放弃", label) for label in labels):
        return None
    if any(re.match(r"^(?:本当に帰還しますか|(?:确定|确认|真的|是否)(?:要)?(?:返回|归还)吗?)[?？]", label)
           for label in labels):
        return buttons[0]["button"]["path"]


def boss_floor_continue(device, led: Ledger, settle: bool, log=print) -> None:
    """续行只用 1 倍，按列表顺序填满安全箱。两版各自判断目标层。"""
    mode = AbyssMode.for_ledger(led)
    settle = settle or mode.planner.ticket_decision(led) == "settle"
    action, labels = ("Cancel", ("帰還する", "返回")) if settle else ("Confirm", ("続行する", "继续"))
    def target(t):
        if _gate_present(t):
            return _choice_target(t, "/Popup_ButtonSet2/Button_" + action, labels)

    tree = _ready_tree(device, target, f"续行页『{labels[1]}』按钮")
    if _gate_floor(tree, mode) != led.floor:
        raise AbyssStop("无法确认续行页层数，未使用入场券")
    _click_choice(device, target(tree), log)
    if settle:
        tree = _ready_tree(device, lambda t: _button(t, _RETURN_CONFIRM) or _settled_floor(t),
                           "归还确认")
        if _button(tree, _RETURN_CONFIRM):
            path = _return_confirmation(tree)
            if not path:
                raise AbyssStop("归还确认内容不符，未点击")
            device.click_by_path(path)
        result = _ready_tree(device, lambda t: _settled_floor(t) == led.floor, "归还结算", timeout=45)
        publish("grid", tree=result, source="returned", floor=led.floor)
        _reconcile_classic_counts(result, led, log)
        return
    _use_ticket(device, log)

    def next_stage(t):
        return _button(t, _SEND_BUTTONS + "Button_Cancel") or (_unlocked(t) and not _overlay_popup_open(t))

    tree = _ready_tree(device, next_stage, "安全箱或地图")
    _finish_continuation(device, mode, tree, log)


def _finish_continuation(device, mode, tree, log):
    """续行已扣券。正常续行和中途接手都先寄送，再等地图解锁。"""
    _check_map_mode(tree, mode)
    if _button(tree, _SEND_BUTTONS + "Button_Cancel"):
        _send_items(device, log)
    tree = _ready_tree(device, lambda t: _unlocked(t) and not _overlay_popup_open(t)
                       and _map_ready(t, mode), "续行回图", timeout=45)
    _check_map_mode(tree, mode)
    return tree


def reconcile(device, led: Ledger, log=print, tree=None) -> dict:
    """HUD 对账（HUD 为准回填账本）。返回差值。"""
    from .abyss_ui import read_hud
    hud = hud_from_tree(tree) if tree is not None else read_hud(device)
    diff = {}
    for k, v in hud.items():
        old = getattr(led, k, None)
        if old is not None and old != v:
            diff[k] = (old, v)
        setattr(led, k, v)
    publish("balance", **hud)
    if diff:
        log(f"  [对账] HUD 回填: {diff}")
    return diff


# 四色列表是原始持码，顶部计量条已经扣除了冲突色，不能用来还原配额。
# 顺序与持码页 Tab1..Tab4 一致。不同语言的别名不能额外占用一个页签。
_CODE_SKILL_COLORS = {
    "impact": ("インパクトコード", "冲击代码"),
    "rush": ("ラッシュコード", "冲锋代码"),
    "safe": ("セーフコード", "安全代码"),
    "risk": ("リスクコード", "风险代码"),
}
_CODE_LIST = "/Popup_NetherAbyssCodeList(Clone)/Anim/"


def _inventory_popup(tree):
    return next((n for n, on in _walk_active_tree(tree)
                 if on and n["name"] == "Popup_NetherAbyssCodeList(Clone)"), None)


_REPLACE_CONFIRM = "Popup_AbyssCode_Replace(Clone)"
_REPLACE_BUTTON = _CODE_LIST + "CodeList/Left/Box/LAnim/Layout_CodeReplace/Button_Replace"
_REPLACE_OK = f"/{_REPLACE_CONFIRM}/Box/Contents/Popup_ButtonSet2/Button_Confirm"


def _replacement_layout(tree):
    popup = _inventory_popup(tree)
    if popup:
        return next((n for n, on in _walk_active(popup)
                     if on and n["name"] == "Layout_CodeReplace"), None)


def _check_code_replacement(tree):
    # 替换模式和持码列表共用弹窗，普通列表中也有这行隐藏的提示。
    popup = _inventory_popup(tree)
    if popup and (_replacement_layout(tree) or any(
            on and re.search(r"入れ替える対象|请选择要替换的深渊代码", _caption(n.get("text")))
            for n, on in _walk_active(popup))):
        raise AbyssStop("持码已满，游戏要求替换代码，请先在游戏内选择要替换的代码")


def _replacement_page(tree, confirming=False):
    """读实际选中的新旧码。非空页默认选中第一张，此时「请选择」提示已隐藏。"""
    popups = _front_popups(tree)
    layout = _replacement_layout(tree)
    if not layout or not popups:
        return None
    if confirming:
        if len(popups) < 2 or popups[-1]["name"] != _REPLACE_CONFIRM:
            return None
        popups = popups[:-1]
    if popups[-1] is not _inventory_popup(tree):
        return None
    parts = {n["name"]: n for n, on in _walk_active(layout) if on}
    after = parts.get("ReplaceDetail_After")
    if not after or len(_card_names(after)) != 1:
        return None
    name, = _card_names(after)
    if not any(on and x["name"] == "Text_Hap" and x.get("text") == name
               for x, on in _walk_active(after)):
        raise AbyssStop("替换目标不是强制负面代码，未自动替换")
    before = _card_names(parts["ReplaceDetail_Before"]) if "ReplaceDetail_Before" in parts else ()
    tab = _inventory_tab(tree)
    if tab and len(before) <= 1:
        return name, before[0] if before else None, *tab


def _replacement_cards(tree):
    """多行 CellView 的按钮路径可能相同，只用可见卡片中心点选。"""
    popup = _inventory_popup(tree)
    viewport = next((n.get("screen") for n, on in _walk_active(popup)
                     if on and n["name"] == "ScrollerV"), None)
    for row, active in _walk_active(popup):
        if not active or row["name"] != "CellView(Clone)":
            continue
        for card in row.get("children", []):
            names = _card_names(card)
            if len(names) != 1 or any(on and x["name"] == "Text_Hap" for x, on in _walk_active(card)):
                continue
            for n, on in _walk_active(card):
                b, rect = n.get("button", {}), n.get("screen")
                if not (on and rect and b.get("interactable") and b["path"].endswith("/Waiting/Button")):
                    continue
                x, y = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
                if (0 < x < VIEW_W and 0 < y < VIEW_H and
                        (not viewport or viewport[0] < x < viewport[2] and viewport[1] < y < viewport[3])):
                    yield names[0], _code_level(card), (x, y, names[0], b["path"])


def _select_replacement(device, led, tree, page, color, log):
    """遍历已持有的颜色页签，选择对当前配置影响最小的可见增益。"""
    name, old, first, _ = page
    colors = tuple(_CODE_SKILL_COLORS)
    levels, counts, candidates = {}, {}, []

    def switch(t, tab):
        current = _replacement_page(t)
        if not current or current[0] != name:
            raise AbyssStop("替换页发生变化，未切换页签")
        if current[2] != tab:
            path = _button(t, _CODE_LIST + f"CodeList/Right/Tab/Tab{tab}/Button_Tab")
            if not path:
                raise AbyssStop("替换页签不可用")
            device.click_by_path(path)

        def ready(fresh):
            state = _replacement_page(fresh)
            if state and state[0] == name and state[2] == tab:
                return state

        return _ready_tree(device, ready, "替换列表加载", timeout=6, quiet=.4)

    for tab in [first] + [i for i in range(1, 5) if i != first]:
        tree = switch(tree, tab)
        _, items = _inventory_tab(tree)
        source = colors[tab - 1]
        levels.update(items)
        counts[source] = sum(items.values())
        for held, diamonds, _ in _replacement_cards(tree):
            if held not in items or held == name:
                continue
            # 优先保留已升级的代码，同级尽量不减少目标色，最后沿用默认选中项。
            loss = max(0, min(items[held], led.quota.get(source, 0) - counts[source]
                              + items[held] - int(source == color)))
            candidates.append(((diamonds, loss, source != color, held != old), tab, held))
        if len(levels) >= led.slots:
            break
    if not candidates or name in levels:
        raise AbyssStop("没有可安全替换的普通代码")
    _, tab, old = min(candidates, key=lambda c: c[0])
    if _replacement_page(tree)[2] != tab:
        tree = switch(tree, tab)
    if _replacement_page(tree)[1] != old:
        target = next((target for held, _, target in _replacement_cards(tree) if held == old), None)
        if not target:
            raise AbyssStop("待替换代码已不可见")
        _click_choice(device, target, log)

    def selected(t):
        state = _replacement_page(t)
        if state and state[:3] == (name, old, tab):
            return _button(t, _REPLACE_BUTTON)

    tree = _ready_tree(device, selected, "替换前后代码一致", timeout=6)
    device.click_by_path(selected(tree))
    return tab, old, levels, counts


def _confirm_replacement(device, tab, old, name):
    def confirmation(t):
        state = _replacement_page(t, True)
        if state and state[:3] == (name, old, tab) and _card_names(_front_popups(t)[-1]) == (old, name):
            return _button(t, _REPLACE_OK)

    tree = _ready_tree(device, confirmation, "核对替换确认页", timeout=6)
    device.click_by_path(confirmation(tree))

    def replaced(t):
        popups = _front_popups(t)
        layer = _result_layer(popups)
        if layer and layer[0] == _REPLACED and _card_names(popups[-1]) == (old, name):
            return layer[1]

    return _ready_tree(device, replaced, "核对替换结果", timeout=12)


def _replacement_color(result):
    # 结果页的第二个系統为新码，中文客户端也可能显示日文计量条说明。
    summary = next((_caption(n.get("text")) for n, on in _walk_active(_front_popups(result)[-1])
                    if on and n["name"] == "Text2"), "")
    matches = [(summary.rfind(prefix), key) for key, prefixes in _CODE_SKILL_COLORS.items()
               for prefix in prefixes if prefix in summary]
    return max(matches)[1] if matches else None


def _replace_debuff(device, led, tree, log, expected=None):
    """强制负面码满格时才替换。重新接手可从列表或专用二次确认页开始。"""
    if AbyssMode.for_ledger(led) is not AbyssMode.REFRESH:
        raise AbyssStop("旧版不自动替换代码")
    popups = _front_popups(tree)
    confirming = bool(popups and popups[-1]["name"] == _REPLACE_CONFIRM)
    tree = _ready_tree(device, lambda t: _replacement_page(t, confirming), "核对满码替换页", timeout=6)
    page = _replacement_page(tree, confirming)
    name, old, first, _ = page
    if expected and name != expected["name"]:
        raise AbyssStop("替换页负面代码与选取不符，未点击")
    if not _sync_slots(_inventory_popup(tree), led) or led.slots != led.carry_cap:
        raise AbyssStop("未确认持码已满，未替换")
    after = next(n for n, on in _walk_active(_replacement_layout(tree))
                 if on and n["name"] == "ReplaceDetail_After")
    color = expected["color"] if expected else CODE_COLORS.get(name)
    if not color:
        icon = next((n.get("screen") for n, on in _walk_active(after)
                     if on and n["name"] == "Sprite_AbyssSkill2"), None)
        if icon and not confirming:
            try:
                color = CodeVision().icon_color(device.screenshot(), icon)
            except Exception:
                log("  [侵蚀] 替换页图标定色失败，回图后校准")
    desc = next((x["text"] for area, on in _walk_active(after) if on and area["name"] == "TextArea"
                 for x, visible in _walk_active(area) if visible and x["name"] == "Text" and x.get("text")), "")
    if not confirming:
        tab, old, levels, counts = _select_replacement(device, led, tree, page, color, log)
    else:
        levels, counts = {}, {}
        tab = first
        if not old or old not in {held for held, _, _ in _replacement_cards(tree)}:
            raise AbyssStop("确认页无法核实原增益，未替换")

    result = _confirm_replacement(device, tab, old, name)
    color = _replacement_color(result) or color
    if len(levels) == led.slots:
        led.levels, led.buffs = levels, counts
    source = tuple(_CODE_SKILL_COLORS)[tab - 1]
    removed = led.levels.pop(old, 1)
    led.buffs[source] = max(0, led.buffs.get(source, 0) - removed)
    led.slots -= 1
    led.grant(name, color or "unknown")
    led.grant_ack_pending = None
    publish("debuff", floor=led.floor, name=name, description=desc)
    log(f"  [侵蚀] 持码已满，已用 {name} 替换 {old}，持码 {led.slots}/{led.carry_cap}")


def _inventory_tab(tree):
    """返回激活页签序号和 {名称: 等级}，过滤列表的隐藏模板和左侧预览。"""
    popup = _inventory_popup(tree)
    if not popup:
        return None
    tab = None
    levels = {}
    for n, on in _walk_active(popup):
        if not on:
            continue
        if re.fullmatch("Tab[1-4]", n["name"]) and any(
                active and x["name"] == "Selected_Tab" for x, active in _walk_active(n)):
            tab = int(n["name"][-1])
        if n["name"] != "CellView(Clone)":
            continue
        for card in n.get("children", []):
            name = next((x["text"] for label, active in _walk_active(card)
                         if active and label["name"] == "AbyssCodeName"
                         for x, visible in _walk_active(label)
                         if visible and x["name"] in ("Text", "Text_Hap") and x.get("text")), None)
            if name and not name.startswith(("アビスコード名", "ハプニングコード名", "深渊代码名", "混沌代码名")):
                levels[name] = max(1, min(3, _code_level(card)))
    return (tab, levels) if tab else None


_CODE_COUNT_NODES = {"ImpactCode": "impact", "RushCode": "rush",
                     "ReduceCode": "safe", "IncreaseCode": "risk"}
_CODE_PIP_LIT = 60.0


def read_code_counts(tree):
    """旧版结算的 H5 是计奖数量，第一页动画中的零为占位值。"""
    if _button(tree, "/Scene_NetherResult/ButtonGroup/Skip/Button_Skip"):
        return {}
    counts = {}
    for n in _walk_all(tree):
        color = _CODE_COUNT_NODES.get(n["name"])
        if not color or color in counts:
            continue
        for item, path in _walk_path(n):
            if "/H5/" in path and item["name"] == "Value":
                value = (item.get("text") or "").strip().replace(",", "")
                if value.isdigit():
                    counts[color] = int(value)
                    break
    return counts


def _reconcile_classic_counts(tree, led, log):
    if AbyssMode.for_ledger(led) is not AbyssMode.CLASSIC:
        return
    counts = read_code_counts(tree)
    if not counts:
        return
    # 实测带回道具页显示蓝 7 红 6，归还前列表和账本均为蓝 5 红 4（9/47）。
    # 只有总数与持码格数一致时才用计奖页补全未知颜色，不能把奖励加成算作持码。
    if len(counts) == 4 and sum(counts.values()) == led.total_codes():
        led.buffs = counts
        led.held_extra = 0
    log(f"[旧版结算] 计奖数量 {counts}，局内持码 {led.total_codes()}/{led.carry_cap}")


def _pip_lit(frame, rect) -> bool:
    x0, y0, x1, y1 = rect
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    patch = frame[max(0, cy - 2):cy + 3, max(0, cx - 2):cx + 3]
    if patch.size == 0:
        return False
    return float(patch.reshape(-1, 3).mean(axis=0).max()) >= _CODE_PIP_LIT


def _read_gauge_counts(frame, info) -> dict:
    """头部 Info_AbyssCode 四个 Skill 组件：按色系标签分组数点亮格。"""
    counts = {}
    for sk in (n for n in _walk_node(info) if n.get("name", "").startswith("Skill")):
        label = next((x.get("text") or "" for x in _walk_node(sk)
                      if x.get("name") == "Text" and (x.get("text") or "").strip()), "")
        color = next((c for c, names in _CODE_SKILL_COLORS.items() if _caption(label).startswith(names)), None)
        pips = sorted((g["screen"] for g in _walk_node(sk)
                       if g.get("name", "").startswith("ACGauge") and g.get("screen")),
                      key=lambda r: r[0])
        if color and pips:
            counts[color] = sum(1 for r in pips if _pip_lit(frame, r))
    return counts


def restore_held_codes(device, led: Ledger, log=print) -> None:
    """旧版按计量条和总数恢复，刷新版按列表逐码读取等级。"""
    mode = AbyssMode.for_ledger(led)
    if led.floor == 0 and mode is AbyssMode.REFRESH:
        return
    tree = device.ui_tree(max_nodes=30000)
    _check_map_mode(tree, mode)
    _check_code_replacement(tree)
    if _overlay_present(tree) or (_overlay_popup_open(tree) and not (_gate_present(tree) or _inventory_popup(tree))):
        return
    if not _inventory_popup(tree):
        path = _button(tree, "/Button_AbyssCode")
        if not path:
            log("[恢复] 未找到持码入口")
            return
        device.click_by_path(path)
    def classic_info(t):
        popup = _inventory_popup(t)
        if popup:
            return next((n for n, visible in _walk_active(popup)
                         if visible and n["name"] == "Info_AbyssCode"), None)

    classic = mode is AbyssMode.CLASSIC
    tree = _ready_tree(device, classic_info if classic else _inventory_tab, "持码列表", quiet=0.5)
    try:
        if classic:
            try:
                led.buffs = _read_gauge_counts(device.screenshot(), classic_info(tree))
            except Exception as exc:
                log(f"[旧版恢复] 计量条截图失败（{type(exc).__name__}），仅校准总数")
            _sync_slots(_inventory_popup(tree), led)
            log(f"[旧版恢复] 持码 {led.total_codes()}/{led.carry_cap}，各色 {led.buffs}")
            return
        _sync_slots(_inventory_popup(tree), led)
        levels, counts = {}, {}
        first, _ = _inventory_tab(tree)
        for tab in [first] + [i for i in range(1, 5) if i != first]:
            if tab != first:
                path = _button(tree, _CODE_LIST + f"CodeList/Right/Tab/Tab{tab}/Button_Tab")
                if not path:
                    continue
                device.click_by_path(path)

                def selected(t):
                    current = _inventory_tab(t)
                    return current if current and current[0] == tab else None

                tree = _ready_tree(device, selected, "持码页签", quiet=0.4)
            _, items = _inventory_tab(tree)
            color = tuple(_CODE_SKILL_COLORS)[tab - 1]
            counts[color] = sum(items.values())
            CODE_COLORS.update(dict.fromkeys(items, color))
            levels.update(items)
            if led.slots is not None and len(levels) >= led.slots:
                break
        led.buffs, led.levels = counts, levels
        log(f"[恢复] 持码 {led.total_codes()}/{led.carry_cap}，已读 {len(levels)} 种，各色总等级 {counts}")
    finally:
        path = _button(device.ui_tree(max_nodes=30000), _CODE_LIST + "Button_Close")
        if path:
            device.click_by_path(path)
        _ready_tree(device, lambda t: not _inventory_popup(t), "持码列表关闭")


def _locked_treasure(tree):
    """旧版关闭未开的宝箱后仅剩当前房可点。绝不重进普通房或点穿浮层。"""
    if (_map_mode(tree) is not AbyssMode.CLASSIC or _overlay_popup_open(tree)
            or _overlay_present(tree) or _gate_present(tree) or _code_popup_present(tree)):
        return None
    paths = [n["button"]["path"] for n, on in _walk_active_tree(tree)
             if on and n.get("button", {}).get("interactable") and "MapFloor_" in n["button"]["path"]]
    if len(paths) == 1 and "/Back/MapFloor_Single_Treasure(Clone)/" in paths[0]:
        return paths[0]


def _wait_map_stable(device, led: Ledger | None = None, brain=None, log=print) -> dict:
    """以同一帧的 HUD、转场和弹窗状态判稳，过滤动画占位值。"""
    mode = AbyssMode.for_ledger(led) if led is not None else None
    locked_since = None

    def ready(t):
        nonlocal locked_since
        if _settled_floor(t):
            return ("settled", _settled_floor(t))
        if _code_popup_present(t):
            return "code"
        if _overlay_present(t):
            return "overlay"
        if mode:
            _check_map_mode(t, mode)
        hud = _map_ready(t, mode)
        if not hud:
            return None
        if _gate_present(t) or _overlay_popup_open(t):
            return (hud, tuple(n["name"] for n, on in _walk_active_tree(t)
                               if on and n["name"].startswith("Popup_")))
        if _unlocked(t):
            return hud
        # 仅给关掉宝箱后的锁图留出动画时间，正常房间无需等待。
        if mode is AbyssMode.CLASSIC and _locked_treasure(t):
            now = time.monotonic()
            if locked_since is None:
                locked_since = now
            if now - locked_since >= 2:
                return ("treasure", hud)
        else:
            locked_since = None

    return _ready_tree(device, ready, "地图解锁或房间弹窗", timeout=35)


def _overlay_present(tree) -> bool:
    """结算/事件结果类浮层（会挡住候选读取，须先排空）。"""
    popups = _front_popups(tree)
    if popups:
        # 战败、确认和奖励页都可能写着“确认后继续”。不借下层提示点穿其他弹窗。
        return bool(_result_layer(popups))
    # 兼容没有独立弹窗节点的旧版全屏提示。
    return any(on and _caption(n.get("text")) in (
        "確認して次へ", "确认后继续", "報酬獲得", "QUESTCLEAR",
        "アビスコードを獲得しました。", "已获得深渊代码。")
        for n, on in _walk_active_tree(tree))


def _press_recenter(device, log=print) -> None:
    """現在地へ：镜头归位到当前房间（屏外候选随镜头回中进入视口）。"""
    tree = device.ui_tree(max_nodes=30000)
    for n in _walk_all(tree):
        if n["name"] == "Button_Reset" and "button" in n:
            device.click_by_path(n["button"]["path"])
            time.sleep(1.5)
            return
    log("  [recenter] 未找到 現在地へ 按钮")


# ---- 入场流（NetherTop → 深渊地图，实测 2026-08-30） --------------------------------


def _walk_active_tree(tree):
    for c in tree.get("canvases", []):
        yield from _walk_active(c)


# 仅旧版使用检查点。
_STAGE_CELL_RE = re.compile(r"^\d+F$")


def _stage_scroller(tree):
    """地点选择页检查点列表的视口节点（CheckPoint 卡片里的 ScrollerV）。"""
    for root, ok in _walk_active_tree(tree):
        if not ok or root.get("name") != "CheckPoint":
            continue
        for n in _walk_node(root):
            if n.get("name") == "ScrollerV" and n.get("screen"):
                return n
    return None


def _stage_cells(tree) -> list[tuple[str, dict, bool]]:
    """检查点列表的层号格 [(文本, 节点, 是否可见)]（含 EnhancedScroller 屏外缓冲格）。"""
    scroller = _stage_scroller(tree)
    if scroller is None:
        return []
    out = []
    for n, act in _walk_active(scroller):
        if n.get("name") != "List_StageSelect" or not n.get("screen"):
            continue
        t = next((c.get("text") for c in _walk_node(n) if c.get("text")), "")
        t = (t or "").strip()
        if _STAGE_CELL_RE.match(t):
            out.append((t, n, act))
    return out


def _cell_center_hittable(node, act: bool, vp) -> bool:
    """格子中心是否落在列表视口内（视口外的格子射线点不到：会命中遮罩/卡片底）。"""
    if not act:
        return False
    s = node["screen"]
    cx, cy = (s[0] + s[2]) // 2, (s[1] + s[3]) // 2
    return vp[0] + 2 <= cx <= vp[2] - 2 and vp[1] + 2 <= cy <= vp[3] - 2


def _drag_stage_list(device, vp, log=print, down: bool = True) -> None:
    """检查点列表滑一屏。down=True 从下往上拖（内容上移=往下滚），反之回滚。"""
    x0, y0, x1, y1 = vp[:4]
    span = max(y1 - y0, 3)
    cx = (x0 + x1) // 2
    lo, hi = y0 + round(span * 0.22), y0 + round(span * 0.78)
    if down:
        device.swipe(cx, hi, cx, lo, duration_ms=450)
    else:
        device.swipe(cx, lo, cx, hi, duration_ms=450)
    log("  [检查点] 列表" + ("下滑一屏" if down else "上滑一屏"))


def _checkpoint_caption(tree, floor: int) -> bool:
    # 带数字边界，不能把 110F 当成 10F。
    return any(on and re.search(rf"(?<!\d){floor}Fからゲームを|从{floor}F开始游戏", _caption(n.get("text")))
               for n, on in _walk_active_tree(tree))


def _checkpoint_picked(tree, floor: int) -> bool:
    """初始副标题就有 10F，必须同时确认所选卡片和层数。"""
    kind = "Start" if floor == 1 else "CheckPoint"
    for c in tree.get("canvases", []):
        for n, path in _walk_path(c):
            if path.endswith(f"/Layout_Checkpoint/{kind}/Button/RootUI/Selected"):
                if not n.get("active", True):
                    return False
                if floor == 1:
                    return True
    return floor != 1 and _checkpoint_caption(tree, floor)


def _stage_missing_msg(cells, floor: int, why: str) -> str:
    seen = "/".join(t for t, _, _ in cells) or "无"
    return (f"{why}仍未找到检查点 {floor}F（当前可见: {seen}）"
            f"——该层可能尚未解锁，或起始检查点填错了")


def _click_stage_cell(device, node, floor: int, log=print) -> bool:
    s = node["screen"]
    cx, cy = (s[0] + s[2]) // 2, (s[1] + s[3]) // 2
    try:
        hit = device.click_ui(cx, cy)
    except Exception as e:      # 无命中等：返回 False 让上层重试/继续下滑
        log(f"  [检查点] 点击 {floor}F ({cx},{cy}) 未命中: {e}")
        return False
    if "PullOut" in hit or "Retreat" in hit:
        raise RuntimeError(f"射线命中撤退按钮 {hit}——立即停止")
    log(f"  [检查点] 点击 {floor}F ({cx},{cy}) → {hit}")
    return "List_StageSelect" in hit


def _select_checkpoint(device, floor: int, log=print, wait_s: float = 12.0,
                       max_drags: int = 8, max_clicks: int = 3) -> None:
    """地点选择页选中 {floor}F 检查点（深层格子先下滑列表再点）。

    列表是 EnhancedScroller：只给视口内（+少量缓冲）的格子建节点，80F 打开页面时
    根本不在树里。这里「找格子 → 被裁/不存在就在视口里往上拖一屏 → 重读」，目标格
    中心进入视口后射线点击，并用卡片副标题核验确实选中（点歪/点到别的层能发现）。
    """
    if floor == 1:
        start = "/PartyNether/Box/Layout_Checkpoint/Start/Button"
        tree = _ready_tree(device, lambda t: _button(t, start), "旧版起点")
        if not _checkpoint_picked(tree, floor):
            device.click_by_path(_button(tree, start))
        _ready_tree(device, lambda t: _checkpoint_picked(t, floor), "旧版起点选中")
        log("  [旧版] 已选择起点")
        return
    kw = f"{floor}F"
    tree = device.ui_tree(max_nodes=30000)
    # 默认 10F 已在列表内高亮，再点同一格没有事件。需点外侧卡片使选中状态生效。
    card = _button(tree, "/PartyNether/Box/Layout_Checkpoint/CheckPoint/Button")
    if card and _checkpoint_caption(tree, floor) and not _checkpoint_picked(tree, floor):
        device.click_by_path(card)
        _ready_tree(device, lambda t: _checkpoint_picked(t, floor), "旧版检查点选中")
        log(f"  [旧版] 已选择检查点 {kw}")
        return
    deadline = time.time() + wait_s
    card_clicked = False
    while True:
        vp_node = _stage_scroller(tree)
        if vp_node is not None and _stage_cells(tree):
            break
        if time.time() >= deadline:
            raise RuntimeError("地点选择页检查点列表未挂出（页面/卡片未就绪）")
        if vp_node is not None and not card_clicked:
            # 检查点卡片未激活时列表不建节点：点一下卡片再等
            card = next((n for n, ok in _walk_active_tree(tree) if ok and
                         (n.get("button") or {}).get("path", "").endswith(
                             ("/Layout/CheckPoint/Button", "/Layout_Checkpoint/CheckPoint/Button"))), None)
            if card is not None:
                device.click_by_path(card["button"]["path"])
                card_clicked = True
                log("  [检查点] 点击检查点卡片展开列表")
        time.sleep(1.0)
        tree = device.ui_tree(max_nodes=30000)

    if _checkpoint_picked(tree, floor):
        log(f"  [检查点] {kw} 已是当前选择")
        return
    vp = vp_node["screen"]
    last_sig = None
    stuck = 0
    drags = clicks = 0
    while True:
        cells = _stage_cells(tree)
        matches = [(n, act) for t, n, act in cells if t == kw]
        target = next(((n, act) for n, act in matches
                       if _cell_center_hittable(n, act, vp)), None)
        if target is not None:
            if _click_stage_cell(device, target[0], floor, log=log):
                time.sleep(0.7)
                tree = device.ui_tree(max_nodes=30000)
                if _checkpoint_picked(tree, floor):
                    log(f"  [检查点] 已选中 {kw}")
                    return
            clicks += 1
            if clicks >= max_clicks:
                raise RuntimeError(f"检查点 {kw} 点击后未生效（卡片副标题没有变成 {kw}）")
            time.sleep(0.5)
            continue
        if drags >= max_drags:
            raise RuntimeError(_stage_missing_msg(cells, floor, f"滑动 {max_drags} 次"))
        # 拖拽方向：先看可见层号（目标比最小可见层还小 → 滑过头了，回滚），
        # 有目标格节点时再用它的位置精确判：中心在视口下方→下滑，上方→回滚
        visible_floors = [int(t[:-1]) for t, n, act in cells if act]
        down = floor > min(visible_floors) if visible_floors else True
        seen = next(((n, act) for n, act in matches if act), None)
        if seen is not None and seen[0].get("screen"):
            cy = (seen[0]["screen"][1] + seen[0]["screen"][3]) // 2
            down = cy > vp[3]
        # 只管可见格的位移：EnhancedScroller 的缓冲池节点位置是旧的，会干扰判停
        sig = tuple((t, n["screen"][1]) for t, n, act in cells if act)
        stuck = stuck + 1 if sig == last_sig else 0
        if stuck >= 2:      # 连拖两次纹丝不动才算到底（偶发一次手势被吃掉）
            raise RuntimeError(_stage_missing_msg(cells, floor, "列表已滑到底"))
        last_sig = sig
        _drag_stage_list(device, vp, log=log, down=down)
        drags += 1
        time.sleep(0.8)
        tree = device.ui_tree(max_nodes=30000)
        vp_node = _stage_scroller(tree) or vp_node
        vp = vp_node["screen"]


_START_SUFFIX = "/Button_GateStart/Button_Start"
_START = "/" + AbyssMode.REFRESH.top + _START_SUFFIX
_OTHER_SUFFIX = "/NetherMenu/Button_OtherNether"
_DIFFICULTY = "/PartyNether/Box/Frame/Button_Confirm"
_DEPLOY = "/PartyTop/ButtonR/ButtonSet2/Button_Confirm"
_SKIP = "/Popup_Confirm_NetherSkip(Clone)/Box/Contents/Popup_ButtonSet3/Button_Cancel"
_CONFIRM = "(Clone)/Box/Contents/Button_Group/Popup_ButtonSet2/Button_Confirm"
_USE = "/Popup_Confirm_NetherChallenge" + _CONFIRM
_PARTY = "/Popup_Confirm_NetherParty" + _CONFIRM


def _entry_click(device, suffix, label, log, check=None):
    tree = _ready_tree(device, lambda t: _button(t, suffix), label)
    if check:
        check(tree)
    log(f"[入场] {label}")
    device.click_by_path(_button(tree, suffix))
    time.sleep(PACING)


def _require_single(tree):
    values = _multipliers(tree)
    if not values or any(m != "1" for m in values):
        raise AbyssStop(f"无法确认 1 倍消耗（{values}），未使用入场券")


def _difficulty_card(tree, difficulty):
    """两张卡同时显示。按卡内标题定位，再核对同一按钮下的选中框和锁定层。"""
    if tree.get("scene") != "PartyNether" or loading(tree) or _overlay_popup_open(tree):
        return None
    matches = []
    selected = []
    for n, on in _walk_active_tree(tree):
        if not on:
            continue
        if n["name"].startswith("Popup_") and n["name"].endswith("(Clone)"):
            return None
        b = n.get("button")
        if not b or not re.search(r"/PartyNether/Box/Layout_Difficulty/Anim/"
                                  r"ChoiceBoxL_Difficulty(?: \(\d+\))?/Button$", b["path"]):
            continue
        visible = [c for c, active in _walk_active(n) if active]
        if any(c["name"] == "Selected" for c in visible):
            selected.append(b["path"])
        if not b.get("interactable") or any(c["name"] == "Inactive" for c in visible):
            continue
        titles = [(c.get("text") or "").strip() for c in visible if c["name"] == "TextTitle"]
        if any(re.fullmatch(rf"(?:難易度|难易度|难度)\s*[:：]\s*{difficulty}", t) for t in titles):
            matches.append(b["path"])
    if len(matches) == 1 and len(selected) <= 1:
        return matches[0], matches[0] in selected
    return None


def _select_difficulty(device, tree, difficulty, log):
    card = _difficulty_card(tree, difficulty)
    if not card:
        raise AbyssStop(f"无法确认难度 {difficulty} 已解锁且可选，未出击")
    path, chosen = card
    if not chosen:
        log(f"[入场] 切换到难度 {difficulty}")
        device.click_by_path(path)

    def ready(t):
        if _difficulty_card(t, difficulty) == (path, True):
            return _button(t, _DIFFICULTY)

    return _ready_tree(device, ready, f"选中难度 {difficulty}", timeout=6)


def _use_ticket(device, log):
    tree = _ready_tree(device, lambda t: _button(t, _SKIP) or _button(t, _USE),
                       "跳过或倍率确认")
    if _button(tree, _SKIP):
        device.click_by_path(_button(tree, _SKIP))
        log("  不跳过")
        time.sleep(PACING)
    _entry_click(device, _USE, "使用 1 倍入场券", log, _require_single)


def _entry_mode(tree):
    """入口按钮有相同的尾部路径，必须全段匹配当前激活的 Scene_NetherTop 或 Top2。"""
    if tree.get("scene") != "NetherTop" or _overlay_popup_open(tree):
        return None
    visible = [m for m in AbyssMode if _button(tree, "/" + m.top + _START_SUFFIX)]
    return visible[0] if len(visible) == 1 else None


def select_entry(device, mode: AbyssMode, log=print):
    """只切换两版入口，不点击「探索開始」。返回独立核验过的入口树。"""
    mode = AbyssMode(mode)
    tree = _ready_tree(device, _entry_mode, "深渊入口")
    current = _entry_mode(tree)
    if current is mode:
        return tree
    switch = _button(tree, "/" + current.top + _OTHER_SUFFIX)
    if not switch:
        raise AbyssStop(f"无法从{current.label}切换到{mode.label}，未入场")
    log(f"[切换] {current.label} → {mode.label}")
    device.click_by_path(switch)
    return _ready_tree(device, lambda t: _entry_mode(t) is mode, mode.label + "入口")


def _entry_equipment_notice(tree):
    """探索开始后游戏可能先展示自动分解结果。只允许关闭已经发奖的通知。"""
    popups = [n for n, on in _walk_active_tree(tree)
              if on and n["name"].startswith("Popup_") and n["name"].endswith("(Clone)")]
    if not popups:
        return None
    if any(on and _caption(n.get("text")) in ("分解する", "确认分解", "確定分解", "分解", "确认自动分解", "自动分解确认")
           for popup in popups for n, on in _walk_active(popup)):
        raise AbyssStop("装备分解需要确认，未点击分解，请在游戏内检查")
    if not any(n["name"] == "Popup_MileageResult(Clone)" for n in popups):
        return None
    text = " ".join(_caption(n.get("text")) for n, on in _walk_active(popups[-1]) if on and n.get("text"))
    count = (re.search(r"([\d,]+)個の装備を分解して", text)
             or re.search(r"分解了?([\d,]+)件装备", text))
    close = _button(tree, "/Popup_MileageResult(Clone)/Box/Popup_Close")
    if len(popups) == 1 and count and ("自動分解しました" in text or "已自动分解" in text) and close:
        return close, count[1]
    raise AbyssStop("装备分解结果页内容待核对，请先在游戏内查看")


def _wait_after_start(device, mode, log):
    def ready(t, *, closed=False):
        notice = _entry_equipment_notice(t)
        if notice:
            return None if closed else notice
        return _stage_scroller(t) is not None if mode is AbyssMode.CLASSIC else _button(t, _DIFFICULTY)

    label = "旧版地点选择" if mode is AbyssMode.CLASSIC else "难度选择"
    tree = _ready_tree(device, ready, label)
    notice = _entry_equipment_notice(tree)
    if notice:
        close, count = notice
        log(f"[入场] 游戏提示装备已满，已自动分解 {count} 件。关闭分解结果页")
        device.click_by_path(close)
        tree = _ready_tree(device, lambda t: ready(t, closed=True), label)
    return tree


def enter_run(device, start_floor: int = 1, log=print, *, mode=AbyssMode.REFRESH, difficulty=1) -> dict:
    """按指定版本进入，已在地图时只接手匹配的进度。入场前完成版本、起点和倍率检查。"""
    mode = AbyssMode(mode)
    if type(difficulty) is not int or difficulty not in (1, 2):
        raise AbyssStop("刷新版难度只能选择 1 或 2")
    if mode is AbyssMode.CLASSIC and difficulty != 1:
        raise AbyssStop("旧版不支持选择难度")
    scene = _scene(device)
    if scene == "Nether":
        tree = _ready_tree(device, lambda t: _map_mode(t) and _map_ready(t), "深渊地图版本")
        _check_map_mode(tree, mode, required=True)
        log(f"[入场] 已在{mode.label}地图，继续当前进度")
        if mode is AbyssMode.REFRESH:
            tree = _leave_inventory(device, tree)
        # 在续行已扣券、仍有安全箱的状态接手，须等寄送完成后再打开持码列表。
        if _button(tree, _SEND_BUTTONS + "Button_Cancel"):
            tree = _finish_continuation(device, mode, tree, log)
        return tree
    if scene == "PartyNether" and mode is AbyssMode.REFRESH:
        tree = _ready_tree(device, lambda t: _button(t, _DIFFICULTY), "刷新版难度选择", timeout=5)
    else:
        if scene != "NetherTop":
            raise AbyssStop(f"请先停在深渊入口或地图，当前场景 {scene}")
        if _settled_floor(device.ui_tree(max_nodes=30000)):
            raise AbyssStop("正在显示上局奖励，请先返回深渊入口")
        if mode is AbyssMode.CLASSIC and start_floor not in mode.planner.CHECKPOINTS:
            raise AbyssStop("旧版起点为 1，检查点为 10 到 100 的整十层")
        tree = select_entry(device, mode, log)
        log(f"[入场] {mode.label} 探索開始")
        device.click_by_path(_button(tree, "/" + mode.top + _START_SUFFIX))
        tree = _wait_after_start(device, mode, log)
    if mode is AbyssMode.CLASSIC:
        _select_checkpoint(device, start_floor, log)
        tree = _ready_tree(device, lambda t: _checkpoint_picked(t, start_floor) and _button(t, _DIFFICULTY),
                           "旧版地点确认")
        device.click_by_path(_button(tree, _DIFFICULTY))
    else:
        tree = _select_difficulty(device, tree, difficulty, log)
        log(f"[入场] 已核对难度 {difficulty} · 从第 1 层开始")
        device.click_by_path(_button(tree, _DIFFICULTY))
        time.sleep(PACING)

    # 旧版有时在出击前就先弹跳过确认，不能点穿到下层。
    tree = _ready_tree(device, lambda t: _button(t, _SKIP) or _button(t, _DEPLOY), "编队")
    if _button(tree, _SKIP):
        device.click_by_path(_button(tree, _SKIP))
        log("  不跳过")
        tree = _ready_tree(device, lambda t: not _overlay_popup_open(t) and _button(t, _DEPLOY),
                           "返回编队")
    log("[入场] 以当前编队出击")
    device.click_by_path(_button(tree, _DEPLOY))
    _use_ticket(device, log)
    tree = _ready_tree(device, lambda t: _button(t, _PARTY) or _map_ready(t, mode), "编队确认或地图")
    if _button(tree, _PARTY):
        _require_single(tree)
        log("[入场] 确认编队")
        device.click_by_path(_button(tree, _PARTY))
    tree = _ready_tree(device, lambda t: _map_ready(t, mode), "进入深渊地图", timeout=45)
    _check_map_mode(tree, mode)
    return tree


def prepare_run(device, mode: AbyssMode, start_floor, target, quota, carry_cap=None, log=print, *, difficulty=1):
    """GUI 与 CLI 共用。入场版本、账本和后续策略由同一个选择决定。"""
    mode = AbyssMode(mode)
    try:
        mode.validate(start_floor, target)
    except ValueError as exc:
        raise AbyssStop(str(exc)) from exc
    if mode is AbyssMode.CLASSIC and 1 < start_floor == target and _scene(device) == "NetherTop":
        raise AbyssStop(f"从 {start_floor} 层检查点开始将进入下一层，请提高目标或调低检查点")
    tree = enter_run(device, start_floor, log, mode=mode, difficulty=difficulty)
    hud = hud_from_tree(tree)
    log(f"[{mode.label}] HUD {hud}")
    led = mode.planner.AbyssLedger(**hud, quota=quota, target_floor=target)
    if carry_cap is not None:
        led.carry_cap = carry_cap
    # 从事件结果页接手时持码入口在弹窗下。先排空已知结果，再像普通地图一样读回持码。
    for _ in range(12):
        if not (_result_layer(_front_popups(tree)) or _replacement_layout(tree)):
            break
        _result_step(device, led, None, log=log, tree=tree)
        tree = _wait_map_stable(device, led=led, log=log)
        _check_map_mode(tree, mode)
    else:
        raise AbyssStop("接续时深渊结果仍未退场，停止点击")
    restore_held_codes(device, led, log=log)
    return led


def _llm_rescue(device, brain, situation: str, log=print, max_rounds: int = 4) -> bool:
    """房间处理失败时的 LLM 兜底：按钮表交模型拍板一个动作，执行并验证回到干净地图。

    多轮接力（2026-09-03 实战）：一步往往到不了地图——拿码获得弹窗
    Popup_FullScreen_AbyssCodeReceived 关掉后还停在探索報酬页，得再点 次へ 才回图。
    上轮执行后未回图但画面确有进展（场景/按钮表变了）→ 继续下一轮；画面纹丝不动
    =点不动，止损。单一动作版会在这里把「已关掉浮窗」的进展整轮白扔。

    「失败叫模型、成功沉淀」闭环：解法写入 .local/abyss_shims.json（覆盖层名→关闭
    按钮路径），下次 _close_overlay/_result_step 直接重放——自动修复以参数级沉淀
    实现，不自动改 .py 代码（不可审不可回滚）。brain=None 时跳过。"""
    if brain is None or not getattr(brain, "allow_rescue", False):
        return False
    popup_click = None        # 序列里第一个 Popup_ 关闭点击（成功后沉淀为 shim）
    prev_sig: tuple | None = None
    for round_no in range(1, max_rounds + 1):
        try:
            scene, rows, total = observe_buttons(device, max_rows=30)
        except Exception as e:
            log(f"  [兜底] 读按钮表失败: {e.__class__.__name__}")
            return False
        sig = (scene, tuple(rows))
        if sig == prev_sig:
            log(f"  [兜底] 第{round_no}轮画面与上轮相同（点不动）——止损")
            return False
        prev_sig = sig
        if total > len(rows):
            rows = rows + [f"(其余 {total - len(rows)} 条略，多为地图房间/道路)"]
        tail = f"（第{round_no}轮，上一步已执行但还没回图，继续朝目标推进）" if round_no > 1 else ""
        prompt = (
            f"深渊自动化在步骤「{situation}」后卡住，当前场景 {scene}{tail}。\n"
            "可点击按钮（✓可点/✗灰，格式 路径｜可见文本）：\n" + "\n".join(rows) +
            "\n目标：关掉当前覆盖层/界面，回到深渊地图。只输出 JSON："
            '{"analysis":"一句话判断","action":"click_path|corner","path":"要点的完整按钮路径,corner 时省略"}\n'
            "corner=点屏幕左上角跳过无按钮浮层。绝不选含 撤退/PullOut/Retreat/"
            "TutorialFocus/Mask/FrameButton 的按钮（遮罩类点了无效甚至跳去别的界面）。"
        )
        try:
            data = brain.ask_json("你是游戏自动化脚本的兜底决策器，只输出一个 JSON 对象。", prompt, scene="abyss_rescue")
        except Exception as e:
            log(f"  [兜底] 模型调用失败: {e.__class__.__name__}")
            return False
        action = str(data.get("action", ""))
        path = str(data.get("path", ""))
        log(f"  [兜底] 第{round_no}轮: {str(data.get('analysis', '?'))[:60]} → {action}")
        try:
            if action == "click_path":
                if not path or not any(row.startswith(f"✓ {path}｜") for row in rows):
                    raise RuntimeError("所选按钮未出现在可点击列表中")
                if any(k in path for k in ("PullOut", "Retreat", "TutorialFocus",
                                           "Mask", "FrameButton", "NetherShop", "NetherChallenge",
                                           "ExploreContinue", "NetherParty", "NetherSkip")):
                    raise RuntimeError(f"模型选了禁区按钮 {path}")
                device.click_by_path(path)
                if "Popup_" in path and popup_click is None:
                    popup_click = path
            elif action == "corner":
                if not _skip_overlay_by_corner(device, log=log):
                    return False
            else:
                return False
        except Exception as e:
            log(f"  [兜底] 执行失败: {e}")
            return False
        time.sleep(1.5)
        wait_transition_done(device)
        tree = device.ui_tree(max_nodes=30000)
        ok = (tree.get("scene") == "Nether" and not _overlay_popup_open(tree)
              and not _overlay_present(tree) and not _code_popup_present(tree))
        if ok:
            if popup_click:
                _save_shim(popup_click.split("/Popup_")[1].split("/")[0], popup_click)   # 沉淀解法供重放
            extra = "，解法已沉淀" if popup_click else ""
            log(f"  [兜底] 已回到干净地图（{round_no} 轮接力{extra}）")
            return True
        log(f"  [兜底] 第{round_no}轮执行后未回到干净地图")
    return False


def _choose_room(device, cands, led: Ledger, log=print) -> Candidate:
    """归位、横移后按新的坐标重算，避免最优路线在屏外时只剩眼前的精英可选。"""
    mode = AbyssMode.for_ledger(led)
    for attempt in range(3):
        if not cands:
            raise AbyssStop("移动镜头后未读到候选房间")
        if mode is AbyssMode.CLASSIC:
            # 旧版仍在归位后重选可见房。
            visible = [c for c in cands if c.visible] if attempt else []
            room = mode.planner.pick_room(visible or cands, led)
            if room.visible or attempt:
                publish("plan", id=room.node_id, route=(room.type,))
                return room
        else:
            ranked = mode.planner.ranked_routes(cands, led)
            _, room, route = ranked[0]
            if room.visible:
                decision = mode.planner.decisions(cands, led, ranked=ranked)
                publish("plan", id=room.node_id, route=route, decision=decision)
                log(f"  [选路] {decision['name']} · {decision['reason']}")
                if route[-1] == "boss":
                    shops = [f"{i}F" for i, kind in enumerate(route, led.floor + 1) if kind == "shop"]
                    log(f"  至 {led.floor + len(route)}F 预计普通战斗 {route.count('battle')}，"
                        f"事件 {route.count('event')}，精英 {route.count('elite')}，商店 {', '.join(shops) or '无'}")
                return room
        if attempt == 0:
            log(f"  最优 {room.type} 在屏外，归位后重新读图")
            _press_recenter(device, log=log)
        elif attempt == 1:
            # 同名房按钮路径可完全相同，横移到可见后再用射线点击。
            dx = 400 if room.x < VIEW_W // 2 else -400
            device.swipe(640, 380, 640 + dx, 380, duration_ms=400)
            _ready_tree(device, lambda t: _unlocked(t) and tuple(
                tuple(n.get("screen") or ()) for n, on in _walk_active_tree(t)
                if on and n["name"].startswith("MapFloor_")), "地图横移")
        else:
            raise AbyssStop("最优路线仍在屏外，请移动地图后继续")
        cands = read_candidates(device, current_floor=led.floor, log=log)


def _leave_inventory(device, tree):
    """接手时若清单已打开，只关闭已知页面，助手不主动打开清单。"""
    names = [n["name"] for n in _front_popups(tree)]
    if names not in ([harvest.LIST], [harvest.LIST, harvest.DETAIL],
                     [harvest.LIST, "Popup_ItemDetail(Clone)"]):
        return tree
    while names:
        path = _button(tree, "/" + names.pop() + "/Box/Popup_Close")
        if not path:
            raise AbyssStop("道具页关闭键不可用，请先回到地图")
        device.click_by_path(path)
        tree = _ready_tree(device, lambda t: [n["name"] for n in _front_popups(t)] == names,
                           "关闭道具页", timeout=6)
    return tree


def run_to_floor(device, led: Ledger, brain=None, log=print,
                 max_rooms: int = FINAL_FLOOR, settle_mode: str = "settle", *,
                 battle_strategy: StrategySource = BattleStrategy.AUTO, route_for=None) -> dict:
    """监督式主循环：推进房间直到 max_rooms 或到达 target_floor 的续行点结算。
    settle_mode="takeover" 时到层不帰還，停在续行界面等人工接管（status=takeover）。"""
    mode = AbyssMode.for_ledger(led)
    rules = mode.planner
    rooms = pending = 0
    while True:
        tree = _wait_map_stable(device, led=led, brain=brain, log=log)
        _check_map_mode(tree, mode)
        settled = _settled_floor(tree)
        if settled:
            if settled > mode.max_floor:
                raise AbyssStop("结算层数与所选版本不符")
            led.floor = settled
            publish("grid", tree=tree, source="returned", floor=settled)
            _reconcile_classic_counts(tree, led, log)
            status = "settled" if rules.ticket_decision(led) == "settle" else "ended_early"
            return {"status": status, "floor": led.floor, "rooms": rooms}
        loss = _loss_prompt(tree)
        if loss:
            reconcile(device, led, log=log, tree=tree)
            message = ("请在游戏内决定是否使用「ロストシグナル」保住物品" if loss == "insurance"
                       else "已停在战败提示，请在游戏内查看结算")
            log(f"  {led.floor}F 战败，{message}")
            return {"status": loss, "floor": led.floor, "rooms": rooms}
        pending += 1
        if pending > 16:
            raise AbyssStop("连续处理弹窗仍未解锁地图")
        if _overlay_present(tree) or _code_popup_present(tree):
            _result_step(device, led, brain, log=log, tree=tree)
            time.sleep(PACING)
            continue
        if _gate_present(tree):
            reconcile(device, led, log=log, tree=tree)
            led.floor = _gate_floor(tree, mode)
            settle = rules.ticket_decision(led) == "settle"
            if not settle and rooms >= max_rooms:
                return {"status": "rooms_exhausted", "floor": led.floor, "rooms": rooms}
            if settle and settle_mode == "takeover":
                log(f"  续行界面：已到目标层 {led.floor}F——按设定停在续行界面，等人工接管")
                return {"status": "takeover", "floor": led.floor, "rooms": rooms}
            log(f"  续行界面：{'帰還结算' if settle else '买票续行'}")
            boss_floor_continue(device, led, settle=settle, log=log)
            if settle:
                return {"status": "settled", "floor": led.floor, "rooms": rooms}
            continue
        reconcile(device, led, log=log, tree=tree)
        if route_for and mode is AbyssMode.REFRESH:
            led.route_plan = route_for(max(0, led.floor - 1))
        # 从暂停中的房间恢复时只处理该房弹窗，绝不点穿未知覆盖层。
        if _event_overlay_present(tree):
            _resolve_event(device, led, brain, log=log, battle_strategy=battle_strategy)
            continue
        if _overlay_popup_open(tree):
            if _button(tree, _SEND_BUTTONS + "Button_Cancel"):
                _finish_continuation(device, mode, tree, log)
                continue
            if _shop_confirm_btn(tree):
                raise AbyssStop("已有购买确认弹窗，请先人工处理")
            if _collect_treasure_options(tree)[0]:
                _open_treasure(device, led, brain, log=log)
                continue
            if _collect_shop_offers(tree)[0]:
                _resolve_shop(device, led, brain, log=log)
                continue
            raise AbyssStop("地图存在未识别的弹窗，请人工检查")
        if mode is AbyssMode.CLASSIC and not _unlocked(tree):
            path = _locked_treasure(tree)
            if path:
                log("  [旧版] 宝箱尚未开启，重新打开当前房")
                device.click_by_path(path)
                _ready_tree(device, lambda t: _collect_treasure_options(t)[0] or _unlocked(t),
                            "宝箱重新打开")
                continue
        if led.floor >= mode.return_floor(led.target_floor):
            # 即使续行弹窗延迟出现、被手动关闭或从过层地图恢复，也不能再走下一层。
            log(f"  已达到目标层 {led.floor}F，当前无续行页，停止进房")
            return {"status": "target_reached", "floor": led.floor, "rooms": rooms}
        if rooms >= max_rooms:
            return {"status": "rooms_exhausted", "floor": led.floor, "rooms": rooms}
        cands = read_candidates(device, current_floor=led.floor, log=log)
        if not cands:
            continue  # 回到统一加载判断，重读延迟挂出的弹窗和地图
        pending = 0
        if route_for and mode is AbyssMode.REFRESH:
            led.route_plan = route_for(led.floor)
        room = _choose_room(device, cands, led, log)
        if room.type == "unknown":
            raise AbyssStop("无法识别候选房型，未进房")
        log(f"[{rooms + 1}] 进入 {led.floor + 1}F 侵蚀{led.erosion} 币{led.coins} 钥匙{led.keys} → {room.type} @ ({room.x},{room.y})")
        try:
            enter_room(device, room, log=log)
            if mode is AbyssMode.REFRESH and room.type == "elite":
                led.elite_floors.add(led.floor + 1)
            publish("entered", id=room.node_id, floor=led.floor + 1, kind=room.type,
                    coins=led.coins, keys=led.keys)
            resolve_room(device, room, led, brain, log=log, battle_strategy=battle_strategy)
        except Exception as e:
            if isinstance(e, AbyssStop) or ZOMBIE_POPUP_MSG in str(e):
                raise   # 输入已被僵尸弹窗锁死，自救点击全无效，直接停等人工
            try:
                tree = device.ui_tree(max_nodes=30000)
                map_clean = (tree.get("scene") == "Nether"
                             and not _overlay_popup_open(tree)
                             and not _overlay_present(tree)
                             and not _code_popup_present(tree)
                             and not _event_overlay_present(tree))
            except Exception:
                map_clean = False   # 树读不到按不干净处理，交原自救流程止损
            if map_clean:
                # 地图本来就干净：进房失败不是「有浮层挡路」，自救的目标（关浮层回图）
                # 不成立，放它出去只会在按钮表里乱点（52F 实战：见 TutorialFocus 遮罩
                # 就 Invoke，把界面点回 NetherTop 主页）——直接上报等重试。
                log(f"  [异常] {e}——地图干净无浮层可关，自救无对象")
                raise
            if not getattr(brain, "allow_rescue", False):
                raise
            log(f"  [异常] {e}，尝试关闭当前浮层")
            if not _llm_rescue(device, brain, f"进入/解决 {room.type} 房间", log=log):
                raise
        rooms += 1

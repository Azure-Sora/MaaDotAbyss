"""每日流程共同的 UI 读取、等待和操作。所有操作都由当前帧的可交互按钮授权。"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Callable

from ..battle_plans import BattleStrategy, Strategy
from ..device_bridge import BridgeError
from ..ui_tree import loading

RECOMMEND = "Popup_Recommend"
RECOMMEND_CLOSE = "Anim/ButtonSet/Button_Close"


class DailyError(RuntimeError):
    """界面不符合预期，保留现场。"""


class Stopped(DailyError):
    pass


def children(node):
    return [n for n in node.get("children", ()) if n.get("active", True)]


def walk(node):
    if node and node.get("active", True):
        yield node
        for n in children(node):
            yield from walk(n)


def find(node, path):
    """按直接子节点走相对路径，避免不同面板里同名的 Value、Button。"""
    for part in path.split("/"):
        node = next((n for n in children(node) if n["name"] == part), {})
    return node


def named(node, name):
    return [n for n in walk(node) if n["name"] == name]


def text(node):
    return re.sub(r"<[^>]*>", "", str(node.get("text") or "")).strip()


def texts(node):
    return [text(n) for n in walk(node) if n.get("text")]


def enabled(n):
    return bool(n.get("active", True) and n.get("button", {}).get("interactable"))


def path(n):
    return n.get("button", {}).get("path", "")


def button(root, suffix, *, include_disabled=False):
    matches = [n for n in walk(root) if path(n).endswith("/" + suffix.lstrip("/"))
               and (include_disabled or enabled(n))]
    return matches[0] if len(matches) == 1 else {}


def center(n):
    x, y, right, bottom = n["screen"]
    return (x + right) // 2, (y + bottom) // 2


def count(value):
    """识别次数及其上限。无法确认次数时不允许以正数替代。"""
    m = re.search(r"(\d+)\s*/\s*(\d+)", value)
    if m and 0 <= int(m[1]) <= int(m[2]) and int(m[2]) > 0:
        return int(m[1])
    return None


def reward_ready(s, modal, target):
    """只认顶层纯奖励页的翻页提示。掉落格和数值会随动画变化。"""
    return bool(s.modal == modal and find(s.popup, "Box/Parent/Frame/Back/Next")
                and s.btn(target))


class Screen:
    def __init__(self, tree):
        self.tree = tree
        self.scene = tree.get("scene", "")
        self.canvases = {n["name"]: n for n in tree.get("canvases", ()) if n.get("active", True)}
        self.ui = self.canvases.get("UICanvas", {})
        self.front = self.canvases.get("Front", {})
        self.busy = loading(tree)
        # 扫荡结算时详情、确认、奖励三层可能同时存在，永远只允许点最上面一层。
        self.popups = [n for root in children(find(self.front, "PopupService"))
                       for n in children(root) if n["name"].endswith("(Clone)")]
        self.popup = self.popups[-1] if self.popups else {}
        self.modal = self.popup.get("name", "").removesuffix("(Clone)")

    def btn(self, suffix):
        if self.popup:
            return button(self.popup, suffix)
        return button(self.ui, suffix) or button(self.front, suffix)

    @property
    def home(self):
        return self.scene == "Home" and not self.popup and bool(find(self.ui, "RootUI/Home"))

    def describe(self):
        if self.popup:
            return f"{self.scene} / {self.modal} {' '.join(texts(self.popup)[:3])[:80]}"
        return self.scene + ("（加载中）" if self.busy else "")


def equipment_notice(s):
    """只处理游戏按现有自动分解设置发出的提示，不选择装备，不执行普通分解。"""
    if not s.popup:
        return None
    labels = texts(s.popup)
    if s.modal == "Popup_MileageResult" and any(
            marker in line for line in labels for marker in ("自動分解しました", "已自动分解")):
        if s.btn("Box/Popup_Close"):
            return "Box/Popup_Close", "关闭装备自动分解结果"
    if (text(find(s.popup, "Box/TextTitle")) in ("自動分解確認", "自动分解确认", "确认自动分解")
            and not any(re.search(r"DMM|購入|消費|购买|消耗|宝石|魔晶石|ジェム", t) for t in labels)):
        b = s.btn("Button_Confirm")
        if texts(b) in (["分解する"], ["确认分解"], ["自动分解"], ["分解"]):
            return b, "按游戏内已启用的自动分解设置处理满仓"
    return None


@dataclass
class Session:
    device: object
    log: Callable = print
    stop_event: object = None
    strategy: Strategy = BattleStrategy.COLLAPSE
    steps: int = 0
    offers_closed: int = 0

    @property
    def task_started(self):
        # 仅关闭首页广告不能授权处理已有的装备分解提示。
        return self.steps > self.offers_closed

    def check(self):
        if self.stop_event is not None and self.stop_event.is_set():
            raise Stopped("已停止")

    def pause(self, seconds):
        if self.stop_event is None:
            time.sleep(seconds)
        elif self.stop_event.wait(seconds):
            raise Stopped("已停止")

    def read(self):
        self.check()
        s = Screen(self.device.ui_tree(max_nodes=36000))
        self.check()
        notice = texts(s.popup) + texts(s.canvases.get("System UI", {}))
        if any(re.search(r"通信エラー|ネットワークエラー|网络错误|通信错误|\b403\b", t)
               for t in notice if t != "403" or "Error" in s.modal):
            raise DailyError(f"网络异常，请检查游戏连接 {s.describe()}")
        return s

    def task_screen(self):
        """等到任务界面可读，清除限时礼包，保留其他弹窗供任务核对。"""
        return self.wait(lambda v: v.modal != RECOMMEND, "任务界面", handle_equipment=False)

    def wait(self, test, label, timeout=22, *, stable=0, handle_equipment=True):
        """等待期望的下一状态，网络慢只延长本次等待，绝不重发一次性操作。"""
        deadline = time.monotonic() + timeout
        since = None
        settled_view = None
        handled = None
        closing_offer = False
        while True:
            s = self.read()
            now = time.monotonic()
            prompt = equipment_notice(s) if handle_equipment and self.task_started and not s.busy else None
            if s.modal == RECOMMEND:
                # 通关领奖后也会弹出。关闭动画期间不连点，不让下层页面通过判定。
                if not closing_offer and not s.busy and s.btn(RECOMMEND_CLOSE):
                    self.click(s, RECOMMEND_CLOSE, "关闭限时礼包")
                    self.offers_closed += 1
                    closing_offer = True
                since = None
            elif prompt:
                if s.modal != handled:
                    self.click(s, *prompt)
                    handled = s.modal
                since = None
            elif not s.busy and test(s):
                # 同一等待可接受多个结果，奖励页和返回列表的稳定时间不能累加。
                view = s.scene, s.modal
                if since is None or settled_view != view:
                    since, settled_view = now, view
                if now - since >= stable:
                    return s
            else:
                since = None
            if not s.busy and s.modal != RECOMMEND:
                closing_offer = False
            if now >= deadline:
                raise DailyError(f"等待{label}超时，当前 {s.describe()}")
            self.pause(.14)

    def click(self, s: Screen, target, label: str, *, ray=False):
        n = s.btn(target) if isinstance(target, str) else target
        if s.busy or not enabled(n) or not path(n):
            raise DailyError(f"无法确认「{label}」可点击，当前 {s.describe()}")
        roots = (s.popup,) if s.popup else (s.front, s.ui)
        matches = [item for root in roots for item in walk(root) if path(item) == path(n)]
        if not any(item is n for item in matches) or (not ray and len(matches) != 1):
            raise DailyError(f"「{label}」被覆盖或存在同名按钮")
        if any(p in path(n) for p in ("Retreat", "PullOut", "Gacha", "AddPurchasePoint")):
            raise DailyError(f"拒绝点击 {path(n)}")
        self.log(label)
        self.check()
        if ray:
            x, y = center(n)
            if not (0 <= x < 1280 and 0 <= y < 720):
                raise DailyError(f"「{label}」不在屏幕内")
            for attempt in range(6):
                try:
                    hit = self.device.click_ui(x, y)
                    break
                except BridgeError as exc:
                    # 桥明确报告动画遮罩未派发点击，才能重试。超时、已派发或出现
                    # 新弹窗都不重试，避免虚拟列表复用同一位置的另一件商品。
                    if ("RaycastMask" not in str(exc) or "无 PointerClick 处理器" not in str(exc)
                            or attempt == 5):
                        raise
                    self.pause(.25)
                    fresh = self.read()
                    if (fresh.busy or fresh.scene != s.scene or fresh.modal != s.modal
                            or texts(fresh.ui) != texts(s.ui)):
                        raise DailyError(f"{label}期间界面已变化，已停止")
                    roots = (fresh.popup,) if fresh.popup else (fresh.front, fresh.ui)
                    same = [m for r in roots for m in walk(r) if path(m) == path(n) and
                            enabled(m) and center(m) == (x, y) and texts(m) == texts(n)]
                    if len(same) != 1:
                        raise DailyError(f"{label}位置或内容已变化，已停止")
                    self.log(f"{label}仍有动画遮挡，等待解除")
        else:
            hit = self.device.click_by_path(path(n))
        self.steps += 1
        if hit != path(n) and not (hit or "").startswith(path(n) + "/"):
            raise DailyError(f"「{label}」命中异常，已停下，实际 {hit}")
        self.check()

    def drag(self, start, end, label):
        self.check()
        self.log(label)
        self.device.swipe(*start, *end, duration_ms=480)
        self.steps += 1
        self.check()

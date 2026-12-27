"""通过 BepInEx 桥读取渲染画面和 UI 树并执行后台输入。"""
import json
import re
import time
import urllib.error
import urllib.request

import cv2
import numpy as np

from .config import GAME_DIR

BRIDGE_JSON = GAME_DIR / "BepInEx" / "bridge.json" if GAME_DIR else None
DEFAULT_PORT = 27124


class BridgeError(RuntimeError):
    pass


def bridge_info(timeout: float = 1.5) -> dict | None:
    """发现桥：优先 bridge.json 记录的端口，回退默认端口。在线返回 info（含 port）。"""
    ports = []
    try:
        ports.append(int(json.loads(BRIDGE_JSON.read_text(encoding="utf-8"))["port"]))
    except Exception:
        pass
    if DEFAULT_PORT not in ports:
        ports.append(DEFAULT_PORT)
    for port in ports:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/ping", timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
            if data.get("pong"):
                return {"port": port, **data}
        except Exception:
            continue
    return None


def bridge_post(path: str, params: dict | None = None, port: int = DEFAULT_PORT,
                timeout: float = 20.0) -> dict:
    """POST /命令 + JSON → JSON。桥侧业务错误（HTTPError 带 error 体）转 BridgeError。"""
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/{path}",
        data=json.dumps(params or {}).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            data = json.loads(e.read().decode("utf-8"))
        except Exception:
            data = {}
        raise BridgeError(data.get("error", f"HTTP {e.code}")) from None
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise BridgeError(f"桥连接失败: {e.__class__.__name__}") from None


def bridge_post_bytes(path: str, params: dict | None = None, port: int = DEFAULT_PORT,
                      timeout: float = 30.0) -> bytes:
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/{path}",
        data=json.dumps(params or {}).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        try:
            data = json.loads(e.read().decode("utf-8"))
        except Exception:
            data = {}
        raise BridgeError(data.get("error", f"HTTP {e.code}")) from None
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise BridgeError(f"桥连接失败: {e.__class__.__name__}") from None


def read_overview(info: dict) -> dict:
    """0.4+ 的可见 HUD 摘要。旧版桥仍可执行任务，空闲不轮询整棵 UI 树。"""
    version = re.match(r"(\d+)\.(\d+)", str(info.get("plugin", "")))
    if not version or tuple(map(int, version.groups())) < (0, 4):
        return {}
    raw = bridge_post("overview", port=int(info["port"]), timeout=1.5)
    scene = raw.get("scene", "")
    out = {"scene": scene}
    if scene in ("Nether", "NetherTop"):
        title = raw.get("title", "").strip()
        if "禁踏" in title:
            out["version"] = "refresh"
        elif title in ("深渊", "深淵"):
            out["version"] = "classic"
    for key in ("level", "stamina", "gems", "gold", "tickets", "power", "coins",
                "keys", "erosion", "floor"):
        value = re.sub(r"<[^>]*>|[,\s]", "", str(raw.get(key, "")))
        if key == "stamina":
            pair = re.fullmatch(r"(\d{1,7})/(\d{1,7})", value)
            if pair:
                out["stamina"], out["maxStamina"] = map(int, pair.groups())
            continue
        if key == "floor":
            value = re.sub(r"(フロア目|层|層|F)$", "", value)
        if key == "tickets":
            value = value.removeprefix("×")
        if re.fullmatch(r"[0-9]{1,12}", value):
            out[key] = int(value)
    return out


class BridgeDevice:
    """固定到启动本轮时发现的桥实例，不把中途的操作发给新进程。"""

    def __init__(self, info: dict | None = None, *, check_stop=None):
        self._check_stop = check_stop
        self._last_frame = None
        self.info = info or bridge_info()
        if self.info is None:
            raise BridgeError("BepInEx 桥未在线（游戏未启动或插件未装载）")
        self.port = int(self.info["port"])
        self.pid = self.info.get("pid")

    def __repr__(self):
        return f"<BridgeDevice port={self.port} pid={self.pid}>"

    def _post(self, action: str, data: dict) -> dict:
        if self._check_stop is not None:
            self._check_stop()
        return bridge_post(action, data, port=self.port)

    # ---- 感知 ---------------------------------------------------------

    def screenshot(self, *, preview=False) -> np.ndarray:
        """识别总取新画面。界面预览则复用近期识别帧，遇到转场或其他截图忙时跳过。"""
        cached = self._last_frame
        if preview and cached and time.monotonic() - cached[0] < 2.5:
            return cached[1]
        last: Exception | None = None
        for _ in range(1 if preview else 4):
            if self._check_stop is not None:
                self._check_stop()
            try:
                png = bridge_post_bytes("screenshot", port=self.port, timeout=2.5 if preview else 30.0)
                img = cv2.imdecode(np.frombuffer(png, dtype=np.uint8), cv2.IMREAD_COLOR)
                if img is None:
                    raise BridgeError("截图 PNG 解码失败")
                self._last_frame = time.monotonic(), img
                return img
            except BridgeError as e:
                if preview:
                    raise
                if "纹理为空" not in str(e) and "截图进行中" not in str(e):
                    raise
                last = e
                time.sleep(0.25 if "截图进行中" in str(e) else 1.0)
        raise last or BridgeError("截图失败")

    def ui_tree(self, canvas: str | None = None, max_nodes: int = 4000) -> dict:
        """当前场景 Canvas 层级 JSON（节点名/坐标/尺寸/TMP文本/Button 路径）。

        canvas: 只导出同名 Canvas（如 "MapCanvas"——深渊地图画布节点上万，
        全量导出会撞默认 4000 上限）；max_nodes: 节点上限（v0.2.0+ 支持）。
        旧插件忽略参数，行为等同全量 4000。
        """
        params = {}
        if canvas:
            params["canvas"] = canvas
        if max_nodes != 4000:
            params["max_nodes"] = max_nodes
        return self._post("ui", params)

    def click_ui(self, x: int, y: int) -> str:
        """射线式真实点击（v0.2.0+）：RaycastAll 最上层对象 → IPointerClickHandler。

        弹窗按钮普遍不是 Button 组件（ゲットキー消費实测），click_at 只认 Button
        会穿透弹窗点到下层，弹窗一律用本方法。
        """
        r = self._post("click_ui", {"x": int(x), "y": int(y)})
        if not r.get("clicked"):
            raise BridgeError(r.get("error", "点击失败"))
        return r.get("path", "")

    # ---- 动作（零焦点） -------------------------------------------------

    def click(self, x: int, y: int) -> str:
        """点 (x,y) 下面积最小的可交互按钮（onClick.Invoke），返回命中路径。"""
        r = self._post("click_at", {"x": int(x), "y": int(y)})
        if not r.get("clicked"):
            raise BridgeError(r.get("error", "点击失败"))
        return r.get("path", "")

    def click_by_path(self, path: str) -> str:
        """按 UI 路径（或按钮名包含匹配）触发 onClick，返回实际路径。"""
        r = self._post("click", {"path": path})
        return r.get("path", "")

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 400) -> None:
        """拖拽（截图坐标系 1280×720）。

        uGUI 的 ScrollRect/EnhancedScroller 手势没有按钮可点，桥侧 /drag 射线找
        起点下最上层的拖拽处理器，逐帧推进 ExecuteEvents 的 beginDrag/drag/endDrag
        ——与真人拖动同一条事件链，全程进程内注入，零焦点（游戏可留在后台）。
        深渊地点选择页的检查点列表就靠它下滑（深层格子 EnhancedScroller 不建节点）。
        """
        steps = max(4, min(40, round(duration_ms / 16)))
        try:
            r = self._post("drag", {"x1": int(x1), "y1": int(y1),
                                    "x2": int(x2), "y2": int(y2), "steps": steps})
        except BridgeError as e:
            if "未知命令" in str(e):     # 旧插件（<0.3.0）没有 /drag：给可执行的提示
                raise BridgeError(
                    f"桥插件 {self.info.get('plugin') or '?'} 不支持拖拽（/drag 需 0.3.0+）"
                    f"——重启游戏即可加载新插件") from None
            raise
        if not r.get("dragged"):
            raise BridgeError(r.get("error", "拖拽失败"))

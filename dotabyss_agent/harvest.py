"""已确认的深渊收获。格子由 UI 树定位，截图只负责补充品质与武器图标。"""
from __future__ import annotations

import logging
import re
from collections import Counter

import numpy as np

from .abyss_ui import VIEW_H, VIEW_W
from .telemetry import _active_paths
from .ui_tree import walk

LIST = "Popup_ItemList_Nether(Clone)"
DETAIL = "Popup_ItemDetail_Simple(Clone)"
GRIDS = {"battle": "/RightContents/Scroll/Item/", "reward": "/Popup_NetherRewards(Clone)/",
         "send": "/Popup_SelectItemSendBase(Clone)/Anim/Contnet/ItemList/List/ScrollerV/Container/"}
PRICES = {30: "普通", 100: "紫", 300: "金"}


def _tile(frame, rect):
    if frame is None or not rect:
        return None
    x, y, r, b = rect
    if x < 0 or y < 0 or r > frame.shape[1] or b > frame.shape[0] or min(r-x, b-y) < 12:
        return None
    return frame[y:b, x:r, :3]


def quality(tile):
    if tile is None:
        return "未知"
    h, w = tile.shape[:2]
    b, g, r = np.moveaxis(tile[h//5:4*h//5, w//5:4*w//5].astype(int), 2, 0)
    # 红袋的问号也偏蓝白。看下半部的玫红袋身，避免把金袋的橙色高光或紫色袋身算进去。
    rose = (r > 75) & (r > g+38) & (r > b+14) & (b >= g-7)
    if rose[len(r)//2:].mean() >= .10 and rose.mean() >= .05:
        return "红"
    votes = {"金": ((r > 120) & (r > b+55) & (g > b+18)).mean(),
             "紫": ((r > 85) & (b > 105) & (b > g+50) & (r > g+35)).mean(),
             "普通": ((b > 90) & (b > r+24) & (g > r+8)).mean()}
    key = max(votes, key=votes.get)
    return key if votes[key] > (0.05 if key == "普通" else 0.16) else "未知"


def signature(tile):
    if tile is None:
        return ""
    # 左下角标记中心，忽略装饰边框和背景色。
    rows, cols = tile.shape[:2]
    grid = np.linspace(.22, .78, 12)
    gray = tile[(grid*rows).astype(int)[:, None], (grid*cols).astype(int)].mean(axis=2)
    if gray.std() < 23:
        return ""
    return np.packbits(gray > 155).tobytes().hex()


def distance(a, b):
    return (int(a, 16) ^ int(b, 16)).bit_count() if a and b else 144


def slots(tree, source):
    canvas = "UICanvas" if source == "battle" else "Front"
    root = next((c for c in tree.get("canvases", ()) if c["name"] == canvas), None)
    if not root:
        return
    scroll = None
    for n, path in _active_paths(root):
        if GRIDS[source] not in path or "/Recycled Cells/" in path:
            continue
        if n["name"] in ("List", "ScrollerV"):
            scroll = n.get("screen")
        if not re.search(r"/Thumbnail_ContentAll[^/]*/RootUI/Fade/(EquipmentNether|Item)$", path):
            continue
        box = n.get("screen")
        if not box or min(box[2]-box[0], box[3]-box[1]) < 20:
            continue
        if box[0] < 0 or box[1] < 0 or box[2] > VIEW_W or box[3] > VIEW_H:
            continue
        if scroll and (box[0] < scroll[0]-2 or box[1] < scroll[1]-2
                       or box[2] > scroll[2]+2 or box[3] > scroll[3]+2):
            continue
        # 同一个掉落格里可能同时挂有 Item 和空的 EquipmentNether 外壳。
        if not any(on and x["name"] == "Button" for x, on in walk(n)):
            continue
        yield n, path, scroll


def recognize(mark, known, threshold=30):
    """角标在结算页、发奖浮层和安全箱的像素尺寸不同。距离接近的候选不猜。"""
    scores = {}
    for sample, name in known.items():
        scores[name] = min(scores.get(name, 144), distance(mark, sample))
    ranked = sorted((d, name) for name, d in scores.items())
    if ranked and ranked[0][0] <= threshold and (len(ranked) == 1 or ranked[1][0]-ranked[0][0] >= 8):
        return ranked[0][1]
    return ""


def name_bags(entries, known):
    """只用已核对过的武器角标补名字。图标尺寸不同，允许少量偏差，不把推断当新样本。"""
    for entry in entries:
        if entry["bag"] and entry["name"] == "谜之袋" and entry["mark"]:
            entry["name"] = recognize(entry["mark"], known, threshold=24) or entry["name"]


def resume_names(previous, data):
    """接手上次中断的发奖页时，仅借用同层前一段已确认的战斗掉落名称。"""
    if previous.get("owner") != "refresh" or previous.get("status") not in ("failed", "stopped"):
        return
    view = previous.get("view")
    if not isinstance(view, dict) or not isinstance(view.get("items"), list):
        return
    room = view.get("room")
    if (not isinstance(room, dict) or room.get("floor") != data["floor"]
            or room.get("kind") != data.get("origin") or data.get("origin") not in ("event", "treasure")):
        return
    known = {}
    for row in view["items"]:
        if not isinstance(row, dict) or row.get("source") not in ("battle", "boss", "elite"):
            continue
        name, mark = row.get("name"), row.get("mark")
        if (row.get("bag") and isinstance(name, str) and name != "谜之袋" and "袋" in name
                and isinstance(mark, str) and re.fullmatch("[0-9a-f]{36}", mark)):
            known[mark] = name
    name_bags(data["entries"], known)


def item(node, frame):
    active = [n for n, on in walk(node) if on]
    bag = node["name"] == "EquipmentNether"
    job = next((n.get("screen") for n in active if n["name"] == "SpriteJob"), None)
    qty = next((int(m[1]) for n in active if n["name"] == "Value"
                and (m := re.fullmatch(r"[×xX]?\s*(\d+)", n.get("text", "")))), 1)
    return dict(name="谜之袋" if bag else "道具", count=max(1, qty), bag=bag,
                tier=quality(_tile(frame, node["screen"])) if bag else "",
                mark=signature(_tile(frame, job)), sent=False)


def target(node, path):
    # 多个格子的路径可能完全相同，射线命中后还要核对按钮路径。
    for n, on in walk(node):
        button = n.get("button", {})
        key = button.get("path", "")
        box = n.get("screen")
        if not (on and button.get("interactable") and path + "/" in key
                and key.endswith("/Waiting/Button") and box):
            continue
        x, y, r, b = box
        if min(r-x, b-y) >= 20 and all(abs(a-b) <= 2 for a, b in zip(box, node["screen"])):
            return (y+b)//2, (x+r)//2, key


def screenshot(device):
    try:
        return device.screenshot()
    except Exception:
        return None


def read_cells(device, tree, source):
    """从一张未遮挡的奖励页或安全箱截图读品质、角标。缺图仍能通过 UI 树读数量。"""
    from .telemetry import observing
    if not observing():
        return []
    try:
        cells = list(slots(tree, source))
        if not cells:
            return []
        frame = screenshot(device)
        return [(target(n, path), item(n, frame)) for n, path, _ in cells]
    except Exception:
        logging.getLogger(__name__).exception("采集奖励失败")
        return []


def detail_name(popup):
    for n, path in _active_paths(popup):
        if path.endswith(("/ItemDetailInfo/Name/Text", "/Info/Name/Text")) and n.get("text"):
            return n["text"].strip()
    return ""


def detail_tier(device, popup):
    for n, path in _active_paths(popup):
        if path.endswith("/ItemDetailInfo/Thumbnail_Item/Waiting/Button"):
            return quality(_tile(screenshot(device), n.get("screen")))
    return "未知"


def purchase(data):
    if data.get("code") or data["name"].endswith(("鍵", "钥匙", "鑰匙")):
        return None
    bag = data.get("bag", "袋" in data["name"])
    tier = data.get("tier", "未知")
    if tier == "未知":
        tier = PRICES.get(data["price"], "未知")
    return dict(source="shop", name=data["name"], floor=data["floor"], count=1, bag=bag,
                tier=tier if bag else "", mark=data.get("mark", ""), sent=False)


def mark_sent(view, entries):
    """安全箱按格选取，同品质、同武器的一叠可来自多层。无法唯一匹配时只记录格数。"""
    matched = 0
    for entry in entries:
        tier = entry["tier"]
        if not entry["bag"] or not entry["mark"] or tier == "未知":
            continue
        rows = [r for r in view.get("items", []) if not r["sent"] and r["bag"] and r["tier"] == tier]
        names = {r["mark"]: r["name"] for r in rows if r["mark"] and r["name"] != "谜之袋"}
        name = recognize(entry["mark"], names)
        if name:
            for row in rows:
                if row["name"] == name:
                    row["sent"] = True
            matched += 1
    return matched


def totals(rows):
    counts = Counter()
    for x in rows:
        counts[x["tier"] if x["bag"] else "道具"] += x["count"]
    return dict(counts)

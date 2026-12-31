"""任务线程的只读观测点。只消费执行器已有的读数，不发送游戏指令。"""
from __future__ import annotations

import logging
import re
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache

from .ui_tree import walk

_sink = ContextVar("run_observer", default=None)


@contextmanager
def observe(callback):
    token = _sink.set(callback)
    try:
        yield
    finally:
        _sink.reset(token)


def observing():
    return _sink.get() is not None


def publish(event, **data):
    callback = _sink.get()
    if callback is not None:
        try:
            callback(event, data)
        except Exception:
            # 个别游戏版本的展示字段可能不同。不能影响战斗、重复点击或阻止停止。
            logging.getLogger(__name__).exception("无法更新任务面板 %s", event)


def map_nodes(data, floor):
    """把当前 Front 里的可达与备选房排成十列。保留半列宽房间的中心线。"""
    from .abyss_ui import _linked_indices

    anchors = [r["pos"][1] for r in data["rooms"] if r.get("enterable") and r.get("pos")]
    if floor is None or not anchors or max(anchors) - min(anchors) > 3:
        return []
    rooms = {}
    for i, room in enumerate(data["rooms"]):
        if room.get("hidden") or not room.get("pos"):
            continue
        x, y = room["pos"]
        number = floor + 1 + round((anchors[0] - y) / 360)
        if not floor < number <= (floor // 10 + 1) * 10:
            continue
        lane = round(x / 267) + 4
        if 0 <= lane <= 8:
            rooms[i] = dict(id=number * 10 + lane, floor=number, lane=lane, kind=room["type"],
                            available=bool(room["enterable"]))
    for i, node in rooms.items():
        node["links"] = [rooms[j]["id"] for j in _linked_indices(data["rooms"][i], data)
                         if j in rooms and rooms[j]["floor"] == node["floor"] + 1]
    return list(rooms.values())


def projected(nodes, first, route):
    """沿真路匹配规划器的房型序列，同型岔路必须能走完后缀才可高亮。"""
    by_id = {node["id"]: node for node in nodes}

    @lru_cache(None)
    def match(key, index):
        node = by_id.get(key)
        if not node or node["kind"] != route[index]:
            return []
        if index == len(route) - 1:
            return [key]
        for dest in node["links"]:
            tail = match(dest, index + 1)
            if tail:
                return [key, *tail]
        return []

    if not route or first not in by_id:
        return []
    return match(first, 0) or [first]


def _active_paths(node, path=""):
    if node.get("active", True):
        path += "/" + node["name"]
        yield node, path
        for child in node.get("children", ()):
            yield from _active_paths(child, path)


def reward_grid(tree, source):
    """仅计可见奖励格，不拿货架、模板或寄送候选充当掉落。不推测未导出的物品名。"""
    canvas, area = {
        "battle": ("UICanvas", "/RightContents/Scroll/Item/"),
        "reward": ("Front", "/Popup_NetherRewards(Clone)/"),
        "returned": ("UICanvas", "/Scene_NetherResult/Contents/Contents2/ItemList/"),
    }[source]
    root = next((c for c in tree.get("canvases", ()) if c.get("name") == canvas), {})
    counts = Counter()
    score = None
    if root:
        for n, path in _active_paths(root):
            if source == "returned" and path.endswith("/ScoreList/TotalScore/Value"):
                text = n.get("text", "").replace(",", "")
                if text.isdigit():
                    score = int(text)
            if area not in path or not re.search(r"/Thumbnail_ContentAll[^/]*/RootUI/Fade/[^/]+$", path):
                continue
            if n["name"] == "EquipmentNether" and n.get("screen") and not any(
                    on and x["name"] == "Button" for x, on in walk(n)):
                continue
            if n["name"] in ("Equipment", "EquipmentNether"):
                # 结算有时能看到 L / C / E 等装备标记。只复述游戏给的字母。
                tag = next((x["name"].split("_")[-1] for x, on in walk(n)
                            if on and re.fullmatch(r"Sprite_RankFrame_[A-Z]+", x["name"])), "")
                counts["装备" + (" · " + tag if tag else "")] += 1
            elif n["name"] == "Item":
                counts["道具"] += 1
    return dict(counts), score


def update(view, event, data):
    """仅在 RunEngine 持锁时写入。历史和界面共享同一份有界、可序列化的摘要。"""
    if event in ("purchase", "debuff", "grid", "items") and data.get("source") != "returned":
        # 普通进房时账本仍在上一层。接手已打开的房间时 HUD 层数已经更新。
        data = dict(data, floor=max(data["floor"], view.get("room", {}).get("floor", 0)))
    if event == "balance":
        if not view.get("rooms") or data.get("floor") != view["rooms"][-1]["floor"]:
            return False
        room = view["rooms"][-1]
        if "coins" not in room or "coins" not in data:
            return False
        if "coinDelta" in room:
            return False
        room["coinDelta"] = data["coins"] - room["coins"]
        room["keyDelta"] = data.get("keys", room["keys"]) - room["keys"]
        if room["kind"] == "treasure" or (room["kind"] == "event" and not view.get("choice")):
            # 货币与可带回物品共用 Item 格。以本层实际余额差做二次核对。
            for amount in (room["coinDelta"], room["keyDelta"]):
                if amount <= 0:
                    continue
                for i in view.get("items", []):
                    if i["floor"] == room["floor"] and i["name"] == "道具" and i["count"] == amount:
                        view["items"].remove(i)
                        break
    elif event == "event_choice":
        view["choice"] = data
        view["round"] = view.get("round", 0) + 1
    elif event == "items":
        room = view.get("room", {})
        source = room.get("kind", data.get("origin", "unknown"))
        rows = view.setdefault("items", [])
        key = f'{data["floor"]}:{data["source"]}:{view.get("round", 0)}'
        entries = list(data["entries"])
        if source == "event" and data["source"] == "reward":
            for amount in view.get("choice", {}).values():
                for entry in entries:
                    if not entry["bag"] and entry["count"] == amount:
                        entries.remove(entry)
                        break
        if key in view.setdefault("awardPages", []):
            return False
        view["awardPages"].append(key)
        rows.extend(dict(x, floor=data["floor"], source=source) for x in entries)
    elif event == "map":
        floor = data["floor"]
        nodes = map_nodes(data["data"], floor)
        if not nodes:
            return False
        charts = view.setdefault("charts", [])
        start = floor // 10 * 10 + 1
        if not charts or charts[-1]["start"] != start:
            charts.append(dict(start=start, nodes=[], visited=[], plan=[]))
        chart = charts[-1]
        past = [dict(n, available=False) for n in chart["nodes"] if n["floor"] <= floor]
        chart.update(nodes=past + nodes, plan=[])
    elif event == "plan":
        if data.get("decision"):
            view["decision"] = data["decision"]
            log = view.setdefault("decisions", [])
            if log and log[-1]["floor"] == data["decision"]["floor"]:
                log.pop()
            log.append(data["decision"])
        if not view.get("charts"):
            return False
        chart = view["charts"][-1]
        chart["plan"] = projected(chart["nodes"], data["id"], data["route"])
    elif event == "entered":
        view.pop("choice", None)
        view.pop("round", None)
        view["room"] = data
        view.setdefault("rooms", []).append(dict(data, route=view.get("decision", {}).get("name", "")))
        if view.get("charts"):
            chart = view["charts"][-1]
            if data["id"] is not None and data["id"] not in chart["visited"]:
                chart["visited"].append(data["id"])
                chart["plan"] = [i for i in chart["plan"] if i != data["id"]]
    elif event == "battle_start":
        view["battle"] = {"active": True, "casts": 0}
        view["fights"] = view.get("fights", 0) + 1
    elif event == "battle":
        if view.get("battle") == data:
            return False
        if data.get("custom"):
            view["custom"] = True
        previous = view.get("battle", {}).get("casts", 0)
        view["casts"] = view.get("casts", 0) + max(0, data["casts"] - previous)
        view["battle"] = data
    elif event == "battle_end":
        if view.get("rooms") and "seconds" in data:
            view["rooms"][-1]["seconds"] = data["seconds"]
        battle = view.setdefault("battle", {})
        view["casts"] = view.get("casts", 0) + max(0, data["casts"] - battle.get("casts", 0))
        battle.update(active=False, casts=data["casts"])
    elif event == "sent":
        view["sent"] = view.get("sent", 0) + data["count"]
        from .harvest import mark_sent
        matched = mark_sent(view, data.get("entries", ()))
        view["pendingSend"] = view.get("pendingSend", False) or matched < data["count"]
    elif event in ("purchase", "debuff"):
        if event == "purchase":
            from .harvest import purchase
            entry = purchase(data)
            if entry:
                view.setdefault("items", []).append(entry)
        view.setdefault("loot", []).append(dict(source=event, **data))
    elif event == "grid":
        source, floor = data["source"], data["floor"]
        counts, score = reward_grid(data["tree"], source)
        if score is not None:
            view["score"] = score
        if source == "returned":
            view["returned"] = counts
        elif counts:
            # 转场慢时可反复读到同一页，同层、同一来源只保留最后一次有效观察。
            loot = view.setdefault("loot", [])
            loot[:] = [v for v in loot if (v["source"], v["floor"]) != (source, floor)]
            loot.extend(dict(source=source, floor=floor, name=name, count=count)
                        for name, count in counts.items())
        else:
            return False
    else:
        return False
    return True

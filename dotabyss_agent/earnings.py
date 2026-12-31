"""独立保存刷新版探索摘要，不受最近 30 条带日志记录的滚动影响。"""
from __future__ import annotations

import json
from collections import Counter
from datetime import date, timedelta

from .harvest import totals
from .settings import write_json

SOURCES = ("battle", "elite", "boss", "treasure", "event", "shop")


def summarize(run):
    view = run.get("view", {})
    rooms = view.get("rooms", [])
    if run.get("owner") != "refresh" or not rooms or "startFloor" not in run:
        return None
    # 保留实际用过的顺序，分段或临时切换都不会归入单一策略。
    names = []
    for room in rooms:
        name = room.get("route") or "未记录"
        if not names or name != names[-1]:
            names.append(name)
    outcome = run["status"]
    rows = [r for r in view.get("items", []) if r["source"] != "unknown"]
    sources = {}
    for kind in SOURCES:
        visits = [r for r in rooms if r["kind"] == kind]
        elapsed = [r["seconds"] for r in visits if r.get("seconds") is not None]
        sources[kind] = dict(visits=len(visits), seconds=sum(elapsed), timed=len(elapsed),
                             coins=sum(r.get("coinDelta", 0) for r in visits),
                             items=totals([i for i in rows if i["source"] == kind]))
    return dict(id=run["id"], day=run["started"][:10], difficulty=run["difficulty"],
                target=run["target"], route=" → ".join(names), duration=run["duration"],
                partial=run["startFloor"] > 0 or outcome not in ("settled", "defeated", "insurance"),
                won=outcome == "settled", items=totals(rows), sources=sources)


class Earnings:
    def __init__(self, directory):
        self.path = directory / "abyss_earnings.json"
        self.rows = []
        self.error = ""
        try:
            rows = json.loads(self.path.read_text(encoding="utf-8-sig"))
            if not isinstance(rows, list):
                raise ValueError("格式无效")
            for row in rows:
                date.fromisoformat(row["day"])
                if (not isinstance(row["route"], str) or row["target"] not in (10, 20, 30)
                        or row["difficulty"] not in (1, 2) or type(row["duration"]) is not int
                        or type(row["won"]) is not bool or type(row["partial"]) is not bool):
                    raise ValueError("探索参数或结果无效")
                aggregate([row])
            self.rows = rows
        except FileNotFoundError:
            pass
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError, OSError) as exc:
            self.error = f"收益记录无法读取，原文件已保护 · {exc}"

    def append(self, run):
        row = summarize(run)
        if row and not self.error:
            rows = [row, *self.rows]
            write_json(self.path, rows)
            self.rows = rows

    def report(self, days, difficulty, target, route):
        start = str(date.today() - timedelta(days=days-1)) if days > 0 else ""
        rows = [r for r in self.rows if r["day"] >= start and (not difficulty or difficulty == r["difficulty"])
                and (not target or target == r["target"]) and (not route or route == r["route"])]
        groups = {}
        for row in rows:
            key = (row["difficulty"], row["target"], row["route"])
            groups.setdefault(key, []).append(row)
        return dict(aggregate(rows), error=self.error, comparisons=[
            dict(aggregate(part), difficulty=d, target=t, route=name)
            for (d, t, name), part in groups.items()])


def aggregate(rows):
    whole = [r for r in rows if not r["partial"]]
    wins = [r for r in whole if r["won"]]
    duration = sum(r["duration"] for r in whole)
    counts = Counter()
    # 按整局观察到的获得数计，不宣称是结算带回数。
    for row in whole:
        counts.update(row["items"])
    sources = []
    for kind in SOURCES:
        seen = [r["sources"][kind] for r in rows]
        visits = sum(s["visits"] for s in seen)
        timed = sum(s["timed"] for s in seen)
        items = Counter()
        for source in seen:
            items.update(source["items"])
        bags = sum(v for k, v in items.items() if k != "道具")
        sources.append(dict(kind=kind, visits=visits, items=dict(items),
                            coins=sum(s.get("coins", 0) for s in seen),
                            average=round(bags / visits, 2) if visits else None,
                            seconds=round(sum(s["seconds"] for s in seen)/timed, 1) if timed else None))
    bags = sum(v for k, v in counts.items() if k != "道具")
    return dict(whole=len(whole), wins=len(wins), partial=len(rows)-len(whole),
                rate=round(100*len(wins)/len(whole), 1) if whole else None,
                hourly=round(bags*3600/duration, 2) if duration else None,
                red=round(counts["红"]/len(whole), 3) if whole else None,
                gold=round(counts["金"]/len(whole), 2) if whole else None,
                purple=round(counts["紫"]/len(whole), 2) if whole else None,
                sources=sources)

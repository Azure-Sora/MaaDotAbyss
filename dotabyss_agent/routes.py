"""刷新版选路方案。运行中用快照，按下一间所在区间切换。"""
import json
from copy import deepcopy
from uuid import uuid4

WEIGHTS = dict(battle=6, elite=0, treasure=0, keyed=9, shop=2, gold=10, heal=5, hurt=8, event=1)
SAFE = dict(id="safe", name="稳健通关", mode="avoid", weights=WEIGHTS, revive=True,
            retreat=False, consecutive=False, limit=0, keys=True, coins=True, last=True)
PRESETS = [SAFE, dict(SAFE, id="balanced", name="均衡探索", mode="score", retreat=True,
                      weights=dict(WEIGHTS, elite=9)),
           dict(SAFE, id="elite", name="精英优先", mode="most", retreat=True,
                weights=dict(WEIGHTS, elite=12))]


def validate(row):
    if not isinstance(row, dict) or row.get("mode") not in ("avoid", "score", "most"):
        raise ValueError("请选择精英偏好")
    name = row.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 24 or not name.isprintable():
        raise ValueError("请输入 1～24 字的选路方案名")
    result = dict(name=name.strip(), mode=row["mode"], id=row.get("id", ""))
    for key in ("revive", "retreat", "consecutive", "keys", "coins", "last"):
        if type(row.get(key)) is not bool:
            raise ValueError("选路开关无效")
        result[key] = row[key]
    weights = row.get("weights")
    if not isinstance(weights, dict) or any(type(weights.get(k)) is not int or not 0 <= weights[k] <= 30
                                             for k in WEIGHTS):
        raise ValueError("房间权重范围是 0～30")
    if type(row.get("limit")) is not int or not 0 <= row["limit"] <= 9:
        raise ValueError("每段精英上限为 1～9，0 表示不限")
    return dict(result, weights={k: weights[k] for k in WEIGHTS}, limit=row["limit"])


def default_schedule():
    return {str(i): dict(split=False, ids=["safe"] * 3) for i in (1, 2)}


class RouteBook:
    def __init__(self, directory):
        self.path = directory / "routes.json"
        self.rows = deepcopy(PRESETS)
        self.schedule = default_schedule()
        self.error = ""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8-sig"))
            for row in data["plans"]:
                plan = validate(row)
                if not plan["id"].startswith("route_") or self.find(plan["id"]):
                    raise ValueError("选路编号无效")
                self.rows.append(plan)
            self.schedule = self.checked(data["schedule"])
        except FileNotFoundError:
            pass
        except (AttributeError, KeyError, ValueError, TypeError, OSError) as exc:
            self.rows = deepcopy(PRESETS)
            self.error = f"选路文件读取失败，原文件已保护 · {exc}"

    def checked(self, schedule):
        for d in ("1", "2"):
            row = schedule[d]
            ids = row["ids"]
            if (type(row["split"]) is not bool or not isinstance(ids, list) or len(ids) != 3
                    or not all(self.find(k) for k in ids)):
                raise ValueError("请检查各段的选路方案")
        return {d: dict(split=schedule[d]["split"], ids=schedule[d]["ids"][:]) for d in ("1", "2")}

    def find(self, key):
        return next((r for r in self.rows if r["id"] == key), None)

    def snapshot(self, difficulty):
        if self.error:
            raise ValueError(self.error)
        row = self.schedule[str(difficulty)]
        return deepcopy([self.find(k) for k in (row["ids"] if row["split"] else row["ids"][:1] * 3)])

    def change(self, op, data):
        from .settings import write_json
        if self.error:
            raise ValueError(self.error)
        rows, schedule = self.rows[:], self.schedule
        key = data.get("id", "")
        if op == "schedule":
            schedule = self.checked(data)
        elif op in ("save", "delete"):
            if not isinstance(key, str) or (key and self.find(key) not in self.rows[len(PRESETS):]):
                raise ValueError("内置方案仅可复制")
            if op == "delete":
                if not key:
                    raise ValueError("请选择要删除的选路方案")
                schedule = deepcopy(schedule)
                for level, row in schedule.items():
                    if key in (row["ids"] if row["split"] else row["ids"][:1]):
                        raise ValueError(f"难度 {level} 正在使用该方案，请先更换")
                    # 关闭分段时，历史选择仍保留在后两段。仅清理已删除的引用。
                    row["ids"] = [row["ids"][0] if k == key else k for k in row["ids"]]
                rows.remove(self.find(key))
            else:
                plan = validate(data)
                if any(r["name"].casefold() == plan["name"].casefold() and r["id"] != key for r in rows):
                    raise ValueError("选路名称已存在")
                if key:
                    rows[rows.index(self.find(key))] = plan
                else:
                    key = plan["id"] = "route_" + uuid4().hex
                    rows.append(plan)
        else:
            raise ValueError("未知操作")
        write_json(self.path, dict(plans=rows[len(PRESETS):], schedule=schedule))
        self.rows, self.schedule = rows, schedule
        return key or "ok"

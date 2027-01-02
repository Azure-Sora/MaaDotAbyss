"""界面和命令行共用的本地设置，兼容旧版分开的三个配置文件。"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from uuid import uuid4

from . import runner
from .abyss_modes import AbyssMode
from .battle_plans import BattleStrategy, Plan, Strategy
from .config import LOCAL_DIR


def read_json(path: Path, default):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def write_json(path: Path, data):
    """中途关闭应用时不留下半份配置。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                      prefix=path.name + ".", delete=False)
    try:
        with tmp:
            json.dump(data, tmp, ensure_ascii=False, indent=2)
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def _strategy_key(key, fallback):
    # 未找到的自定义编号也要保留。启动前明确报错，避免意外按另一套策略出击。
    if isinstance(key, str) and (key in ("auto", "collapse") or key.startswith("plan_")):
        return key
    return fallback


def daily_settings(data: dict) -> dict:
    checked = data.get("checked")
    if isinstance(checked, list):
        selected = {runner.ALIASES.get(k, k) for k in checked if isinstance(k, str)}
    else:
        selected = runner.RESERVED
    return {"checked": [t.id for t in runner.TASKS if t.id in selected],
            "strategy": _strategy_key(data.get("strategy"), "collapse")}


def _number(raw, default, minimum, maximum):
    return raw if type(raw) is int and minimum <= raw <= maximum else default


def abyss_settings(mode: AbyssMode, data: dict) -> dict:
    old = mode is AbyssMode.CLASSIC
    target = _number(data.get("target"), 40 if old else 20, 1, mode.max_floor)
    if not old and target not in (10, 20, 30):
        target = 20
    quota = data.get("quota")
    quota = quota if isinstance(quota, dict) else {}
    defaults = {"safe": 6, "rush": 3, "impact": 0, "risk": 0}
    provider = data.get("provider")
    provider = provider.strip() if isinstance(provider, str) else ""
    result = {
        "target": target,
        "max_rooms": _number(data.get("max_rooms"), 30, 1, mode.max_floor),
        "carry_cap": _number(data.get("carry_cap"), 31 if old else 10, 1, 99 if old else 10),
        "quota": {k: _number(quota.get(k), v, 0, 99 if old else 30) for k, v in defaults.items()},
        "settle_mode": 1 if data.get("settle_mode") == 1 else 0,
        "battle_strategy": _strategy_key(data.get("battle_strategy"), "auto"),
        "provider": provider,
        "allow_rescue": bool(provider) and data.get("allow_rescue") is True,
    }
    if old:
        start = data.get("start_floor")
        result["start_floor"] = (start if type(start) is int and start in mode.planner.CHECKPOINTS
                                 else 20 if target >= 20 else 1)
    else:
        result["difficulty"] = _number(data.get("difficulty"), 1, 1, 2)
    return result


class Preferences:
    def __init__(self, directory: Path = LOCAL_DIR):
        from .routes import RouteBook
        self.routes = RouteBook(directory)
        self.directory = directory
        self.plan_file = directory / "battle_strategies.json"
        self.plans: dict[str, Plan] = {}
        self.plan_error = ""
        try:
            data = json.loads(self.plan_file.read_text(encoding="utf-8-sig"))
            if (not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] not in (1, 2)
                    or not isinstance(data.get("strategies"), list)):
                raise ValueError("格式或版本不支持")
            for row in data["strategies"]:
                plan = Plan.parse(row)
                if plan.value in self.plans:
                    raise ValueError("策略编号重复")
                self._check_name(plan)
                self.plans[plan.value] = plan
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            self.plans.clear()
            self.plan_error = f"无法读取 battle_strategies.json，已保护原文件。{exc}"
        self.daily = daily_settings(read_json(self.path("daily"), {}))
        self.abyss = {}
        legacy = read_json(directory / "abyss_params.json", {})
        for mode in AbyssMode:
            path = self.path(mode.value)
            data = read_json(path, {})
            if not path.exists() and ("start_floor" in legacy) == (mode is AbyssMode.CLASSIC):
                data = legacy
            self.abyss[mode.value] = abyss_settings(mode, data)

    def path(self, key: str):
        return self.directory / ("daily_settings.json" if key == "daily" else f"abyss_{key}_params.json")

    def resolve_strategy(self, key: str) -> Strategy:
        if not isinstance(key, str):
            raise ValueError("战斗策略无效")
        for builtin in BattleStrategy:
            if key in (builtin.value, builtin.label):
                return builtin
        if key in self.plans:
            return self.plans[key]
        for plan in self.plans.values():
            if key == plan.label:
                return plan
        raise ValueError(self.plan_error or "未找到战斗策略，请重新选择")

    def _check_name(self, plan: Plan):
        names = [n for s in BattleStrategy for n in (s.value, s.label)]
        names += [p.label for p in self.plans.values() if p.value != plan.value]
        if plan.label.casefold() in {n.casefold() for n in names}:
            raise ValueError("已有同名策略，请换个名字")

    def strategy_uses(self, key):
        result = ["日常战斗"] if self.daily["strategy"] == key else []
        return result + [m.label for m in AbyssMode if self.abyss[m.value]["battle_strategy"] == key]

    def _write_plans(self, plans):
        if self.plan_error:
            raise ValueError(self.plan_error)
        write_json(self.plan_file, {"version": 2, "strategies": [p.export() for p in plans.values()]})
        self.plans = plans

    def save_plan(self, data: dict) -> Plan:
        key = data.get("id", "")
        if not isinstance(key, str) or (key and key not in self.plans):
            raise ValueError("只能修改已有的自定义策略")
        plan = Plan.parse({**data, "id": key or "plan_" + uuid4().hex})
        self._check_name(plan)
        self._write_plans({**self.plans, plan.value: plan})
        return plan

    def delete_plan(self, key: str):
        if key not in self.plans:
            raise ValueError("只能删除自定义策略")
        uses = self.strategy_uses(key)
        if uses:
            raise ValueError(f"请先为{'、'.join(uses)}选择其他策略")
        self._write_plans({k: p for k, p in self.plans.items() if k != key})

    def set_daily(self, checked, strategy):
        updated = daily_settings({"checked": checked, "strategy": self.resolve_strategy(strategy).value})
        write_json(self.path("daily"), updated)
        self.daily = updated

    def set_abyss(self, key, changes):
        if "battle_strategy" in changes:
            self.resolve_strategy(changes["battle_strategy"])
        updated = abyss_settings(AbyssMode(key), {**self.abyss[key], **changes})
        if ("difficulty" in changes and type(changes["difficulty"]) is not int
                or any(name not in updated or updated[name] != value for name, value in changes.items())):
            raise ValueError("深渊参数无效，请检查难度、层数、持码上限和策略")
        write_json(self.path(key), updated)
        self.abyss[key] = updated

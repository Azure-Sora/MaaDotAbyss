"""界面和命令行共用的本地设置，兼容旧版分开的三个配置文件。"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from . import runner
from .abyss_battle import BattleStrategy
from .abyss_modes import AbyssMode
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


def daily_settings(data: dict) -> dict:
    checked = data.get("checked")
    if isinstance(checked, list):
        selected = {runner.ALIASES.get(k, k) for k in checked if isinstance(k, str)}
    else:
        selected = runner.RESERVED
    return {"checked": [t.id for t in runner.TASKS if t.id in selected],
            "strategy": "auto" if data.get("strategy") == "auto" else "collapse"}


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
        "battle_strategy": "collapse" if data.get("battle_strategy") == "collapse" else "auto",
        "provider": provider,
        "allow_rescue": bool(provider) and data.get("allow_rescue") is True,
    }
    if old:
        start = data.get("start_floor")
        result["start_floor"] = (start if type(start) is int and start in mode.planner.CHECKPOINTS
                                 else 20 if target >= 20 else 1)
    return result


class Preferences:
    def __init__(self, directory: Path = LOCAL_DIR):
        self.directory = directory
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

    def set_daily(self, checked, strategy):
        updated = daily_settings({"checked": checked, "strategy": BattleStrategy(strategy).value})
        write_json(self.path("daily"), updated)
        self.daily = updated

    def set_abyss(self, key, changes):
        updated = abyss_settings(AbyssMode(key), {**self.abyss[key], **changes})
        if any(name not in updated or updated[name] != value for name, value in changes.items()):
            raise ValueError("深渊参数无效，请检查层数、持码上限和策略")
        write_json(self.path(key), updated)
        self.abyss[key] = updated

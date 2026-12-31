"""一个进程共享一台设备和一个执行线程。这里不依赖 Qt 或 HTTP。"""
from __future__ import annotations

import threading
import time
from collections import deque
from copy import deepcopy
from datetime import datetime

from . import abyss, harvest, runner, telemetry
from .abyss_modes import AbyssMode
from .device_bridge import BridgeDevice
from .earnings import Earnings
from .settings import Preferences, read_json, write_json

TASK_NAMES = {t.id: t.name for t in runner.TASKS}
OUTCOMES = {
    "settled": "已到达目标并结算",
    "defeated": "战败，请在游戏内查看结算",
    "insurance": "战败，请在游戏内决定是否使用「ロストシグナル」保留物品",
    "ended_early": "未到达目标，已提前结算",
    "target_reached": "到达目标，未找到续行页，请手动确认结算",
    "takeover": "已到达目标，停在续行页等待接管",
    "rooms_exhausted": "已到房间上限，可从当前地图继续",
    "no_candidates": "没有可进入的房间，请检查游戏画面",
}


class Busy(RuntimeError):
    pass


class _Cancelled(BaseException):
    """直接离开多层识别与重试。不能被房间的 except Exception 当作识别失败。"""


def ledger_view(mode, ledger):
    old = mode is AbyssMode.CLASSIC
    colors = {c: ledger.buffs.get(c, 0) for c in ("safe", "rush", "impact", "risk")}
    return dict(floor=ledger.floor, erosion=ledger.erosion, keys=ledger.keys, coins=ledger.coins,
                slots=ledger.total_codes(), cap=ledger.carry_cap, fallen=None if old else ledger.fallen,
                colors=colors, combo={} if old else {c: ledger.combo(c) for c in colors},
                levels={} if old else dict(ledger.levels))


def optional_brain(provider, allow_rescue, task_id, log=print):
    if not provider:
        return None
    try:
        from .brain import Brain

        brain = Brain(provider, allow_rescue=allow_rescue)
        brain.task_ctx = task_id
        return brain
    except Exception as exc:
        log(f"模型未就绪（{type(exc).__name__}），仅使用本地识别")
        return None


def _record_ok(row):
    """旧的或损坏的条目不能阻断启动，以及其他可读记录的显示。"""
    return (isinstance(row, dict)
            and all(isinstance(row.get(k), str) for k in
                    ("id", "owner", "title", "status", "detail", "started"))
            and type(row.get("duration")) is int
            and isinstance(row.get("results"), list)
            and all(isinstance(result, dict) and all(isinstance(result.get(k), str)
                    for k in ("task", "status", "detail")) for result in row["results"])
            and isinstance(row.get("logs"), list)
            and all(isinstance(line, str) for line in row["logs"]))


class RunEngine:
    """启动、停止与切换策略共用同一把锁。耗时的游戏操作都在锁外。"""

    def __init__(self, prefs: Preferences, factory=BridgeDevice):
        self.prefs = prefs
        self.factory = factory
        self._lock = threading.RLock()
        self._updating = False
        self._cancel = threading.Event()
        self.worker: threading.Thread | None = None
        self._device = None
        self._run = {}
        self._logs = deque(maxlen=1200)
        self.earnings = Earnings(prefs.directory)
        self._history_file = prefs.directory / "run_history.json"
        self._history = [r for r in read_json(self._history_file, []) if _record_ok(r)][:30]
        self._revision = 0

    def snapshot(self, previous=-1):
        """运行界面只取变化后的轻量快照。长日志和历史详情按需读取。"""
        with self._lock:
            if self._revision == previous:
                return None
            return dict(revision=self._revision, run=deepcopy(self._run),
                        recent=list(self._logs)[-5:])

    def history(self):
        with self._lock:
            return deepcopy([{k: v for k, v in record.items() if k != "logs"} for record in self._history])

    def logs(self, run_id=None, tail=1200):
        with self._lock:
            if not run_id or run_id == self._run.get("id"):
                return list(self._logs)[-max(1, tail):]
            for r in self._history:
                if r["id"] == run_id:
                    return r["logs"][-max(1, tail):]
            return []

    def status(self):
        with self._lock:
            run = self._run
            running = bool(run.get("running"))
            return dict(running=running, mode=run.get("mode") if running else None,
                        owner=run.get("owner") if running else None,
                        tasks=run.get("ids", [])[:] if running else [],
                        backend="bridge" if self._device else None, game_bound=self._device is not None,
                        strategy=run.get("strategy"), ledger=deepcopy(run.get("ledger", {})),
                        results=deepcopy(run.get("results", [])))

    def preview_device(self):
        with self._lock:
            return (self._run.get("id"), self._device) if self._run.get("running") else (None, None)

    def start_daily(self, ids, strategy=None):
        tasks = runner.select(ids)
        keys = [t.id for t in tasks]
        with self._lock:
            choice = self.prefs.resolve_strategy(strategy if strategy is not None else self.prefs.daily["strategy"])
            self._launch("daily", "清日常", keys, choice, self._daily, (keys, choice))
        return {"started": keys, "strategy": choice.value}

    def start_abyss(self, key):
        mode = AbyssMode(key)
        with self._lock:
            cfg = deepcopy(self.prefs.abyss[mode.value])
            mode.validate(cfg.get("start_floor", 1), cfg["target"])
            if mode is AbyssMode.REFRESH:
                cfg["routes"] = self.prefs.routes.snapshot(cfg["difficulty"])
            self._launch(mode.value, mode.label, [mode.task_id], self.prefs.resolve_strategy(cfg["battle_strategy"]),
                         self._abyss, (mode, cfg), cfg["target"])

    def reserve_update(self, active):
        with self._lock:
            if active and self._run.get("running"):
                return False
            self._updating = active
            return True

    def _launch(self, owner, title, ids, strategy, work, args, target=0):
        with self._lock:
            if self._updating:
                raise Busy("助手正在更新，请等待更新完成")
            if self._run.get("running"):
                raise Busy("已有任务正在执行，请等待它结束")
            self._logs.clear()
            self._device = None
            self._strategy = strategy
            self._route_override = None
            self._cancel = threading.Event()
            self._run = dict(id=str(time.time_ns()), owner=owner, title=title, ids=ids,
                             mode="daily" if owner == "daily" else "abyss",
                             target=target, strategy=strategy.value, strategyLabel=strategy.label,
                             running=True, stopping=False,
                             started=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                             status="running", current=ids[0], results=[], ledger={}, view={},
                             detail="正在连接游戏", duration=0)
            self._revision += 1
            self.worker = threading.Thread(target=self._execute, args=(work, args),
                                           name=f"task-{owner}", daemon=True)
            try:
                self.worker.start()
            except RuntimeError:
                self._run = {}
                raise

    def stop(self, owner=None):
        with self._lock:
            if not self._run.get("running") or (owner and self._run["owner"] != owner):
                return False
            self._cancel.set()
            self._run.update(stopping=True, detail="正在停止，等待当前操作返回")
            self._revision += 1
            return True

    def set_strategy(self, owner, value):
        with self._lock:
            choice = self.prefs.resolve_strategy(value)
            active = self._run.get("running") and self._run["owner"] == owner
            self.prefs.set_abyss(owner, {"battle_strategy": choice.value})
            if active:
                self._strategy = choice
                self._run.update(strategy=choice.value, strategyLabel=choice.label)
                self._log(f"切换战斗策略 · {choice.label}")

    def change_route(self, op, data):
        with self._lock:
            if op != "live":
                if (op == "delete" and self._run.get("running")
                        and self._run.get("routeOverride") == data.get("id")):
                    raise Busy("请先取消正在使用的临时选路方案")
                return self.prefs.routes.change(op, data)
            if not self._run.get("running") or self._run["owner"] != "refresh":
                raise Busy("没有进行中的刷新版探索")
            key = data["id"]
            plan = self.prefs.routes.find(key)
            if key and not plan:
                raise ValueError("未找到选路方案")
            self._route_override = deepcopy(plan)
            self._run["routeOverride"] = key
            self._revision += 1
            return "ok"

    def _check_editable(self, key):
        if self._run.get("running") and self._run["strategy"] == key:
            raise Busy("这套策略正在运行，请先切换策略或等待任务结束")

    def save_plan(self, data):
        with self._lock:
            self._check_editable(data.get("id"))
            return self.prefs.save_plan(data)

    def delete_plan(self, key):
        with self._lock:
            self._check_editable(key)
            self.prefs.delete_plan(key)

    def _check(self):
        if self._cancel.is_set():
            raise _Cancelled()

    def _log(self, text):
        with self._lock:
            self._logs.append(time.strftime("%H:%M:%S  ") + str(text).strip())
            self._revision += 1

    def _observe(self, event, data):
        with self._lock:
            view = self._run["view"]
            if (event == "items" and data.get("source") == "reward" and not view.get("room")
                    and self._history):
                harvest.resume_names(self._history[0], data)
            if telemetry.update(view, event, data):
                self._revision += 1

    def _execute(self, work, args):
        start = time.monotonic()
        try:
            self._check()
            device = self.factory(check_stop=self._check)
            self._check()
            with self._lock:
                self._device = device
            with telemetry.observe(self._observe):
                status, detail = work(device, *args)
        except _Cancelled:
            status, detail = "stopped", "已停止，游戏已经收到的操作仍可能继续"
        except Exception as exc:
            status, detail = "failed", str(exc) or type(exc).__name__
        with self._lock:
            r = self._run
            self._device = None
            if "battle" in r["view"]:
                r["view"]["battle"]["active"] = False
            if not r["results"] or r["results"][-1]["task"] != r["current"]:
                r["results"].append(dict(type="result", mode=r["mode"], task=r["current"],
                                         status="incomplete" if status == "stopped" else status,
                                         detail=detail))
            self._log(detail)
            r.update(running=False, stopping=False, status=status, detail=detail,
                     duration=round(time.monotonic() - start))
            record = dict(r, logs=list(self._logs)[-200:])
            self._history = [record, *self._history[:29]]
            try:
                self.earnings.append(record)
            except (OSError, TypeError, ValueError, KeyError) as exc:
                self._log(f"保存收益统计失败 · {exc}")
            try:
                write_json(self._history_file, self._history)
            except OSError as exc:
                self._log(f"运行记录仅保留在本次会话 · {exc}")
            self._revision += 1

    def _daily(self, device, ids, strategy):
        def report(event):
            with self._lock:
                if event["type"] == "start":
                    self._run.update(current=event["task"], detail=TASK_NAMES[event["task"]])
                else:
                    self._run["results"].append({**event, "mode": "daily"})
                self._revision += 1

        results = runner.run_selected(ids, strategy=strategy, log=self._log, stop_event=self._cancel,
                                      event_cb=report, _device=device)
        if all(r["status"] == "done" for r in results) and len(results) == len(ids):
            return "done", f"已完成全部 {len(ids)} 项任务"
        self._check()
        last = results[-1]
        return last["status"], f"{TASK_NAMES[last['task']]} · {last['detail']}"

    def _abyss(self, device, mode, cfg):
        ledger = None

        def strategy():
            self._check()
            with self._lock:
                return self._strategy

        def log(text):
            self._check()
            with self._lock:
                self._log(text)
                if ledger is not None:
                    self._run["ledger"] = ledger_view(mode, ledger)
                self._run["detail"] = str(text).strip()

        quota = {k: v for k, v in cfg["quota"].items() if v}
        ledger = abyss.prepare_run(device, mode, cfg.get("start_floor", 1), cfg["target"],
                                   quota, cfg["carry_cap"], log=log, difficulty=cfg.get("difficulty", 1))
        with self._lock:
            self._run.update(difficulty=cfg.get("difficulty", 0), startFloor=ledger.floor,
                             routeNames=[row["name"] for row in cfg.get("routes", [])])

        def route_for(floor):
            with self._lock:
                return self._route_override or cfg["routes"][min(2, floor // 10)]

        log(f"战斗策略 · {strategy().label}")
        brain = optional_brain(cfg["provider"], cfg["allow_rescue"], mode.task_id, log)
        outcome = abyss.run_to_floor(device, ledger, brain=brain, log=log,
                                     max_rooms=cfg["max_rooms"], battle_strategy=strategy,
                                     route_for=route_for if mode is AbyssMode.REFRESH else None,
                                     settle_mode="takeover" if cfg["settle_mode"] else "settle")
        with self._lock:
            self._run["ledger"] = ledger_view(mode, ledger)
        status = outcome["status"]
        floor = outcome.get("floor", ledger.floor)
        return status, f"第 {floor} 层 · {OUTCOMES.get(status, status)}"

"""Qt Quick 的数据接口。引擎持有任务，窗口只持有显示用快照。"""
from __future__ import annotations

import threading
from datetime import date, timedelta

from PySide6.QtCore import QObject, Property, QTimer, Signal, Slot
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtQuick import QQuickImageProvider

from . import modelstore, runner, usage
from .abyss_ui import read_map
from .battle_plans import BattleStrategy, PlanState
from .device_bridge import bridge_info, bridge_post, read_overview
from .engine import Busy, RunEngine, _Cancelled
from .settings import read_json, write_json
from .strategy_editor import editor_specs, simulate
from .telemetry import map_nodes
from .updater import Updater


def current_map(info, hud, previous):
    """仅在手动查看当前深渊时读一次地图。同一进程、版本、层数复用，转场结果丢弃。"""
    floor = hud["floor"]
    if previous and previous.get("pid") == info.get("pid") and all(
            previous.get(k) == hud[k] for k in ("version", "floor")):
        return previous
    tree = bridge_post("ui", {"canvas": "MapCanvas", "max_nodes": 30000},
                       port=info["port"], timeout=3)
    if tree.get("scene") != "Nether":
        return None
    nodes = map_nodes(read_map(tree), floor)
    if not nodes:
        return None
    after = read_overview(info)
    if any(after.get(k) != hud[k] for k in ("scene", "version", "floor")):
        return None
    return dict(pid=info["pid"], version=hud["version"], floor=floor,
                start=floor // 10 * 10 + 1, nodes=nodes, visited=[], plan=[])


def daily_week(records, today):
    """按本机开始日期统计最近七天。重复执行只计一次完成，时长则累计。"""
    days = {}
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        days[day.isoformat()] = dict(day=day.day, month=day.month, weekday="一二三四五六日"[day.weekday()],
                                     ids=[], sessions=0, duration=0, last="")
    known = {t.id for t in runner.TASKS}
    for record in records:
        day = days.get(record["started"][:10])
        if not day or record["owner"] != "daily":
            continue
        day["sessions"] += 1
        day["duration"] += record["duration"]
        day["last"] = day["last"] or record["id"]
        for r in record["results"]:
            if r["task"] in known and r["status"] == "done" and r["task"] not in day["ids"]:
                day["ids"].append(r["task"])
    return list(days.values())


class GameImage(QQuickImageProvider):
    """只在内存里保留一帧。URL 改变时 Quick 重新取图。"""

    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)
        self.frame = QImage()

    def requestImage(self, image_id, size, requested_size):
        image = QImage(self.frame)
        size.setWidth(image.width())
        size.setHeight(image.height())
        return image


class Desktop(QObject):
    runChanged = Signal()
    historyChanged = Signal()
    optionsChanged = Signal()
    connectionChanged = Signal()
    previewChanged = Signal()
    providersChanged = Signal()
    notice = Signal(str)
    activate = Signal()
    requestQuit = Signal()
    discovered = Signal(int, list, str)

    _checked = Signal(int, dict)
    _captured = Signal(str, QImage)

    def __init__(self, engine: RunEngine, *, monitor=True, providers=modelstore.store):
        super().__init__()
        self.engine = engine
        self.prefs = engine.prefs
        self._updater = Updater(self, self.prefs.directory)
        self._updater.notice.connect(self.notice)
        self.providers = providers
        self.images = GameImage()
        self._preview = ""
        self._serial = 0
        self._revision = -1
        self._run = {}
        self._trial = None
        self._recent = []
        self._records = engine.history()
        self._panels = self.prefs.directory / "abyss_panels.json"
        self._folded = read_json(self._panels, {})
        self._today = date.today()
        self._port = -1
        self._overview = {}
        self._watch_map = ""
        self._monitor = monitor
        self._checking = False
        self._capturing = False
        self._watching = False
        self._closed = threading.Event()
        self._checked.connect(self._connection)
        self._captured.connect(self._show_image)
        self.requestQuit.connect(self.refresh)
        self.refresh()
        self._timer(120, self.refresh)
        self._timer(30000, self._calendar)
        if monitor:
            self._timer(5000, self.probe)
            self._timer(2800, self.capture)
            self.probe()

    def _timer(self, ms, callback):
        timer = QTimer(self)
        timer.timeout.connect(callback)
        timer.start(ms)

    def shutdown(self):
        self._closed.set()
        self._updater.shutdown()
        for timer in self.findChildren(QTimer):
            timer.stop()
        self.engine.stop()

    @Property(QObject, constant=True)
    def updater(self):
        return self._updater

    @Property("QVariantList", constant=True)
    def tasks(self):
        return runner.load_tasks()

    @Property("QVariantMap", notify=optionsChanged)
    def options(self):
        return {"daily": self.prefs.daily, **self.prefs.abyss}

    @Slot(str, result=bool)
    def collapsed(self, tag):
        return self._folded.get(tag) is True

    @Slot(str, bool)
    def collapse(self, tag, value):
        self._folded[tag] = value
        try:
            write_json(self._panels, self._folded)
        except OSError as exc:
            self.notice.emit(f"折叠状态仅保留在本次会话 · {exc}")

    @Property("QVariantMap", notify=optionsChanged)
    def routes(self):
        book = self.prefs.routes
        return dict(plans=book.rows, schedule=book.schedule, error=book.error)

    @Slot(str, "QVariantMap", result=str)
    def changeRoute(self, op, data):
        try:
            key = self.engine.change_route(op, data)
        except (Busy, ValueError, TypeError, KeyError, OSError) as exc:
            self.notice.emit(str(exc))
            return ""
        self.optionsChanged.emit()
        self.refresh()
        return key

    @Property("QVariantList", notify=optionsChanged)
    def strategies(self):
        items = [dict(id=s.value, name=s.label, builtin=True) for s in BattleStrategy]
        items.extend(dict(p.export(), builtin=False) for p in self.prefs.plans.values())
        for item in items:
            item["uses"] = self.prefs.strategy_uses(item["id"])
        return items

    @Property("QVariantMap", constant=True)
    def strategySpecs(self):
        return editor_specs()

    @Property(str, constant=True)
    def strategyError(self):
        return self.prefs.plan_error

    @Slot("QVariantMap", result=str)
    def saveStrategy(self, data):
        try:
            plan = self.engine.save_plan(data)
        except (ValueError, Busy, OSError) as exc:
            self.notice.emit(str(exc))
            return ""
        self.optionsChanged.emit()
        return plan.value

    @Slot(str, result=bool)
    def deleteStrategy(self, key):
        try:
            self.engine.delete_plan(key)
        except (ValueError, Busy, OSError) as exc:
            self.notice.emit(str(exc))
            return False
        self.optionsChanged.emit()
        return True

    @Slot(str, "QVariantMap", str, result="QVariantMap")
    def trialStrategy(self, key, data, operation):
        plan = self.prefs.plans.get(key)
        if not plan:
            return {}
        if operation == "reset" or not self._trial or self._trial.plan != plan:
            self._trial = PlanState(plan)
        return simulate(self._trial, data, commit=operation == "cast")

    @Property("QVariantMap", notify=runChanged)
    def run(self):
        return self._run

    @Property("QVariantList", notify=runChanged)
    def recent(self):
        return self._recent

    @Property("QVariantList", notify=historyChanged)
    def records(self):
        return self._records

    def _calendar(self):
        if date.today() != self._today:
            self._today = date.today()
            self.historyChanged.emit()

    @Property("QVariantList", notify=historyChanged)
    def dailyWeek(self):
        return daily_week(self._records, self._today)

    @Property("QVariantMap", notify=historyChanged)
    def lastDaily(self):
        latest = {}
        for r in self._records:
            if r["owner"] == "daily":
                for result in r["results"]:
                    latest.setdefault(result["task"], {**result, "started": r["started"]})
        return latest

    @Property(str, notify=previewChanged)
    def preview(self):
        return self._preview

    @Property(int, notify=connectionChanged)
    def bridgePort(self):
        return self._port

    @Property("QVariantMap", notify=connectionChanged)
    def overview(self):
        return self._overview

    @Slot()
    def refresh(self):
        snap = self.engine.snapshot(self._revision)
        if not snap:
            return
        self._revision = snap["revision"]
        run = snap["run"]
        if self._preview and (not run.get("running") or run.get("id") != self._run.get("id")):
            self.images.frame = QImage()
            self._preview = ""
            self.previewChanged.emit()
        self._run = run
        self._recent = snap["recent"]
        if run and not run["running"]:
            self._records = self.engine.history()
            self.historyChanged.emit()
        self.runChanged.emit()

    @Slot(str, result=bool)
    def start(self, key):
        try:
            if key == "daily":
                self.engine.start_daily(self.prefs.daily["checked"])
            else:
                self.engine.start_abyss(key)
        except (Busy, ValueError, RuntimeError) as exc:
            self.notice.emit(str(exc))
            return False
        self.refresh()
        return True

    @Slot(str)
    def stop(self, key):
        self.engine.stop(key)
        self.refresh()

    @Slot(str, "QVariantMap", result=bool)
    def save(self, key, changes):
        try:
            running = self.engine.status()["owner"]
            if key != "daily" and set(changes) == {"battle_strategy"}:
                self.engine.set_strategy(key, changes["battle_strategy"])
            elif running == key:
                raise Busy("请等当前任务结束后再修改")
            elif key == "daily":
                self.prefs.set_daily(**{**self.prefs.daily, **changes})
            else:
                self.prefs.set_abyss(key, changes)
        except (Busy, ValueError, KeyError, TypeError, OSError) as exc:
            self.notice.emit(str(exc))
            self.optionsChanged.emit()
            return False
        self.optionsChanged.emit()
        self.refresh()
        return True

    @Property("QVariantList", notify=historyChanged)
    def earnedRoutes(self):
        return sorted({r["route"] for r in self.engine.earnings.rows})

    @Slot(int, int, int, str, result="QVariantMap")
    def earnings(self, days, difficulty, target, route):
        return self.engine.earnings.report(days, difficulty, target, route)

    @Slot(str, result=str)
    def logs(self, run_id):
        return "\n".join(self.engine.logs(run_id))

    @Slot(str)
    def copyText(self, text):
        QGuiApplication.clipboard().setText(text)
        self.notice.emit("已复制日志")

    @Slot()
    def probe(self):
        if self._checking or self._closed.is_set():
            return
        self._checking = True
        version = self._watch_map
        previous = self._overview.get("chart")

        def check():
            info = bridge_info(timeout=0.65)
            overview = {}
            if info:
                try:
                    overview = read_overview(info)
                    if (version and overview.get("scene") == "Nether"
                            and overview.get("version") == version and "floor" in overview
                            and not self.engine.status()["running"]):
                        chart = current_map(info, overview, previous)
                        if chart:
                            overview["chart"] = chart
                except Exception:
                    pass  # 转场或旧插件不影响在线状态，也不沿用上一场景的资源
            if not self._closed.is_set():
                self._checked.emit(int(info["port"]) if info else 0, overview)

        threading.Thread(target=check, name="bridge-ping", daemon=True).start()

    @Slot(str)
    def watchMap(self, version):
        self._watch_map = version
        if version and self._monitor and self._overview.get("scene") == "Nether":
            self.probe()

    @Slot(int, dict)
    def _connection(self, port, overview=None):
        self._checking = False
        if self._port != port or self._overview != (overview or {}):
            self._port = port
            self._overview = overview or {}
            self.connectionChanged.emit()

    @Slot(bool)
    def watchPreview(self, visible):
        self._watching = visible
        if visible:
            QTimer.singleShot(0, self.capture)
        elif self._preview:
            self._preview = ""
            self.images.frame = QImage()
            self.previewChanged.emit()

    def capture(self):
        if not self._watching:
            return
        run_id, device = self.engine.preview_device()
        if device is None or self._capturing or self._closed.is_set() or self._run.get("stopping"):
            return
        self._capturing = True

        def read():
            image = QImage()
            try:
                bgr = device.screenshot(preview=True)
                h, w = bgr.shape[:2]
                image = QImage(bgr.data, w, h, bgr.strides[0], QImage.Format.Format_BGR888).copy()
            except (Exception, _Cancelled):
                pass  # 切场景时可能暂时没有可用的渲染纹理
            finally:
                if not self._closed.is_set():
                    self._captured.emit(run_id, image)

        threading.Thread(target=read, daemon=True, name="game-preview").start()

    @Slot(str, QImage)
    def _show_image(self, run_id, image):
        self._capturing = False
        if not self._watching or self.engine.preview_device()[0] != run_id or image.isNull():
            return
        self.images.frame = image
        self._serial += 1
        self._preview = f"image://game/{self._serial}"
        self.previewChanged.emit()

    @Property("QVariantList", notify=providersChanged)
    def services(self):
        return self.providers.public()

    @Property(str, constant=True)
    def modelProblem(self):
        return self.providers.problem

    @Slot(str, "QVariantMap", result=str)
    def updateService(self, action, data):
        """返回非空错误消息时保留编辑框。删除前先要求解除深渊的引用。"""
        if self.engine.status()["running"]:
            return "请在任务结束后修改模型服务"
        name = data.get("name", "")
        try:
            if action == "activate":
                self.providers.set_active(name)
            elif action == "remove":
                if any(cfg["provider"] == name for cfg in self.prefs.abyss.values()):
                    return "深渊仍在使用这项服务，请先在对应页面的更多设置中切换模型"
                self.providers.remove(name)
            elif action in ("add", "edit"):
                self.providers.upsert(name, data["url"], data["model"], data.get("key", ""),
                                      editing=action == "edit")
            else:
                return "未知操作"
        except (KeyError, ValueError, OSError) as exc:
            return str(exc)
        self.providersChanged.emit()
        return ""

    @Slot(int, str, str, str)
    def discover(self, serial, name, url, key):
        def fetch():
            error = ""
            models = []
            try:
                token = key.strip() or self.providers.key(name, endpoint=url)
                models = modelstore.discover_models(url, token)
                if not models:
                    error = "服务未返回模型名，请手动填写"
            except (ValueError, OSError):
                error = "请检查地址和密钥，更换地址后需重新填写密钥"
            except Exception as exc:
                error = f"获取失败（{type(exc).__name__}），可手动填写模型名"
            if not self._closed.is_set():
                self.discovered.emit(serial, models, error)

        if not url.startswith(("http://", "https://")):
            self.discovered.emit(serial, [], "请填写服务地址")
            return
        threading.Thread(target=fetch, name="model-list", daemon=True).start()

    @Slot(int, result="QVariantMap")
    def totals(self, days):
        data = usage.aggregate(days or None)
        return {k: data[k] for k in ("total", "by_model", "by_scene", "by_day", "recent")}

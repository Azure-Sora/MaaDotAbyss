"""实际加载 QML，通过鼠标和键盘操作离屏窗口。所有执行和模型请求都替换为本地假对象。"""
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
HOME = tempfile.TemporaryDirectory()
os.environ.update(DOTABYSS_LOCAL_DIR=HOME.name, DOTABYSS_GAME_DIR=HOME.name)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QCoreApplication, QEvent, Qt, qInstallMessageHandler
from PySide6.QtGui import QFontDatabase, QImage
from PySide6.QtTest import QTest

from dotabyss_agent import abyss, gui, modelstore, runner, usage
from dotabyss_agent.abyss_modes import AbyssMode
from dotabyss_agent.control import EngineCommands
from dotabyss_agent.desktop import Desktop
from dotabyss_agent.engine import RunEngine
from dotabyss_agent.settings import Preferences

IDS = [t.id for t in runner.TASKS]


def items(node):
    yield node
    for child in node.childItems():
        yield from items(child)


class WindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = gui.application()
        if sys.platform == "win32" and cls.qt.platformName() == "offscreen":
            for face in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf", "consola.ttf"):
                QFontDatabase.addApplicationFont(str(Path(os.environ["WINDIR"]) / "Fonts" / face))

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.warnings = []

        def capture(kind, ctx, text):
            if any(x in text for x in (".qml:", "ReferenceError", "TypeError", "Binding loop", "image://")):
                self.warnings.append(text)

        self.previous = qInstallMessageHandler(capture)
        self.addCleanup(qInstallMessageHandler, self.previous)
        self.root = Path(folder.name)
        self.prefs = Preferences(self.root)
        self.factory = Mock()
        self.engine = RunEngine(self.prefs, self.factory)
        self.store = modelstore.ModelStore(self.root / "providers.json")
        self.desk = Desktop(self.engine, providers=self.store, monitor=False)
        self.qml, self.window = gui.create_window(self.desk)
        self.window.resize(930, 600)
        self.window.show()
        self.settle()

    def tearDown(self):
        self.desk.shutdown()
        if self.engine.worker:
            self.engine.worker.join(timeout=2)
        self.window.hide()
        self.qml.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.assertFalse(self.warnings, "\n".join(self.warnings))

    def settle(self):
        # 离屏平台上 grabWindow 也会同步 polish，使 Layout 位置对点击生效。
        time.sleep(0.004)
        QTest.qWait(5)
        self.desk.refresh()
        self.window.grabWindow()

    def until(self, condition):
        deadline = time.monotonic() + 4
        while not condition() and time.monotonic() < deadline:
            self.settle()
        self.assertTrue(condition())

    def item(self, name):
        matches = [x for x in items(self.window.contentItem()) if x.objectName() == name and x.isVisible()]
        self.assertEqual(len(matches), 1, (name, self.warnings))
        return matches[0]

    def click(self, name, fraction=0.5):
        obj = self.item(name)
        self.assertTrue(obj.isEnabled(), name)
        center = obj.boundingRect().center()
        center.setX(obj.width() * fraction)
        point = obj.mapToScene(center).toPoint()
        self.assertTrue(0 <= point.x() < self.window.width() and 0 <= point.y() < self.window.height(),
                        (name, point))
        QTest.mouseClick(self.window, Qt.LeftButton, Qt.NoModifier, point)
        self.settle()

    def key(self, key):
        QTest.keyClick(self.window, key)
        self.settle()

    def pick(self, name, key):
        self.click(name)
        self.key(key)
        self.key(Qt.Key_Return)

    def test_daily(self):
        self.assertEqual(self.prefs.daily["checked"], IDS)
        self.click("select-all")
        self.assertFalse(self.item("run-button").isEnabled())
        self.assertEqual(Preferences(self.root).daily["checked"], [])
        self.click("task-adventure_intercept")
        self.pick("daily-strategy", Qt.Key_Up)
        self.assertEqual(Preferences(self.root).daily, {"checked": [IDS[3]], "strategy": "auto"})
        self.click("select-all")
        self.assertEqual(self.prefs.daily["checked"], IDS)
        self.factory.assert_not_called()

    def test_art_and_compact_layout(self):
        # 图片来自本地，所有勾选行和策略在最小窗口都无需滚动。
        atlas = self.item("journeys")
        self.assertGreater(atlas.property("sourceSize").width(), 0)
        self.assertEqual(atlas.property("band"), 0)
        for width, height in ((930, 600), (1120, 730), (1460, 900)):
            self.window.resize(width, height)
            self.settle()
            bottom = 0
            for key in IDS:
                row = self.item("task-" + key)
                self.assertTrue(self.item("task-icon-" + key).property("ready"), key)
                rect = row.mapRectToScene(row.boundingRect())
                self.assertGreaterEqual(rect.top(), bottom)
                self.assertLessEqual(rect.bottom(), height)
                self.assertGreaterEqual(rect.height(), 39)
                bottom = rect.bottom()
            for key in ("daily", "refresh", "classic", "history", "settings"):
                self.assertFalse(self.item("label-" + key).property("truncated"), key)
        for key, band in (("refresh", 1), ("classic", 2), ("daily", 0)):
            self.click("nav-" + key)
            self.assertIs(self.item("journeys"), atlas)
            self.assertEqual(atlas.property("band"), band)
        self.click("nav-history")
        workshop = self.item("workshop")
        self.until(lambda: workshop.property("sourceSize").width() > 0)
        self.click("connection")
        self.assertEqual(self.window.property("pageKey"), "settings")
        self.assertIs(self.item("workshop"), workshop)
        self.click("settings-tab-1")
        self.click("connection")
        self.item("add-service")
        self.factory.assert_not_called()

    def test_boss_floor_route(self):
        self.click("nav-refresh")
        for i in (0, 2, 1):
            self.click(f"target-{i}")
            self.assertEqual(Preferences(self.root).abyss["refresh"]["target"], (i + 1) * 10)
            self.assertTrue(self.item(f"target-{i}").property("current"))
        self.factory.assert_not_called()

    def test_abyss_parameters_and_cancel(self):
        self.click("nav-refresh")
        self.click("target-2")
        self.pick("battle-strategy", Qt.Key_Down)
        self.pick("settle-mode", Qt.Key_Down)
        self.click("codes")
        self.assertEqual(self.item("quota-safe").property("value"), 6)
        self.click("quota-safe", .9)
        self.key(Qt.Key_Escape)
        self.click("codes")
        self.assertEqual(self.item("quota-safe").property("value"), 6)
        self.click("quota-safe", .9)
        self.click("quota-sheet-submit")
        self.click("advanced")
        self.assertFalse(self.item("rescue").isEnabled())
        self.click("room-limit", .1)
        self.click("advanced-sheet-submit")
        cfg = Preferences(self.root).abyss["refresh"]
        self.assertEqual((cfg["target"], cfg["settle_mode"], cfg["battle_strategy"]), (30, 1, "collapse"))
        self.assertEqual((cfg["quota"]["safe"], cfg["max_rooms"]), (7, 29))
        self.click("nav-classic")
        self.assertEqual(self.item("classic-target").property("value"), 40)
        self.pick("checkpoint", Qt.Key_End)
        self.assertFalse(self.item("run-button").isEnabled())
        self.pick("checkpoint", Qt.Key_Home)
        self.assertTrue(self.item("run-button").isEnabled())
        self.click("classic-target", .9)
        cfg = Preferences(self.root).abyss
        self.assertEqual((cfg["classic"]["start_floor"], cfg["classic"]["target"]), (1, 41))
        self.assertNotIn("start_floor", cfg["refresh"])
        self.assertEqual(cfg["refresh"]["target"], 30)
        self.factory.assert_not_called()

    def test_settings(self):
        self.click("nav-settings")
        self.click("add-service")
        for k, value in [("name", "demo"), ("url", "https://example.invalid/v1"), ("key", "mock-key")]:
            self.item("service-" + k).setProperty("text", value)
        with patch.object(modelstore, "discover_models", return_value=["test"]) as fetch:
            self.click("discover-models")
            self.until(lambda: self.item("service-model").property("text") == "test")
            fetch.assert_called_once_with("https://example.invalid/v1", "mock-key")
        self.click("service-sheet-submit")
        self.click("pin-demo")
        self.assertEqual(self.store.active(), "demo")
        self.assertNotIn("mock-key", str(self.desk.services))
        self.click("edit-demo")
        self.assertEqual(self.item("service-key").property("text"), "")
        self.item("service-model").setProperty("text", "updated")
        self.click("service-sheet-submit")
        self.assertEqual(self.store.key("demo"), "mock-key")
        self.assertEqual(self.store.get("demo")["model"], "updated")
        self.click("nav-refresh")
        self.click("advanced")
        self.pick("provider", Qt.Key_Down)
        self.click("rescue")
        self.click("advanced-sheet-submit")
        self.assertTrue(self.prefs.abyss["refresh"]["allow_rescue"])
        self.assertTrue(self.desk.updateService("remove", {"name": "demo"}))
        self.click("advanced")
        self.pick("provider", Qt.Key_Home)
        self.click("advanced-sheet-submit")
        self.assertFalse(self.prefs.abyss["refresh"]["allow_rescue"])
        self.click("nav-settings")
        self.click("remove-demo")
        self.click("remove-sheet-submit")
        self.assertNotIn("demo", self.store.names())
        self.click("settings-tab-1")
        usage.record(scene="abyss_event", provider="mock", model="mock", ok=True, total_tokens=125)
        self.click("period-2")
        self.assertEqual(self.desk.totals(0)["total"]["total_tokens"], 125)
        for i in (1, 2, 3, 0):
            self.click(f"usage-tab-{i}")
        self.factory.assert_not_called()

    def test_abyss_live(self):
        entered = threading.Event()

        def play(device, ledger, *, log, **kw):
            log("等待紫盾")
            entered.set()
            for _ in range(320):
                time.sleep(.015)
                kw["battle_strategy"]()
            self.fail("没有停止运行中的战斗")

        self.factory.return_value.screenshot.return_value = np.zeros((90, 160, 3), np.uint8)
        for key in ("refresh", "classic"):
            ledger = AbyssMode(key).planner.AbyssLedger(10, 45, 1, 334, buffs={"safe": 6})
            entered.clear()
            with patch.object(abyss, "prepare_run", return_value=ledger), \
                    patch.object(abyss, "run_to_floor", side_effect=play):
                self.click("nav-" + key)
                self.click("run-button")
                self.until(entered.is_set)
                self.desk.capture()
                self.until(lambda: bool(self.desk.preview))
                self.assertTrue(self.item("preview").property("source").toString().startswith("image://game/"))
                self.assertEqual(self.desk.run["ledger"]["floor"], 10)
                meter = self.item("run-meter")
                self.assertEqual(meter.property("step"), 10)
                self.assertEqual(meter.property("position"), 10)
                self.assertEqual(meter.property("goal"), self.prefs.abyss[key]["target"])
                self.assertFalse(self.item("label-" + key).property("truncated"))
                self.assertRegex(self.item("heading-subtitle").property("text"), r"已运行 \d+:\d\d")
                old_id = self.desk.run["id"]
                self.pick("live-strategy", Qt.Key_Down)
                self.assertEqual(self.engine.status()["strategy"], "collapse")
                self.click("details")
                self.assertIn("等待紫盾", self.desk.logs(old_id))
                self.key(Qt.Key_Escape)
                self.click("nav-daily")
                previous = self.factory.return_value.screenshot.call_count
                self.desk.capture()
                self.settle()
                self.assertEqual(self.factory.return_value.screenshot.call_count, previous)
                self.click("run-button")
                self.assertEqual(self.window.property("pageKey"), key)
                self.click("run-button")
                self.until(lambda: not self.desk.run["running"])
                self.assertEqual(self.desk.records[0]["status"], "stopped")
                self.desk._show_image(old_id, QImage(10, 10, QImage.Format_RGB32))
                self.assertEqual(self.desk.preview, "")
        self.click("nav-history")
        self.click("record-1")
        self.key(Qt.Key_Escape)
        self.assertEqual(len(RunEngine(self.prefs).history()), 2)

    def test_external_daily_and_close(self):
        def progress(ids, *, stop_event, event_cb, **kwargs):
            event_cb({"type": "start", "task": ids[0]})
            stop_event.wait(5)
            return [{"task": ids[0], "status": "incomplete"}]

        with patch.object(runner, "run_selected", side_effect=progress):
            EngineCommands(self.engine, self.desk.requestQuit.emit).run({"all": True})
            self.settle()
            self.item("live")
            self.assertEqual(self.item("run-meter").property("step"), 1)
            self.assertEqual(self.item("run-meter").property("goal"), len(IDS))
            self.window.close()
            self.settle()
            self.assertTrue(self.window.isVisible())
            self.key(Qt.Key_Escape)
            self.assertTrue(self.engine.status()["running"])
            self.window.close()
            self.settle()
            self.click("confirm-exit-submit")
            self.until(lambda: not self.window.isVisible())
            self.assertFalse(self.engine.status()["running"])

    def test_manual_target_entry_and_remembered_empty_selection(self):
        self.click("select-all")
        self.click("nav-classic")
        self.click("classic-target")
        QTest.keyClick(self.window, Qt.Key_A, Qt.ControlModifier)
        for key in (Qt.Key_1, Qt.Key_5, Qt.Key_0, Qt.Key_Return):
            self.key(key)
        self.assertEqual(Preferences(self.root).abyss["classic"]["target"], 150)
        self.click("nav-daily")
        self.assertFalse(self.item("run-button").isEnabled())
        self.factory.assert_not_called()

    def test_bridge_offline(self):
        self.factory.side_effect = RuntimeError("模拟桥未连接")
        self.click("run-button")
        self.until(lambda: not self.desk.run["running"])
        self.assertEqual(self.desk.records[0]["status"], "failed")
        self.assertIn("模拟桥未连接", self.desk.logs(""))
        self.assertTrue(self.item("run-button").isEnabled())


if __name__ == "__main__":
    unittest.main()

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

from dotabyss_agent import abyss, gui, modelstore, releases, runner, telemetry, usage
from abyss_refresh_test import map_frame
from dotabyss_agent.abyss_ui import read_map
from dotabyss_agent.abyss_modes import AbyssMode
from dotabyss_agent.battle_plans import CRYSTALS, Condition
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

    def scroll_to(self, name):
        view = self.item("abyss-scroll")
        obj = self.item(name)
        y = obj.mapToItem(view, obj.boundingRect().center()).y() + view.property("contentY")
        view.setProperty("contentY", max(0, min(y - view.height()/2, view.property("contentHeight")-view.height())))
        self.settle()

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

    def test_home_resources_history_and_remaining_selection(self):
        self.desk._connection(123, dict(scene="Home", level=60, stamina=87, maxStamina=412))
        self.assertEqual(self.item("home-level").property("text"), "Lv. 60")
        self.assertEqual(self.item("home-stamina").property("amount"), "87 / 412")
        self.desk._connection(0)
        self.assertEqual(self.item("home-stamina").property("amount"), "—")
        self.desk._records = [dict(owner="daily", id="y", title="清日常", duration=19,
                                   started=self.desk._today.isoformat() + " 00:05:10",
                                   detail="完成", status="done",
                                   results=[dict(task=t, status="done", detail="完成") for t in IDS[:2]])]
        self.desk.historyChanged.emit()
        self.settle()
        self.assertEqual(self.item("today-meter").property("position"), 2)
        self.click("pending-tasks")
        self.assertEqual(self.prefs.daily["checked"], IDS[2:])
        self.click("day-0")
        self.assertEqual(self.item("day-detail").property("text"), "运行记录")
        self.click("day-6")
        self.assertEqual(self.item("day-detail").property("text"), "最近日志")
        self.factory.assert_not_called()

    def test_monitor_fold_decisions_and_items(self):
        ledger = AbyssMode.REFRESH.planner.AbyssLedger(10, 15, 1, 334, buffs={"safe": 6})
        entered = threading.Event()

        def play(device, led, **kw):
            for index in (10, 11):
                telemetry.publish("map", data=read_map(map_frame(10)), floor=10)
                decision = dict(name="稳健通关", floor=index+1, reason="仅有一条路",
                                rows=[dict(route=["battle","boss"],complete=False,score=6)])
                telemetry.publish("plan", id=112, route=("battle",), decision=decision)
                telemetry.publish("entered", id=112, floor=index+1, kind="battle", coins=334, keys=1)
                telemetry.publish("items", source="battle", floor=index,
                                  entries=[dict(name="谜之袋(单手剑)", tier="红", count=1, mark="", bag=True, sent=False)])
            entered.set()
            while True:
                kw["battle_strategy"]()
                time.sleep(.01)

        with patch.object(abyss, "prepare_run", return_value=ledger), patch.object(abyss, "run_to_floor", side_effect=play):
            self.click("nav-abyss")
            self.click("run-button")
            self.until(entered.is_set)
            self.until(lambda: bool(self.desk.run.get("view", {}).get("items")))
            self.pick("live-route", Qt.Key_End)
            self.assertEqual(self.desk.run["routeOverride"], "elite")
            self.scroll_to("route-decisions")
            self.click("route-decisions")
            self.pick("decision-floor", Qt.Key_Home)
            self.assertEqual(self.item("decision-floor").property("currentIndex"), 0)
            self.key(Qt.Key_Escape)
            self.scroll_to("harvest-红")
            self.click("harvest-红")
            self.assertEqual(self.item("harvest-list").property("count"), 2)
            self.key(Qt.Key_Escape)
            self.click("harvest-紫")
            self.assertEqual(self.item("harvest-list").property("count"), 0)
            self.key(Qt.Key_Escape)
            self.scroll_to("harvest-open")
            self.click("harvest-open")
            self.assertEqual(self.item("harvest-list").property("count"), 2)
            self.click("harvest-view-1")
            self.assertEqual(self.item("harvest-list").property("count"), 1)
            self.click("harvest-view-0")
            self.assertEqual(self.item("harvest-list").property("count"), 2)
            self.key(Qt.Key_Escape)
            self.scroll_to("fold-harvest")
            self.click("fold-harvest")
            self.assertTrue(self.desk.collapsed("harvest"))
            self.click("abyss-tab-0")
            self.assertFalse(self.item("difficulty").isEnabled())
            self.click("abyss-tab-1")
            self.scroll_to("fold-harvest")
            self.click("fold-harvest")
            self.assertFalse(self.desk.collapsed("harvest"))
            self.click("run-button")
            self.until(lambda: not self.desk.run["running"])
        self.assertEqual(self.desk.earnings(0,1,0,"")["partial"],1)
        self.click("nav-history")
        self.click("history-tab-1")
        self.pick("earn-route", Qt.Key_End)
        self.assertEqual(self.item("earn-route").property("currentIndex"),1)

    def test_route_editor_schedule_and_income(self):
        self.click("nav-abyss")
        self.scroll_to("route-split")
        self.click("route-split")
        self.scroll_to("route-choice-2")
        self.pick("route-choice-2", Qt.Key_End)
        self.assertEqual(self.prefs.routes.schedule["1"]["ids"], ["safe", "safe", "elite"])
        self.click("route-edit-1")
        self.item("route-name").setProperty("text", "难度一均衡")
        self.click("elite-mode-1")
        self.click("weight-elite", .91)
        self.click("route-editor-submit")
        plans = Preferences(self.root).routes
        self.assertEqual(len(plans.rows), 4)
        self.assertEqual(plans.snapshot(1)[1]["name"], "难度一均衡")
        self.assertEqual(plans.snapshot(1)[1]["mode"], "score")
        self.assertEqual(plans.snapshot(1)[1]["weights"]["elite"], 1)
        self.assertEqual(plans.snapshot(2)[1]["id"], "safe")
        self.scroll_to("difficulty")
        self.pick("difficulty", Qt.Key_Down)
        self.assertEqual(self.item("route-choice-0").property("currentIndex"), 0)
        self.click("nav-strategies")
        self.click("strategy-tab-1")
        self.click("route-plan-3")
        self.click("new-strategy")
        self.click("route-editor-submit")
        self.assertEqual(len(self.prefs.routes.rows), 5)
        self.click("nav-history")
        self.click("history-tab-1")
        self.pick("earn-difficulty", Qt.Key_End)
        self.assertEqual(self.item("earn-difficulty").property("currentIndex"), 2)

    def test_one_abyss_entry_and_passive_map(self):
        self.click("nav-abyss")
        self.click("plan-stop-3")
        self.assertEqual(self.prefs.abyss["refresh"]["target"], 30)
        self.assertEqual(self.item("planned-tickets").property("value"), "3 张")
        self.desk.save("refresh", {"max_rooms": 15})
        self.settle()
        self.assertEqual(self.item("planned-tickets").property("value"), "2 张")
        self.assertIn("提前停止", self.item("route-hint").property("text"))
        self.click("version-classic")
        self.desk._connection(123, dict(scene="NetherTop", version="classic", tickets=45))
        self.desk.save("classic", {"start_floor": 40, "target": 40})
        self.settle()
        self.assertFalse(self.item("run-button").isEnabled())
        self.click("nav-daily")
        self.click("nav-abyss")
        self.assertEqual(self.window.property("pageKey"), "classic")
        nodes = telemetry.map_nodes(read_map(map_frame(10)), 10)
        self.desk._connection(123, dict(scene="Nether", version="refresh", floor=10,
                                       chart=dict(start=11, nodes=nodes, visited=[], plan=[])))
        self.settle()
        self.assertTrue(self.item("plan-stop-0"))
        self.click("version-refresh")
        self.assertTrue(self.item("room-112"))
        self.assertEqual(self.item("run-meter").property("position"), 10)
        self.assertFalse(any(x.isVisible() and x.objectName() == "nav-classic" for x in items(self.window.contentItem())))
        self.factory.assert_not_called()

    def test_art_and_compact_layout(self):
        self.assertEqual(self.window.title(), "MaaDotAbyss")
        brand = next(item for item in items(self.window.contentItem())
                     if item.property("text") == self.window.title())
        # 图片来自本地，所有勾选行和策略在最小窗口都无需滚动。
        atlas = self.item("alicia-scenes")
        self.assertGreater(atlas.property("sourceSize").width(), 0)
        self.assertEqual(atlas.property("band"), 0)
        for width, height in ((930, 600), (1120, 730), (1460, 900)):
            self.window.resize(width, height)
            self.settle()
            self.assertFalse(brand.property("truncated"))
            rail = self.item("nav-daily").parentItem().parentItem()
            self.assertTrue(rail.boundingRect().contains(brand.mapRectToItem(rail, brand.boundingRect())))
            bottom = 0
            for key in IDS:
                row = self.item("task-" + key)
                self.assertTrue(self.item("task-icon-" + key).property("ready"), key)
                rect = row.mapRectToScene(row.boundingRect())
                self.assertGreaterEqual(rect.top(), bottom)
                self.assertLessEqual(rect.bottom(), height)
                self.assertGreaterEqual(rect.height(), 39)
                bottom = rect.bottom()
            for key in ("daily", "abyss", "history", "settings"):
                self.assertFalse(self.item("label-" + key).property("truncated"), key)
        for control, band in (("nav-abyss", 1), ("version-classic", 1), ("nav-daily", 0),
                              ("nav-history", 2), ("connection", 3)):
            self.click(control)
            self.assertIs(self.item("alicia-scenes"), atlas)
            self.assertEqual(atlas.property("band"), band)
        self.assertEqual(self.window.property("pageKey"), "settings")
        self.click("model-settings")
        self.click("settings-tab-1")
        self.click("connection")
        self.item("check-update")
        self.factory.assert_not_called()

    def test_color_icons(self):
        names = IDS + [
            "peak", "collapse", "portal", "codes", "settings", "daily", "refresh", "classic",
            "stamina", "gem", "coin", "ticket", "key", "erosion", "fallen", "heal",
            "map", "elite", "event", "shop", "history", "resume", "screen", "server",
        ]
        icon = self.item("task-icon-" + IDS[0])
        for cell, name in enumerate(names):
            icon.setProperty("name", name)
            self.assertTrue(icon.property("ready"), name)
            self.assertEqual(icon.property("cell"), cell, name)

    def check_motions(self, working):
        mascot = self.item("mascot")
        self.until(lambda: mascot.property("animating"))
        self.assertEqual(mascot.property("working"), working)
        sheets = [mascot.property("sheet")]
        for _ in range(7):
            self.click("mascot")
            sheets.append(mascot.property("sheet"))
        self.assertEqual(set(sheets[:4]), set(range(4)))
        self.assertEqual(set(sheets[4:]), set(range(4)))
        self.assertNotEqual(sheets[3], sheets[4])

    def test_mascot(self):
        self.check_motions(False)
        mascot = self.item("mascot")
        sheet = mascot.property("sheet")
        self.click("nav-history")
        self.assertIs(self.item("mascot"), mascot)
        self.assertEqual(mascot.property("sheet"), sheet)
        # 用真实帧表推进至下一套，避免测试等待整轮动画。
        for _ in range(100):
            mascot.advance()
            if mascot.property("sheet") != sheet:
                break
        self.assertNotEqual(mascot.property("sheet"), sheet)
        self.window.hide()
        self.assertFalse(mascot.property("animating"))
        self.window.show()
        self.until(lambda: mascot.property("animating"))
        self.factory.assert_not_called()

    def test_boss_floor_route(self):
        self.click("nav-abyss")
        for i in (0, 2, 1):
            self.click(f"target-{i}")
            self.assertEqual(Preferences(self.root).abyss["refresh"]["target"], (i + 1) * 10)
            self.assertTrue(self.item(f"target-{i}").property("current"))
        self.factory.assert_not_called()

    def test_abyss_parameters_and_cancel(self):
        self.click("nav-abyss")
        self.assertEqual(self.item("difficulty").property("currentIndex"), 0)
        self.pick("difficulty", Qt.Key_Down)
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
        self.assertEqual(cfg["difficulty"], 2)
        self.assertEqual((cfg["target"], cfg["settle_mode"], cfg["battle_strategy"]), (30, 1, "collapse"))
        self.assertEqual((cfg["quota"]["safe"], cfg["max_rooms"]), (7, 29))
        self.click("version-classic")
        self.assertEqual(self.item("classic-target").property("value"), 40)
        self.assertNotIn("difficulty", self.prefs.abyss["classic"])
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

    def test_update(self):
        self.click("nav-settings")
        self.assertEqual(self.item("about-title").property("text"), "MaaDotAbyss")
        updater = self.desk.updater
        self.click("auto-update")
        self.assertFalse(updater.state["auto"])
        with patch.object(releases, "latest") as latest:
            updater.startup()
            latest.assert_not_called()
            latest.return_value = releases.Release("v99.0.0", "测试更新日志", "GitHub", 100, "a"*64)
            self.click("check-update")
            self.until(lambda: updater.state["phase"] == "available")
            self.assertEqual(self.item("update-notes").property("text"), "测试更新日志")
            self.key(Qt.Key_Escape)
            self.click("show-update")
            with patch.object(releases, "download", return_value=self.root / "demo.zip") as download:
                self.click("update-sheet-submit")
                self.until(lambda: updater.state["phase"] == "saved")
                download.assert_called_once()
            self.key(Qt.Key_Escape)
            self.click("auto-update")
            self.assertTrue(updater.state["auto"])

    def test_startup_update_waits_for_task(self):
        self.click("nav-settings")
        self.desk._run = dict(running=True, owner="daily", id="test", ids=IDS, logs=[], results=[])
        self.desk.runChanged.emit()
        updater = self.desk.updater
        release = releases.Release("v99.0.0", "更新日志", "gh-proxy.com", 100, "a"*64)
        with patch.object(releases, "latest", return_value=release) as latest:
            updater.startup()
            self.until(lambda: updater.state["phase"] == "available")
            latest.assert_called_once()
        self.assertTrue(self.window.property("pendingUpdate"))
        self.desk._run = {}
        self.desk.runChanged.emit()
        self.settle()
        self.item("update-notes")
        self.assertFalse(self.window.property("pendingUpdate"))

    def test_settings(self):
        self.click("nav-settings")
        self.click("model-settings")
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
        self.click("nav-abyss")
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
        self.click("model-settings")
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

    def open_rotation(self):
        key = self.desk.saveStrategy(dict(
            name="自定义轮换", gems=dict(assist="heal", back="collapse", front="power"),
            priority=[dict(slot="assist", trigger="lowest", threshold=50, reserve=True),
                      dict(slot="front", price="cut", amount=3, advance=True)],
            rotation=[dict(slot="front"), dict(slot="back", members=3), dict(slot="back", members=3)]))
        self.click("nav-strategies")
        self.assertEqual(self.item("strategy-name").property("text"), "崩坏连打")
        self.click("strategy-2")
        self.assertEqual(self.prefs.plans[key].label, "自定义轮换")
        return key

    def test_strategy_editor_and_task_selections(self):
        key = self.open_rotation()
        self.click("gem-back")
        self.click("choose-void")
        self.click("choose-gem-submit")
        self.assertEqual(self.prefs.plans[key].crystal("back").name, "虚空")
        self.click("edit-rule-1")
        self.pick("condition-kind-0", Qt.Key_Down)
        self.click("condition-value-0", .91)
        self.click("condition-value-0", .91)
        self.click("rule-advance")
        self.click("edit-action-submit")
        discount = self.prefs.plans[key].priority[1]
        self.assertEqual(discount.groups, ((Condition("max", 2),),))
        self.assertFalse(discount.advance)
        self.click("up-rule-1")
        self.assertEqual(self.prefs.plans[key].priority[0], discount)
        self.click("enabled-rule-0")
        self.assertFalse(self.prefs.plans[key].priority[0].enabled)
        self.click("edit-step-2")
        self.click("rule-order", .09)
        self.click("rule-order", .09)
        self.click("edit-action-submit")
        self.assertEqual([r.slot for r in self.prefs.plans[key].rotation], ["back", "front", "back"])
        self.click("edit-step-1")
        self.click("remove-action")
        self.click("add-rotation")
        self.pick("rule-slot", Qt.Key_Down)
        self.click("edit-action-submit")
        self.assertEqual([r.slot for r in self.prefs.plans[key].rotation], ["back", "back", "front"])
        self.click("add-priority")
        self.click("add-condition")
        self.click("rule-reserve")
        self.click("edit-action-submit")
        rule = self.prefs.plans[key].priority[-1]
        self.assertEqual(rule.groups, ((Condition("lowest", 50, "le"),),))
        self.assertTrue(rule.reserve)
        self.click("edit-rule-2")
        self.click("remove-action")
        self.click("copy-strategy")
        self.click("name-strategy-submit")
        self.assertEqual(len(self.prefs.plans), 2)
        self.click("remove-strategy")
        self.click("delete-strategy-submit")
        self.assertEqual(list(self.prefs.plans), [key])
        self.click("nav-daily")
        self.pick("daily-strategy", Qt.Key_Down)
        self.click("nav-abyss")
        self.pick("battle-strategy", Qt.Key_End)
        self.click("version-classic")
        self.pick("battle-strategy", Qt.Key_End)
        self.click("nav-strategies")
        self.click("strategy-2")
        self.click("rename-strategy")
        self.item("strategy-field").setProperty("text", "刚力与虚空")
        self.click("name-strategy-submit")
        self.click("remove-strategy")
        self.assertFalse(self.item("delete-strategy-submit").isEnabled())
        self.key(Qt.Key_Escape)
        prefs = Preferences(self.root)
        self.assertEqual(prefs.strategy_uses(key), ["日常战斗", "刷新版深渊", "旧版深渊"])
        self.assertEqual(prefs.plans[key].label, "刚力与虚空")
        self.assertEqual(prefs.plans[key], self.prefs.plans[key])
        self.factory.assert_not_called()

    def test_strategy_trial_and_crystal_limits(self):
        key = self.open_rotation()
        self.click("trial-strategy")
        self.assertEqual(self.item("trial-title").property("text"), "前排 · 刚力")
        for _ in range(3):
            self.click("trial-front-costs", .08)
        self.assertIn("优先 2  ·  2 费", self.item("trial-detail").property("text"))
        self.click("trial-cast")
        self.assertEqual(self.item("trial-mana").property("value"), 8)
        self.assertIn("轮换 2", self.item("trial-detail").property("text"))
        self.click("trial-cast")
        self.assertIn("轮换 3", self.item("trial-detail").property("text"))
        self.click("trial-tick")
        self.assertEqual(self.item("trial-remaining").property("value"), 175)
        self.click("trial-reset")
        self.assertEqual(self.item("trial-mana").property("value"), 10)
        self.click("trial-close")
        self.click("gem-back")
        self.click("choose-defense")
        self.click("choose-gem-submit")
        self.assertEqual([s.members for s in self.prefs.plans[key].rotation], [1, 2, 2])
        self.click("new-strategy")
        self.pick("strategy-template", Qt.Key_Down)
        self.click("name-strategy-submit")
        self.assertEqual(self.item("strategy-name").property("text"), "单招起步")
        self.factory.assert_not_called()

    def test_crystal_picker_uses_the_eleven_local_images(self):
        self.click("nav-strategies")
        self.click("new-strategy")
        self.assertEqual(self.item("strategy-template").property("count"), 2)
        self.assertEqual(self.item("strategy-field").property("text"), "条件优先")
        self.click("name-strategy-submit")
        for slot in ("assist", "back", "front"):
            self.click("gem-" + slot)
            for key, gem in CRYSTALS.items():
                if gem.slot == slot:
                    icon = self.item("crystal-icon-" + key)
                    self.assertEqual(icon.property("gemId"), key)
                    self.assertTrue(icon.property("ready"))
                    source = icon.childItems()[0].property("source")
                    path = gui.QML / source.path() if source.isRelative() else Path(source.toLocalFile())
                    self.assertEqual(path.resolve(), gui.QML.parent / "assets" / "crystals" / (key + ".png"))
            self.key(Qt.Key_Escape)
        self.factory.assert_not_called()

    def test_condition_groups_survive_edit_delete_reopen_and_trial(self):
        self.click("nav-strategies")
        self.click("new-strategy")
        self.click("name-strategy-submit")
        key = next(iter(self.prefs.plans))
        self.click("edit-rule-0")
        self.click("add-condition")
        self.pick("condition-op-1", Qt.Key_Down)
        self.click("condition-value-1", .91)
        self.click("add-alternative")
        self.click("add-condition")
        self.assertIn("或", self.item("condition-preview").property("text"))
        self.click("edit-action-submit")
        grouped = ((Condition("fallen", 1, "ge"), Condition("lowest", 51, "ge")),
                   (Condition("average", 70, "le"), Condition("shield")))
        self.assertEqual(Preferences(self.root).plans[key].priority[0].groups, grouped)
        self.assertIn("且", self.item("rule-summary-0").property("text"))
        self.click("edit-rule-0")
        self.click("remove-condition-2")
        self.assertEqual(self.item("condition-join-2").property("text"), "或")
        self.click("condition-join-2")
        self.assertEqual(self.item("condition-join-2").property("text"), "且")
        self.key(Qt.Key_Escape)
        self.assertEqual(self.prefs.plans[key].priority[0].groups, grouped)
        self.click("edit-rule-0")
        self.click("remove-condition-2")
        self.click("edit-action-submit")
        self.assertEqual(self.prefs.plans[key].priority[0].groups, (grouped[0], (Condition("shield"),)))
        self.click("trial-strategy")
        self.assertEqual(self.item("trial-title").property("text"), "后排 · 崩坏")
        self.click("trial-fallen", .91)
        self.assertEqual(self.item("trial-title").property("text"), "支援 · 复活")
        self.click("trial-reset")
        self.pick("trial-phase", Qt.Key_End)
        self.assertEqual(self.item("trial-title").property("text"), "支援 · 复活")
        self.click("trial-close")
        self.factory.assert_not_called()

    def test_changing_crystal_clamps_every_condition_group(self):
        key = self.desk.saveStrategy(dict(
            name="前排组合", gems=dict(assist="heal", back="void", front="power"),
            priority=[dict(slot="front", members=5,
                           groups=[[dict(kind="cut", value=4), dict(kind="members", op="ge", value=5)],
                                   [dict(kind="max", value=5), dict(kind="last", op="le", value=100)]])],
            rotation=[]))
        self.click("nav-strategies")
        self.click("strategy-2")
        self.click("gem-front")
        self.click("choose-smash")
        self.click("choose-gem-submit")
        rule = self.prefs.plans[key].priority[0]
        self.assertEqual(rule.members, 2)
        self.assertEqual(rule.groups, ((Condition("cut", 3), Condition("members", 2, "ge")),
                                       (Condition("max", 3), Condition("last", 100, "le"))))
        self.click("edit-rule-0")
        self.assertEqual(self.item("condition-value-1").property("value"), 2)
        for _ in range(4):
            self.click("remove-condition-0")
        self.click("edit-action-submit")
        self.assertEqual(Preferences(self.root).plans[key].priority[0].groups, ())
        self.factory.assert_not_called()

    def test_insert_condition_in_earlier_group_and_show_conflict(self):
        self.click("nav-strategies")
        self.click("new-strategy")
        self.click("strategy-template")
        # 展开菜单后跨过弹窗入场动画，焦点应继续留在模板选择中。
        QTest.qWait(130)
        self.key(Qt.Key_End)
        self.key(Qt.Key_Return)
        self.assertEqual(self.item("strategy-field").property("text"), "单招起步")
        self.click("name-strategy-submit")
        self.click("edit-rule-0")
        self.click("quick-shield")
        self.click("add-alternative")
        self.click("insert-condition-0")
        self.assertEqual(self.item("condition-join-1").property("text"), "且")
        self.assertEqual(self.item("condition-join-2").property("text"), "或")
        self.click("condition-kind-1")
        self.key(Qt.Key_Home)
        for _ in range(4):
            self.key(Qt.Key_Down)
        self.key(Qt.Key_Return)
        self.assertIn("不会同时出现", self.item("condition-hint").property("text"))
        self.pick("condition-kind-1", Qt.Key_Down)
        self.assertNotIn("不会同时出现", self.item("condition-hint").property("text"))
        self.click("edit-action-submit")
        rule = next(iter(self.prefs.plans.values())).priority[0]
        self.assertEqual(rule.groups, ((Condition("shield"), Condition("last", 10, "le")),
                                       (Condition("lowest", 50, "le"),)))
        self.factory.assert_not_called()

    def test_assign_strategy_and_use_in_live_battle(self):
        self.click("nav-strategies")
        self.click("new-strategy")
        self.click("name-strategy-submit")
        self.click("assign-strategy")
        key = next(iter(self.prefs.plans))
        for target in ["daily", "refresh", "classic"]:
            self.click("apply-" + target)
            self.assertFalse(self.item("apply-" + target).isEnabled())
        self.click("assign-close")
        self.assertEqual(len(self.prefs.strategy_uses(key)), 3)
        self.factory.assert_not_called()
        ledger = AbyssMode.REFRESH.planner.AbyssLedger(8, 20, 1, 180)
        started = threading.Event()
        changed = threading.Event()

        def run(device, led, **kw):
            self.assertEqual(kw["battle_strategy"](), self.prefs.plans[key])
            telemetry.publish("battle_start")
            telemetry.publish("battle", active=True, mana=3, casts=7, auto=False, custom=True,
                              strategyLabel="条件优先", planStatus="轮换 2/3",
                              slotCasts={"assist": 1, "back": 4, "front": 2})
            started.set()
            for _ in range(320):
                time.sleep(.015)
                if kw["battle_strategy"]().value == "collapse":
                    changed.set()
            self.fail("没有停止运行中的战斗")

        with patch.object(abyss, "prepare_run", return_value=ledger), \
                patch.object(abyss, "run_to_floor", side_effect=run):
            self.click("nav-abyss")
            self.assertEqual(self.item("battle-strategy").property("displayText"), "条件优先")
            self.click("run-button")
            self.until(started.is_set)
            self.until(lambda: self.desk.run["view"].get("battle", {}).get("custom"))
            self.assertEqual(self.item("battle-status").property("text"), "轮换 2/3")
            self.assertEqual(self.item("casts-assist").property("text"), "支援 1 次")
            self.assertEqual(self.item("casts-back").property("text"), "后排 4 次")
            self.assertEqual(self.item("casts-front").property("text"), "前排 2 次")
            self.click("nav-strategies")
            self.assertFalse(self.item("rename-strategy").isEnabled())
            self.click("nav-abyss")
            self.pick("live-strategy", Qt.Key_Up)
            self.until(changed.is_set)
            self.assertEqual(self.engine.status()["strategy"], "collapse")
            self.click("run-button")
            self.until(lambda: not self.engine.status()["running"])

    def test_abyss_live(self):
        entered = threading.Event()

        def play(device, ledger, *, log, **kw):
            for floor in (0, 10):
                telemetry.publish("map", data=read_map(map_frame(floor)), floor=floor)
            telemetry.publish("battle_start")
            telemetry.publish("battle", active=True, mana=7, casts=4, members=3, shield=True,
                              frontCasts=2, auto=False)
            telemetry.publish("purchase", floor=10, name="装备袋", price=100)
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
            self.factory.return_value.screenshot.reset_mock()
            with patch.object(abyss, "prepare_run", return_value=ledger), \
                    patch.object(abyss, "run_to_floor", side_effect=play):
                self.click("nav-abyss" if key == "refresh" else "version-classic" if key == "classic" else "nav-daily")
                self.click("run-button")
                self.until(entered.is_set)
                self.until(lambda: self.desk.run["view"].get("battle", {}).get("active"))
                self.assertTrue(self.item("mascot").property("working"))
                self.assertEqual(self.item("battle-status").property("text"), "紫盾中")
                self.assertEqual(self.item("front-casts").property("text"), "前排 2 次")
                self.assertEqual(self.item("mana-value").property("text"), "能量  7 / 10")
                self.item("room-112")
                self.click("previous-map")
                self.item("room-12")
                self.click("next-map")
                self.item("room-112")
                self.scroll_to("loot-open")
                self.click("loot-open")
                self.assertEqual(self.item("loot-rows").property("count"), 1)
                self.key(Qt.Key_Escape)
                self.desk.capture()
                self.factory.return_value.screenshot.assert_not_called()
                self.scroll_to("toggle-preview")
                self.click("toggle-preview")
                self.desk.capture()
                self.until(lambda: bool(self.desk.preview))
                self.assertTrue(self.item("preview").property("source").toString().startswith("image://game/"))
                self.click("expand-preview")
                self.key(Qt.Key_Escape)
                self.click("toggle-preview")
                self.assertFalse(self.desk.preview)
                self.assertEqual(self.desk.run["ledger"]["floor"], 10)
                meter = self.item("run-meter")
                self.assertEqual(meter.property("step"), 10)
                self.assertEqual(meter.property("position"), 10)
                self.assertEqual(meter.property("goal"), self.prefs.abyss[key]["target"])
                self.assertFalse(self.item("label-abyss").property("truncated"))
                self.assertRegex(self.item("heading-subtitle").property("text"), r"已运行 \d+:\d\d")
                old_id = self.desk.run["id"]
                self.pick("live-strategy", Qt.Key_Down)
                self.assertEqual(self.engine.status()["strategy"], "collapse")
                self.scroll_to("details")
                self.click("details")
                self.assertIn("等待紫盾", self.desk.logs(old_id))
                self.key(Qt.Key_Escape)
                self.click("nav-daily")
                self.assertTrue(self.item("mascot").property("working"))
                previous = self.factory.return_value.screenshot.call_count
                self.desk.capture()
                self.settle()
                self.assertEqual(self.factory.return_value.screenshot.call_count, previous)
                self.click("run-button")
                self.assertEqual(self.window.property("pageKey"), key)
                self.click("run-button")
                self.until(lambda: not self.desk.run["running"])
                self.assertFalse(self.item("mascot").property("working"))
                self.assertEqual(self.desk.records[0]["status"], "stopped")
                self.assertFalse(self.desk.records[0]["view"]["battle"]["active"])
                self.item("room-112")
                self.scroll_to("toggle-plan")
                self.click("toggle-plan")
                self.item("plan-stop-0")
                self.click("toggle-plan")
                self.item("room-112")
                self.desk._show_image(old_id, QImage(10, 10, QImage.Format_RGB32))
                self.assertEqual(self.desk.preview, "")
        self.click("nav-history")
        self.click("record-1")
        self.key(Qt.Key_Escape)
        self.assertEqual(len(RunEngine(self.prefs).history()), 2)
        self.assertEqual(RunEngine(self.prefs).history()[0]["view"]["charts"][-1]["start"], 11)

    def test_external_daily_and_close(self):
        def progress(ids, *, stop_event, event_cb, **kwargs):
            event_cb({"type": "start", "task": ids[0]})
            stop_event.wait(5)
            return [{"task": ids[0], "status": "incomplete"}]

        with patch.object(runner, "run_selected", side_effect=progress):
            EngineCommands(self.engine, self.desk.requestQuit.emit).run({"all": True})
            self.settle()
            self.item("live")
            self.check_motions(True)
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
        self.click("nav-abyss")
        self.click("version-classic")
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

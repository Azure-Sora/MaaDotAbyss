"""双深渊 GUI 离线测试，不打开游戏、不启动控制面、不写实际配置。"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotabyss_agent import abyss, gui
from dotabyss_agent.abyss_modes import AbyssMode


class ModesGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = gui.QApplication.instance() or gui.QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "abyss_params.json"
        for key, obj in [("ABYSS_PARAMS_PATH", self.path), ("ControlServer", Mock())]:
            ctx = patch.object(gui, key, obj)
            ctx.start()
            self.addCleanup(ctx.stop)

    def pages(self):
        self.state = gui.RunState()
        return tuple(gui.AbyssPage(self.state, mode=m) for m in (AbyssMode.REFRESH, AbyssMode.CLASSIC))

    def test_both_links_and_one_controller(self):
        w = gui.MainWindow()
        self.addCleanup(w.close)
        self.assertNotEqual(w.abyss.objectName(), w.abyss_classic.objectName())
        self.assertIn("紫盾", w.abyss.battle_strategy.toolTip())
        self.assertNotIn("紫盾", w.abyss_classic.battle_strategy.toolTip())
        w.switchTo(w.abyss)
        w.abyss.btn_other.click()
        self.assertIs(w.stackedWidget.currentWidget(), w.abyss_classic)
        w.abyss_classic.btn_other.click()
        self.assertIs(w.stackedWidget.currentWidget(), w.abyss)
        w.state.sig.providers_changed.emit()
        gui.ControlServer.assert_called_once()

    def test_legacy_classic_and_save_independent_settings(self):
        orig = json.dumps(dict(start_floor=90, target=150, carry_cap=47, max_rooms=99,
                               quota={"safe": 24, "rush": 23}))
        self.path.write_text(orig, encoding="utf8")
        new, old = self.pages()
        self.assertIsNone(new.start_floor)
        self.assertEqual((new._target_floor(), new.carry_cap.value()), (20, 10))
        self.assertEqual((old._start_floor(), old._target_floor(), old.carry_cap.value()), (90, 150, 47))
        self.assertEqual(old.quota_spins["rush"].value(), 23)
        new.target.setCurrentText("10")
        new.quota_spins["safe"].setValue(9)
        new.settle_mode.setCurrentIndex(1)
        new._save_params()
        old.start_floor.setCurrentIndex(0)
        old.target.setValue(120)
        old._save_params()
        new, old = self.pages()
        self.assertNotEqual(new.params_path, old.params_path)
        self.assertEqual((new._target_floor(), new._start_floor(), new.quota_spins["safe"].value()), (10, 1, 9))
        self.assertEqual((old._target_floor(), old._start_floor(), old.quota_spins["safe"].value()), (120, 1, 24))
        self.assertEqual((new.settle_mode.currentIndex(), old.settle_mode.currentIndex()), (1, 0))
        self.assertEqual(self.path.read_text(encoding="utf8"), orig)

    def test_refresh_config_does_not_override_classic(self):
        self.path.write_text(json.dumps(dict(target=30, carry_cap=10, quota={"rush": 6})), encoding="utf8")
        new, old = self.pages()
        self.assertEqual((new._target_floor(), new.quota_spins["rush"].value()), (30, 6))
        self.assertEqual((old._start_floor(), old._target_floor(), old.carry_cap.value()), (20, 40, 31))

    def test_battle_strategy_is_independent_and_live(self):
        new, old = self.pages()
        self.assertEqual((new.battle_strategy.currentText(), old.battle_strategy.currentText()),
                         ("自动战斗", "自动战斗"))
        self.assertIn("复活", new.battle_strategy.toolTip())
        self.assertNotIn("复活", old.battle_strategy.toolTip())
        self.assertNotIn("fallen", old.ledger_vals)
        for page in (new, old):
            self.assertIn("安全箱", page.log_box.placeholderText())
            self.assertIn("自动分解", page.btn_start.toolTip())
        self.state.current_ids = [new.mode.task_id]
        self.state.sig.running.emit(True)
        self.assertFalse(new.config_card.isEnabled())
        self.assertTrue(new.battle_strategy.isEnabled())
        new.battle_strategy.setCurrentText("崩坏连打")
        self.assertEqual(new._battle_choice.value, "collapse")
        self.assertEqual(old._battle_choice.value, "auto")
        new, old = self.pages()
        self.assertEqual(new.battle_strategy.currentText(), "崩坏连打")
        self.assertEqual(old.battle_strategy.currentText(), "自动战斗")
        self.assertEqual(new._battle_choice.value, "collapse")
        new.battle_strategy.setCurrentText("自动战斗")
        self.assertEqual(new._battle_choice.value, "auto")
        self.assertEqual(json.loads(new.params_path.read_text(encoding="utf8"))["battle_strategy"], "auto")

    def test_strategy_from_worker_tracks_live_change(self):
        page, _ = self.pages()
        self.state.current_ids = [page.mode.task_id]
        self.state.get_device = Mock()
        led = page.mode.planner.AbyssLedger(1, 0, 1, 50)

        def run(*args, battle_strategy, **kw):
            self.assertEqual(battle_strategy().value, "auto")
            page.battle_strategy.setCurrentText("崩坏连打")
            self.assertEqual(battle_strategy().value, "collapse")
            return {"status": "settled"}

        with patch.object(abyss, "prepare_run", return_value=led), \
                patch.object(abyss, "run_to_floor", side_effect=run) as call, \
                patch("dotabyss_agent.brain.Brain"), patch.object(gui.InfoBar, "success") as done:
            page._work(20, 1, {}, "fake", 30)
            call.assert_called_once()
            done.assert_called_once()

    def test_only_owner_can_stop_and_receive_snapshots(self):
        new, old = self.pages()
        for current, other in [(new, old), (old, new)]:
            self.state.stop_event.clear()
            self.state.current_ids = [current.mode.task_id]
            self.state.sig.running.emit(True)
            self.assertFalse(current.btn_start.isEnabled() or other.btn_start.isEnabled())
            self.assertFalse(current.config_card.isEnabled())
            self.assertTrue(current.btn_stop.isEnabled())
            self.assertFalse(other.btn_stop.isEnabled())
            other._stop()
            self.assertFalse(self.state.stop_event.is_set())
            current._stop()
            self.assertTrue(self.state.stop_event.is_set())
            self.state.sig.running.emit(False)
            self.assertTrue(current.btn_start.isEnabled() and other.btn_start.isEnabled())

    def test_worker_uses_page_mode_and_local_log(self):
        new, old = self.pages()
        device = Mock()
        self.state._device = device
        for current, other in [(old, new), (new, old)]:
            start = current._start_floor()
            target = current._target_floor()
            log_before = other.log_box.toPlainText()
            other_floor = other.ledger_vals["floor"].text()
            led = current.mode.planner.AbyssLedger(start, 5, 0, 135, buffs={"rush": 2})
            if not current.classic:
                led.fallen = 2
            with patch.object(abyss, "prepare_run", return_value=led) as prepare, \
                    patch.object(abyss, "run_to_floor", return_value={"status": "settled"}) as run, \
                    patch("dotabyss_agent.brain.Brain"), patch.object(gui.InfoBar, "success") as done:
                current._work(target, start, {}, "fake", 30)
                self.assertEqual(prepare.call_args.args[:4], (device, current.mode, start, target))
                self.assertIs(run.call_args.args[1], led)
                done.assert_called_once()
                self.assertEqual(done.call_args.kwargs["parent"], current)
            self.assertIn("settled", current.log_box.toPlainText())
            self.assertEqual(other.log_box.toPlainText(), log_before)
            self.assertEqual(other.ledger_vals["floor"].text(), other_floor)
            self.assertEqual(current.ledger_vals["floor"].text(), str(start))
            if not current.classic:
                self.assertEqual(current.ledger_vals["fallen"].text(), "2")
            self.assertEqual(current.ledger_vals["rush"].text(), "2" if current.classic else "2 / 2")


if __name__ == "__main__":
    unittest.main()

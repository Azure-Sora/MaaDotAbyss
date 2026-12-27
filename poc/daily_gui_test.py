"""离线验证日常页、CLI 和本地控制接口。只使用临时目录和模拟设备。"""
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotabyss_agent import cli, control, daily_page, gui, runner
from dotabyss_agent.abyss_battle import BattleStrategy


class DailyPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = gui.QApplication.instance() or gui.QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.settings = Path(folder.name) / "daily.json"
        settings = patch.object(daily_page, "SETTINGS", self.settings)
        settings.start()
        self.addCleanup(settings.stop)
        self.state = gui.RunState()
        self.state.get_bridge = Mock(return_value=object())
        self.page = daily_page.DailyPage(self.state)
        self.addCleanup(self.page.deleteLater)
        self.ctl = gui.GuiCtlAdapter(self.state, self.page, None)
        marshal = patch.object(gui, "call_in_gui", side_effect=lambda state, fn: fn())
        marshal.start()
        self.addCleanup(marshal.stop)

    def finish(self):
        self.state.worker.join(timeout=2)
        self.assertFalse(self.state.worker.is_alive())
        self.app.processEvents()
        self.assertFalse(self.page.busy)

    @staticmethod
    def run_ok(ids, **kwargs):
        for key in ids:
            kwargs["event_cb"]({"task": key, "type": "start"})
            kwargs["event_cb"]({"task": key, "type": "result", "status": "done"})

    def test_all_runs_in_order_without_providers(self):
        ids = [t.id for t in runner.TASKS]
        with patch.object(gui.store, "names", side_effect=AssertionError("不应读取模型")), \
                patch.object(runner, "run_selected", side_effect=self.run_ok) as run:
            self.page.btn_all.click()
            self.finish()
        self.assertEqual(run.call_args.args[0], ids)
        self.assertEqual(run.call_args.kwargs["strategy"], BattleStrategy.COLLAPSE)
        self.assertEqual([v["task"] for v in self.ctl.status({})["results"]], ids)
        self.assertEqual(self.page.completed, len(ids))
        self.assertFalse(self.page.btn_stop.isEnabled())

    def test_legacy_alias_strategy_and_settings(self):
        self.page.strategy.setCurrentIndex(1)
        self.page.checks["claim_gifts"].setChecked(True)
        other = daily_page.DailyPage(gui.RunState())
        self.addCleanup(other.deleteLater)
        self.assertEqual(other.checked(), ["claim_gifts"])
        self.assertEqual(other.selected_strategy(), BattleStrategy.AUTO)
        with patch.object(runner, "run_selected", side_effect=self.run_ok):
            params = {"task_ids": ["claim_missions", "claim_gifts_new", "claim_gifts"]}
            status = self.ctl.run(params)
            self.finish()
            self.assertEqual(status["started"], ["claim_gifts", "claim_missions"])
            self.assertEqual(status["strategy"], "auto")
            self.assertEqual(self.ctl.run(dict(params, strategy="collapse"))["strategy"], "collapse")
            self.finish()
            self.assertEqual(self.page.selected_strategy(), BattleStrategy.AUTO)
        self.assertEqual(len(self.ctl.status({})["results"]), 2)

    def test_stop_and_busy_do_not_launch_another_worker(self):
        triggered = Event()

        def pause(ids, **kw):
            triggered.set()
            kw["stop_event"].wait(1)
            kw["event_cb"]({"task": ids[0], "type": "result", "status": "incomplete"})

        self.page.checks["tavern"].setChecked(True)
        with patch.object(runner, "run_selected", side_effect=pause) as run:
            self.page.btn_sel.click()
            self.assertTrue(triggered.wait(1))
            self.assertEqual(self.ctl.status({})["mode"], "daily")
            with self.assertRaises(gui.CtlError):
                self.ctl.run({"all": True})
            self.page.btn_stop.click()
            self.finish()
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[0], ["tavern"])
            self.assertTrue(self.state.stop_event.is_set())
            self.assertEqual(self.page.status["tavern"].text(), "已停止")

    def test_unknown_ids_and_strategy_do_not_connect(self):
        for invalid in ({"task_ids": []}, {"task_ids": ["other"]},
                        {"task_ids": ["tavern"], "strategy": "whatever"}):
            with self.assertRaises(gui.CtlError):
                self.ctl.run(invalid)
        self.state.get_bridge.assert_not_called()

    def test_cli_finds_packaged_window_and_never_reissues_on_timeout(self):
        source = self.settings.parent / ".local" / "ctl.json"
        package = self.settings.parent / "dist" / ".local" / "ctl.json"
        package.parent.mkdir(parents=True)
        package.touch()
        seen = []

        def timeout(cmd, params):
            seen.append((control.CTL_FILE, cmd, params))
            return False, {"error": "no-engine (TimeoutError)"}

        with patch.object(control, "CTL_FILE", source), patch.object(control, "ctl_request", timeout), \
                patch.object(cli, "_standalone_run") as fallback, redirect_stdout(StringIO()), \
                patch.object(sys, "argv", ["cli", "ctl", "run", "claim_gifts_new"]):
            with self.assertRaises(SystemExit) as error:
                cli.main()
            self.assertEqual(error.exception.code, 1)
            self.assertEqual(seen, [(package, "run", {"task_ids": ["claim_gifts"]})])
            self.assertEqual(control.CTL_FILE, source)
            fallback.assert_not_called()

    def test_cli_strategy_and_failure_exit_code(self):
        with patch.object(cli, "run_selected", return_value=[{"status": "blocked"}]) as run, \
                redirect_stdout(StringIO()), \
                patch.object(sys, "argv", ["cli", "run-all", "--only", "adventure_intercept",
                                            "--strategy", "auto"]):
            with self.assertRaises(SystemExit) as error:
                cli.main()
            self.assertEqual(error.exception.code, 1)
            run.assert_called_once_with(["adventure_intercept"], strategy="auto")


if __name__ == "__main__":
    unittest.main()

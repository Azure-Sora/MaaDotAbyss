"""固定日常的共享调度和 CLI 附着，QML 交互另见 qml_test。"""
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

from dotabyss_agent import cli, control, runner
from dotabyss_agent.abyss_battle import BattleStrategy
from dotabyss_agent.engine import RunEngine
from dotabyss_agent.settings import Preferences


class DailyEngineTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.settings = Path(folder.name) / "daily.json"
        self.prefs = Preferences(self.settings.parent)
        self.factory = Mock(return_value=object())
        self.engine = RunEngine(self.prefs, self.factory)
        self.ctl = control.EngineCommands(self.engine, lambda: None)
        self.status = self.ctl.routes()["status"]

    def finish(self):
        self.engine.worker.join(timeout=2)
        self.assertFalse(self.engine.worker.is_alive())
        self.assertFalse(self.status({})["running"])

    @staticmethod
    def run_ok(ids, **kwargs):
        out = []
        for key in ids:
            kwargs["event_cb"]({"task": key, "type": "start"})
            item = {"task": key, "type": "result", "status": "done", "detail": "完成"}
            kwargs["event_cb"](item)
            out.append(item)
        return out

    def test_all_runs_in_order_without_providers(self):
        ids = [t.id for t in runner.TASKS]
        self.assertEqual(self.prefs.daily["checked"], ids)
        with patch("dotabyss_agent.engine.optional_brain", side_effect=AssertionError()), \
                patch.object(runner, "run_selected", side_effect=self.run_ok) as run:
            self.ctl.run({"all": True})
            self.finish()
        self.assertEqual(run.call_args.args[0], ids)
        self.assertEqual(run.call_args.kwargs["strategy"], BattleStrategy.COLLAPSE)
        self.assertEqual([v["task"] for v in self.status({})["results"]], ids)
        recovered = RunEngine(self.prefs).history()
        self.assertEqual(recovered[0]["status"], "done")
        self.assertEqual(len(recovered[0]["results"]), 8)

    def test_legacy_alias_strategy_and_settings(self):
        self.prefs.set_daily(["claim_gifts_new"], "auto")
        self.assertEqual(Preferences(self.settings.parent).daily["checked"], ["claim_gifts"])
        with patch.object(runner, "run_selected", side_effect=self.run_ok):
            params = {"task_ids": ["claim_missions", "claim_gifts_new", "claim_gifts"]}
            result = self.ctl.run(params)
            self.finish()
            self.assertEqual(result["started"], ["claim_gifts", "claim_missions"])
            self.assertEqual(result["strategy"], "auto")
            self.assertEqual(self.ctl.run(dict(params, strategy="collapse"))["strategy"], "collapse")
            self.finish()
            self.assertEqual(self.prefs.daily["strategy"], "auto")
        self.assertEqual(len(self.status({})["results"]), 2)
        self.prefs.set_daily([], "auto")
        self.assertEqual(Preferences(self.settings.parent).daily["checked"], [])

    def test_stop_and_busy_do_not_launch_another_worker(self):
        triggered = Event()

        def pause(ids, **kw):
            triggered.set()
            kw["stop_event"].wait(1)
            return [{"task": ids[0], "type": "result", "status": "incomplete"}]

        with patch.object(runner, "run_selected", side_effect=pause) as run:
            self.engine.start_daily(["tavern"])
            self.assertTrue(triggered.wait(1))
            self.assertEqual(self.status({})["mode"], "daily")
            with self.assertRaises(control.CtlError):
                self.ctl.run({"all": True})
            self.assertFalse(self.engine.stop("classic"))
            self.ctl.routes()["stop"]({})
            self.finish()
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[0], ["tavern"])
            self.assertEqual(self.engine.history()[0]["status"], "stopped")

    def test_unknown_ids_and_strategy_do_not_connect(self):
        for invalid in ({"task_ids": []}, {"task_ids": ["other"]},
                        {"task_ids": ["tavern"], "strategy": "whatever"}):
            with self.assertRaises(control.CtlError):
                self.ctl.run(invalid)
        self.factory.assert_not_called()

    def test_bridge_failure_and_fresh_device_next_time(self):
        self.factory.side_effect = [RuntimeError("离线"), object()]
        self.engine.start_daily(["tavern"])
        self.finish()
        self.assertEqual(self.status({})["results"][0]["detail"], "离线")
        with patch.object(runner, "run_selected", side_effect=self.run_ok):
            self.ctl.run({"task_ids": ["claim_missions"]})
            self.finish()
        self.assertEqual(self.factory.call_count, 2)
        self.assertEqual(self.engine.history()[0]["status"], "done")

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

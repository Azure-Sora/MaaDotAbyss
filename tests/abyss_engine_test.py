"""两版深渊在共享引擎中的配置、互斥和实时切换。"""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from dotabyss_agent import abyss
from dotabyss_agent.abyss_modes import AbyssMode
from dotabyss_agent.device_bridge import BridgeDevice
from dotabyss_agent.engine import Busy, RunEngine
from dotabyss_agent.settings import Preferences


class ModesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "abyss_params.json"
        self.factory = Mock()
        self.prefs = Preferences(self.root)
        self.engine = RunEngine(self.prefs, self.factory)

    def wait_done(self):
        self.engine.worker.join(3)
        self.assertFalse(self.engine.worker.is_alive())

    def test_old_classic_and_save_independent_settings(self):
        orig = json.dumps(dict(start_floor=90, target=150, carry_cap=47, max_rooms=99,
                               quota={"safe": 24, "rush": 23}))
        self.path.write_text(orig, encoding="utf8")
        prefs = Preferences(self.root)
        new, old = prefs.abyss["refresh"], prefs.abyss["classic"]
        self.assertNotIn("start_floor", new)
        self.assertEqual(new["difficulty"], 1)
        self.assertNotIn("difficulty", old)
        for key, value in (("classic", 2), ("refresh", True), ("refresh", 3)):
            with self.assertRaises(ValueError):
                prefs.set_abyss(key, dict(difficulty=value))
        self.assertEqual((new["target"], new["carry_cap"]), (20, 10))
        self.assertEqual((old["target"], old["start_floor"], old["carry_cap"]), (150, 90, 47))
        self.assertEqual(old["quota"]["rush"], 23)
        prefs.set_abyss("refresh", dict(target=10, quota=dict(new["quota"], safe=9), settle_mode=1))
        prefs.set_abyss("classic", dict(start_floor=1, target=120))
        data = Preferences(self.root).abyss
        new, old = data["refresh"], data["classic"]
        self.assertEqual((new["target"], new["quota"]["safe"], new["settle_mode"]), (10, 9, 1))
        self.assertEqual((old["target"], old["quota"]["safe"], old["settle_mode"]), (120, 24, 0))
        self.assertEqual(self.path.read_text(encoding="utf8"), orig)

    def test_refresh_config_does_not_override_classic(self):
        self.path.write_text(json.dumps(dict(target=30, carry_cap=10, quota={"rush": 6})), encoding="utf8")
        data = Preferences(self.root).abyss
        new, old = data["refresh"], data["classic"]
        self.assertEqual((new["target"], new["quota"]["rush"]), (30, 6))
        self.assertEqual((old["start_floor"], old["target"], old["carry_cap"]), (20, 40, 31))

    def test_bad_settings_cannot_trigger_input(self):
        with self.assertRaises(ValueError):
            self.prefs.set_abyss("refresh", dict(target=25))
        self.prefs.set_abyss("classic", dict(start_floor=80, target=40))
        with self.assertRaises(ValueError):
            self.engine.start_abyss("classic")
        self.factory.assert_not_called()

    def test_two_ledgers_and_live_strategy(self):
        for mode in AbyssMode:
            key = mode.value
            entered, proceed = threading.Event(), threading.Event()
            ledger = mode.planner.AbyssLedger(8, 50, 1, 309, buffs={"rush": 2})
            if mode is AbyssMode.REFRESH:
                ledger.fallen = 2
                self.prefs.set_abyss(key, dict(difficulty=2))
            choices = []

            def run(device, led, **kw):
                choices.append(kw["battle_strategy"]().value)
                entered.set()
                proceed.wait(2)
                choices.append(kw["battle_strategy"]().value)
                led.floor = 10
                return {"status": "settled"}

            with patch.object(abyss, "prepare_run", return_value=ledger) as start, \
                    patch.object(abyss, "run_to_floor", side_effect=run), \
                    patch("dotabyss_agent.brain.Brain") as model:
                self.engine.start_abyss(key)
                self.assertTrue(entered.wait(2))
                self.assertEqual(self.engine.status()["owner"], key)
                self.assertEqual(start.call_args.args[1], mode)
                self.assertEqual(start.call_args.kwargs["difficulty"], 2 if key == "refresh" else 1)
                self.assertFalse(self.engine.stop("daily"))
                with self.assertRaises(Busy):
                    self.engine.start_daily(["tavern"])
                with self.assertRaises(Busy):
                    self.engine.start_abyss("classic" if key == "refresh" else "refresh")
                self.engine.set_strategy(key, "collapse")
                proceed.set()
                self.wait_done()
                self.assertEqual(choices, ["auto", "collapse"])
                model.assert_not_called()
            history = self.engine.history()[0]
            self.assertEqual(history["status"], "settled")
            self.assertEqual(history["ledger"]["floor"], 10)
            if key == "refresh":
                self.assertEqual(history["ledger"]["fallen"], 2)
                self.assertEqual(history["ledger"]["combo"]["rush"], 2)
            else:
                self.assertIsNone(history["ledger"]["fallen"])
                self.assertEqual(history["ledger"]["combo"], {})
            self.assertEqual(Preferences(self.root).abyss[key]["battle_strategy"], "collapse")

    def test_stop_blocks_followup_click_instead_of_rescue(self):
        self.engine.factory = lambda **kw: BridgeDevice({"port": 0}, **kw)
        entered, release = threading.Event(), threading.Event()

        def prepare(device, *args, **kwargs):
            entered.set()
            release.wait(1)
            device.click_by_path("/Action")

        with patch.object(abyss, "prepare_run", side_effect=prepare), \
                patch("dotabyss_agent.device_bridge.bridge_post") as post:
            self.engine.start_abyss("refresh")
            self.assertTrue(entered.wait(2))
            self.assertFalse(self.engine.stop("classic"))
            self.assertTrue(self.engine.stop("refresh"))
            release.set()
            self.wait_done()
            post.assert_not_called()
        self.assertEqual(self.engine.history()[0]["status"], "stopped")

    def test_no_action_when_rescue_disabled(self):
        device, brain = Mock(), Mock(allow_rescue=False)
        self.assertFalse(abyss._llm_rescue(device, brain, "shop"))
        device.ui_tree.assert_not_called()
        brain.ask_json.assert_not_called()

    def test_insurance_never_auto_consumes_an_item(self):
        ledger = AbyssMode.REFRESH.planner.AbyssLedger(20, 0, 1, 0)
        with patch.object(abyss, "prepare_run", return_value=ledger), \
                patch.object(abyss, "run_to_floor", return_value={"status": "insurance", "floor": 20}):
            self.engine.start_abyss("refresh")
            self.wait_done()
        self.assertIn("ロストシグナル", self.engine.history()[0]["detail"])
        self.factory.return_value.click.assert_not_called()


if __name__ == "__main__":
    unittest.main()

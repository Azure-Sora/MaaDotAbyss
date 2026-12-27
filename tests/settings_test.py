"""验证迁移时保留旧文件、模型密钥边界、记录保留和预览隔离。"""
import base64
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dotabyss_agent import usage
from dotabyss_agent.brain import Brain
from dotabyss_agent.device_bridge import BridgeDevice, BridgeError
from dotabyss_agent.engine import RunEngine
from dotabyss_agent.modelstore import ModelStore
from dotabyss_agent.settings import Preferences, write_json


class SettingsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / "providers.json"

    def test_key_is_not_returned_or_moved_to_another_service(self):
        url = "https://first.invalid/v1"
        source = self.root / "独立密钥"
        source.write_text("sample-secret\n", encoding="utf-8-sig")
        write_json(self.path, {"active": "test", "providers": {"test": {
            "base_url": url, "model": "v1", "key_path": str(source)
        }}})
        store = ModelStore(self.path)
        self.assertEqual(store.key("test", endpoint=url + "/"), "sample-secret")
        self.assertNotIn("sample-secret", str(store.public()))
        self.assertNotIn(str(source), str(store.public()))
        store.upsert("test", url, "v2", editing=True)
        self.assertEqual(ModelStore(self.path).key("test"), "sample-secret")
        old = self.path.read_bytes()
        second_url = "https://second.invalid/v1"
        with self.assertRaises(ValueError):
            store.key("test", endpoint=second_url)
        with self.assertRaises(ValueError):
            store.upsert("test", second_url, "v3", editing=True)
        with self.assertRaises(ValueError):
            store.upsert("test", second_url, "v3", "another-key")
        self.assertEqual(self.path.read_bytes(), old)
        store.upsert("test", second_url, "v3", "replacement", editing=True)
        self.assertEqual(ModelStore(self.path).key("test"), "replacement")
        store.remove("test")
        self.assertEqual(ModelStore(self.path).names(), [])
        self.assertTrue(source.exists())

    def test_broken_config_and_failed_write_do_not_destroy_data(self):
        for value in ("not-json", '{"providers": {"bad": 1}}', '{"providers": {}, "active": []}'):
            self.path.write_text(value, encoding="utf8")
            store = ModelStore(self.path)
            self.assertTrue(store.problem)
            with self.assertRaises(ValueError):
                store.upsert("new", "https://test.invalid/v1", "x", "new")
            self.assertEqual(self.path.read_text(encoding="utf8"), value)
        prefs = Preferences(self.root)
        prefs.set_daily(["tavern"], "auto")
        with patch("dotabyss_agent.settings.os.replace", side_effect=PermissionError()):
            with self.assertRaises(PermissionError):
                prefs.set_daily([], "collapse")
        self.assertEqual(Preferences(self.root).daily, prefs.daily)
        self.assertEqual(prefs.daily["checked"], ["tavern"])
        self.assertEqual(len(list(self.root.glob("daily_settings.json.*"))), 0)

    def test_history_window_and_bad_entries(self):
        def disconnected(**kwargs):
            raise BridgeError("离线测试")

        prefs = Preferences(self.root)
        engine = RunEngine(prefs, disconnected)
        for _ in range(32):
            engine.start_daily(["tavern"])
            engine.worker.join(timeout=2)
            self.assertFalse(engine.worker.is_alive())
        records = engine.history()
        self.assertEqual(len(records), 30)
        self.assertNotIn("logs", records[0])
        path = self.root / "run_history.json"
        data = json.loads(path.read_text(encoding="utf8"))
        write_json(path, [dict(data[0], results=[None]), None, {}, *data])
        recovered = RunEngine(prefs)
        self.assertEqual(recovered.history(), records)
        self.assertIn("离线测试", recovered.logs(records[-1]["id"])[-1])

    def test_old_usage_and_partial_lines(self):
        with patch.object(usage, "USAGE_DIR", self.root / "usage"):
            usage.record(scene="daily_decide", provider="old", model="old", ok=True, total_tokens=20)
            path = next(usage.USAGE_DIR.glob("*.jsonl"))
            with path.open("a", encoding="utf-8") as f:
                f.write('{"ts":"broken"}\n{"ts":5}\n{"ok":\n')
            self.assertEqual(usage.aggregate(None)["total"]["total_tokens"], 20)

    def test_preview_reuses_recognition_frame_never_the_reverse(self):
        img = np.full((20, 20, 3), [13, 44, 200], np.uint8)
        encoded = cv2.imencode(".png", img)[1].tobytes()
        device = BridgeDevice({"port": 0})
        with patch("dotabyss_agent.device_bridge.bridge_post_bytes", return_value=encoded) as request:
            original = device.screenshot()
            self.assertIs(device.screenshot(preview=True), original)
            self.assertEqual(request.call_count, 1)
            self.assertIsNot(device.screenshot(), original)
            self.assertEqual(request.call_count, 2)
        payload = Brain._image_part(original)["image_url"]["url"].split(",", 1)[1]
        restored = cv2.imdecode(np.frombuffer(base64.b64decode(payload), np.uint8), cv2.IMREAD_COLOR)
        np.testing.assert_array_equal(img, restored)


if __name__ == "__main__":
    unittest.main()

"""从真实 main() 启动离屏窗口，验证单实例锁、控制通道和正常退出。"""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotabyss_agent import control

# 启动测试不连接游戏或发布服务。
START = """
from unittest.mock import patch
from dotabyss_agent.gui import main
with patch("dotabyss_agent.desktop.bridge_info", return_value=None), patch("dotabyss_agent.updater.Updater.startup"):
    raise SystemExit(main())
"""


class StartupTest(unittest.TestCase):
    def test_smoke_no_qml_errors_at_shutdown(self):
        with tempfile.TemporaryDirectory(prefix="dotabyss-smoke-") as d:
            env = dict(os.environ, DOTABYSS_LOCAL_DIR=d, DOTABYSS_GAME_DIR=d, PYTHONUTF8="1",
                       QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software",
                       QT_FORCE_STDERR_LOGGING="1", QML_DISABLE_DISK_CACHE="1")
            result = subprocess.run([sys.executable, "-B", str(ROOT / "run_gui.py"), "--smoke-test"],
                                    cwd=d, env=env, capture_output=True, timeout=40)
            log = result.stderr.decode("utf-8", "replace")
            self.assertEqual(result.returncode, 0, log)
            self.assertNotRegex(log, r"TypeError|ReferenceError|Binding loop|Cannot open:")
            self.assertFalse((Path(d) / "ctl.json").exists())

    def test_start_activate_and_quit(self):
        with tempfile.TemporaryDirectory(prefix="dotabyss-ui-") as d, \
                patch.object(control, "CTL_FILE", Path(d) / "ctl.json"):
            env = dict(os.environ, DOTABYSS_LOCAL_DIR=d, DOTABYSS_GAME_DIR=d, PYTHONPATH=str(ROOT),
                       QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", PYTHONUTF8="1")
            cmd = [sys.executable, "-B", "-c", START]
            with subprocess.Popen(cmd, cwd=d, env=env) as process:
                try:
                    timeout = time.monotonic() + 20
                    while not control.CTL_FILE.is_file():
                        self.assertIsNone(process.poll(), "主窗口意外退出")
                        self.assertLess(time.monotonic(), timeout, "控制端口未就绪")
                        time.sleep(.05)
                    ok, state = control.ctl_request("status")
                    self.assertTrue(ok, state)
                    # Windows 的 venv 启动器与实际解释器可能是不同进程。
                    self.assertGreater(state["pid"], 0)
                    self.assertFalse(state["running"])
                    self.assertEqual(len(control.ctl_request("tasks")[1]["tasks"]), 8)
                    ok, activation = control.ctl_request("activate")
                    self.assertTrue(ok, activation)
                    subprocess.run(cmd, env=env, cwd=d, check=True, timeout=20)
                    self.assertEqual(control.ctl_request("status")[1]["pid"], state["pid"])
                    self.assertTrue(control.ctl_request("quit")[0])
                    self.assertEqual(process.wait(timeout=10), 0)
                    self.assertFalse(control.CTL_FILE.exists())
                    self.assertFalse((Path(d) / "desktop.lock").exists())
                finally:
                    if process.poll() is None:
                        control.ctl_request("quit", timeout=1)
                        try:
                            process.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            process.terminate()


if __name__ == "__main__":
    unittest.main()

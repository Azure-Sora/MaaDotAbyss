"""单文件升级只碰助手；模拟目标锁定、新版退出和无效压缩包。"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from zipfile import ZipFile

from dotabyss_agent import installer as inst, releases
from dotabyss_agent.engine import RunEngine, Busy
from dotabyss_agent.settings import Preferences


class UpdateTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.target = self.root / inst.NEXT
        self.stage = self.root / "stage"
        self.stage.mkdir()
        self.target.write_bytes(b"old")
        (self.stage / inst.HELPER).write_bytes(b"old")
        (self.stage / inst.NEXT).write_bytes(b"new")
        self.old = inst.checksum(self.target)
        self.new = inst.checksum(self.stage / inst.NEXT)

    def test_install(self):
        (self.stage / "started").touch()
        with patch.object(inst, "restart") as restart:
            inst.apply_update(self.stage, self.target, "token", self.new, self.old)
            restart.assert_called_once_with(self.target, "token", "ok")
        self.assertEqual(self.target.read_bytes(), b"new")
        inst.cleanup(self.stage)
        self.assertFalse(self.stage.exists())

    def test_rollback(self):
        child = Mock()
        child.poll.return_value = 1
        for error in (child, OSError("cannot start")):
            with patch.object(inst, "restart", side_effect=[error, None]) as restart:
                inst.apply_update(self.stage, self.target, "token", self.new, self.old)
                self.assertEqual(restart.call_args.args[-1], "rollback")
                self.assertEqual(inst.checksum(self.target), self.old)

    def test_tamper_or_locked_target(self):
        with patch.object(inst, "restart") as restart:
            inst.apply_update(self.stage, self.target, "token", "wrong", self.old)
            restart.assert_called_once_with(self.target, "token", "rollback")
            with patch.object(inst.os, "replace", side_effect=PermissionError), patch.object(inst.time, "sleep"):
                inst.apply_update(self.stage, self.target, "token", self.new, self.old)
        self.assertEqual(inst.checksum(self.target), self.old)
        self.assertFalse(list(self.root.glob("*.tmp")))

    def test_only_executable(self):
        archive = self.root / "test.zip"
        with ZipFile(archive, "w") as z:
            z.writestr("../user.json", b"user")
            z.writestr(inst.NEXT, b"MZexample")
            z.writestr("DotAbyssBridge.dll", b"bridge")
        release = releases.Release("v1.1.0", "", "GitHub", archive.stat().st_size, inst.checksum(archive))
        dest = self.stage / "extract.exe"
        inst.extract(archive, dest, release)
        self.assertEqual(dest.read_bytes(), b"MZexample")
        self.assertFalse((self.root / "user.json").exists())
        self.assertFalse((self.stage / "DotAbyssBridge.dll").exists())
        archive.write_bytes(b"not a package")
        with self.assertRaises(releases.UpdateError):
            inst.extract(archive, dest, release)

    def test_cleanup_does_not_delete_other_files(self):
        keep = self.stage / "user.json"
        keep.write_text("keep")
        inst.cleanup(self.stage)
        self.assertEqual(keep.read_text(), "keep")
        self.assertEqual(list(self.stage.iterdir()), [keep])
        with self.assertRaises(ValueError):
            inst.stage_path("../outside")

    def test_mirror_cannot_supply_its_own_digest(self):
        from io import BytesIO
        release = releases.Release("v1.1.0", "", "gh-proxy.com", 1, self.new)
        row = f'<a href="/{releases.REPO}/releases/download/v1.1.0/{release.filename}"></a>'
        with patch.object(releases, "request", return_value=BytesIO((row+f"<span>sha256:{self.new}</span>").encode())):
            inst.confirm_digest(release)
        with patch.object(releases, "request", return_value=BytesIO((row+f"</li><span>sha256:{self.new}</span>").encode())):
            with self.assertRaises(releases.UpdateError):
                inst.confirm_digest(release)

    def test_update_blocks_new_task(self):
        engine = RunEngine(Preferences(self.root))
        engine._run = {"running": True}
        self.assertFalse(engine.reserve_update(True))
        engine._run = {}
        self.assertTrue(engine.reserve_update(True))
        with self.assertRaises(Busy):
            engine.start_daily(["claim_gifts"])
        self.assertTrue(engine.reserve_update(False))


if __name__ == "__main__":
    unittest.main()

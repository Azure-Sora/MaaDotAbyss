"""更新源、版本、下载切换和落盘验证。所有 HTTP 响应都来自内存。"""
import hashlib
import json
import tempfile
import threading
import unittest
from http.client import IncompleteRead
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch

from dotabyss_agent import releases as r

BODY = b"PK-test-content"
DIGEST = hashlib.sha256(BODY).hexdigest()


def metadata(**values):
    data = dict(tag_name="v1.12.0", body="### 更新\r\r\n- **功能** [链接](https://example.org)",
                assets=[dict(name="MaaDotAbyss-v1.12.0-win64.zip", size=len(BODY),
                             digest="sha256:" + DIGEST, browser_download_url="https://example.org/other")])
    data.update(values)
    return data


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.release = r.parse_release(metadata(), "GitHub")
        self.stop = threading.Event()
        self.progress = Mock()

    def download(self):
        return r.download(self.release, self.folder, self.progress, self.stop)

    def test_versions_and_notes(self):
        self.assertGreater(r.version("v1.12.0"), r.version("1.9.9"))
        self.assertEqual(r.version("v1.0.0"), r.version("1.0.0"))
        self.assertEqual(self.release.notes, "更新\n- 功能 链接")
        self.assertNotIn("example.org", self.release.url)
        for fields in (dict(draft=True), dict(prerelease=True), dict(tag_name="../../x"),
                       dict(tag_name="v1.0.0-rc1"), dict(tag_name=None)):
            with self.assertRaises(r.UpdateError):
                r.parse_release(metadata(**fields), "GitHub")

    def test_metadata_fallback(self):
        for first in (TimeoutError(), IncompleteRead(b"x"), BytesIO(b"<html>"), BytesIO(b"[]")):
            with patch.object(r, "request", side_effect=[first, BytesIO(json.dumps(metadata()).encode())]) as get:
                self.assertEqual(r.latest().source, "gh-proxy.com")
                self.assertEqual([c.args[0] for c in get.call_args_list], [r.LATEST, r.MIRROR + r.LATEST])
        with patch.object(r, "request", side_effect=TimeoutError()), self.assertRaises(r.UpdateError):
            r.latest()

    def test_no_unsafe_download(self):
        for size, digest in [(1, ""), (-1, "sha256:"+DIGEST), (r.MAX_SIZE+1, "sha256:"+DIGEST)]:
            data = metadata()
            data["assets"][0].update(size=size, digest=digest)
            self.release = r.parse_release(data, "GitHub")
            with patch.object(r, "request") as get, self.assertRaises(r.UpdateError):
                self.download()
            get.assert_not_called()
        for url in ("http://github.com/", "https://github.com.invalid/", "https://localhost/"):
            with self.assertRaises(r.UpdateError):
                r.Redirect().redirect_request(None, None, 302, "", {}, url)

    def test_retry_hash_and_reuse(self):
        with patch.object(r, "request", side_effect=[BytesIO(b"x"*len(BODY)), BytesIO(BODY)]) as get:
            path = self.download()
            self.assertEqual(path.read_bytes(), BODY)
            self.assertEqual(path, self.download())
            self.assertEqual([c.args[0] for c in get.call_args_list],
                             [self.release.url, r.MIRROR+self.release.url])
            self.assertEqual(list(self.folder.iterdir()), [path])
            path.write_bytes(b"my file")
            with self.assertRaises(r.UpdateError):
                self.download()
            self.assertEqual(path.read_bytes(), b"my file")

    def test_cancel_or_failure_leaves_no_package(self):
        with patch.object(r, "request", side_effect=[BytesIO(BODY+b"x"), BytesIO(b"short")]):
            with self.assertRaises(r.UpdateError):
                self.download()
        self.assertFalse(list(self.folder.iterdir()))
        self.progress.side_effect = lambda source, n: self.stop.set() if n else None
        with patch.object(r, "request", return_value=BytesIO(BODY)) as get:
            with self.assertRaisesRegex(r.UpdateError, "取消"):
                self.download()
            get.assert_called_once()
        self.assertFalse(list(self.folder.iterdir()))


if __name__ == "__main__":
    unittest.main()

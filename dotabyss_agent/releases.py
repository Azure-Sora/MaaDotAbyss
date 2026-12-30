"""仅查询本项目正式发布，按用户操作下载 ZIP，不解压或运行远端文件。"""
from __future__ import annotations

import hashlib
from http.client import HTTPException
import json
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from . import __version__

REPO = "Azure-Sora/MaaDotAbyss"
PROJECT = "https://github.com/" + REPO
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
MIRROR = "https://gh-proxy.com/"
SOURCES = {"GitHub": "", "gh-proxy.com": MIRROR}
MAX_SIZE = 512 * 1024 * 1024


class UpdateError(Exception):
    pass


class Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        if url.scheme != "https" or url.netloc not in {
            "github.com", "api.github.com", "gh-proxy.com",
            "release-assets.githubusercontent.com", "objects.githubusercontent.com"
        }:
            raise UpdateError("更新地址重定向异常")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def request(url, timeout):
    req = Request(url, headers={"User-Agent": "MaaDotAbyss/" + __version__})
    return build_opener(Redirect()).open(req, timeout=timeout)


def version(tag):
    if not isinstance(tag, str) or not re.fullmatch(r"v?[0-9]{1,8}(?:\.[0-9]{1,8}){2}", tag):
        raise UpdateError("无法识别正式版版本号")
    return tuple(map(int, tag.removeprefix("v").split(".")))


@dataclass(frozen=True)
class Release:
    tag: str
    notes: str
    source: str
    size: int
    digest: str

    @property
    def filename(self):
        return f"MaaDotAbyss-{self.tag}-win64.zip"

    @property
    def url(self):
        return f"{PROJECT}/releases/download/{self.tag}/{self.filename}"


def parse_release(data, source):
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        raise UpdateError("未取得正式版信息")
    tag = data.get("tag_name")
    version(tag)
    notes = data.get("body") or "此版本未提供更新日志。"
    if not isinstance(notes, str):
        raise UpdateError("更新日志格式异常")
    # 以纯文本展示发布说明，不加载图片或执行 HTML。
    notes = re.sub(r"\r+\n", "\n", notes)
    notes = re.sub(r"!?\[([^\[\]\n]*)\]\([^\n)]*\)", r"\1", notes)
    notes = re.sub(r"^#{1,6} +", "", notes, flags=re.M).replace("**", "").replace("`", "")
    name = f"MaaDotAbyss-{tag}-win64.zip"
    for asset in data.get("assets") or []:
        if asset.get("name") != name:
            continue
        size = asset.get("size")
        digest = asset.get("digest") or ""
        if (type(size) is int and 0 < size <= MAX_SIZE and isinstance(digest, str)
                and re.fullmatch("sha256:[a-fA-F0-9]{64}", digest)):
            return Release(tag, notes.strip(), source, size, digest[7:].lower())
    return Release(tag, notes.strip(), source, 0, "")


def latest():
    for source, prefix in SOURCES.items():
        try:
            with request(prefix + LATEST, 6) as response:
                raw = response.read(1024 * 1024 + 1)
                if len(raw) > 1024 * 1024:
                    continue
                return parse_release(json.loads(raw), source)
        except (OSError, HTTPException, ValueError, AttributeError, TypeError, UpdateError):
            continue
    raise UpdateError("GitHub 和 gh-proxy.com 均无法获取版本信息，请稍后重试。")


def download(release, directory: Path, progress, cancelled):
    version(release.tag)
    if not release.digest or not 0 < release.size <= MAX_SIZE:
        raise UpdateError("缺少可校验的 Windows 更新包，请查看发布页。")
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / release.filename
    if target.exists():
        if target.stat().st_size == release.size:
            digest = hashlib.sha256()
            with target.open("rb") as stream:
                for block in iter(lambda: stream.read(256 * 1024), b""):
                    digest.update(block)
            if digest.hexdigest() == release.digest:
                return target
        raise UpdateError("下载目录已有同名文件且校验不符，请移走该文件后重试。")
    # 镜像查到的版本优先走镜像。切换线路仍使用原发布信息中的摘要。
    sources = sorted(SOURCES, key=lambda name: name != release.source)
    for source in sources:
        if cancelled.is_set():
            break
        progress(source, 0)
        temp = tempfile.NamedTemporaryFile(dir=directory, suffix=".part", delete=False)
        path = Path(temp.name)
        try:
            with temp, request(SOURCES[source] + release.url, 15) as response:
                digest = hashlib.sha256()
                total = 0
                last_percent = 0
                while not cancelled.is_set():
                    block = response.read1(256 * 1024)
                    if not block:
                        break
                    total += len(block)
                    if total > release.size:
                        break
                    temp.write(block)
                    digest.update(block)
                    percent = total * 100 // release.size
                    if percent != last_percent:
                        progress(source, total)
                        last_percent = percent
            if cancelled.is_set():
                break
            if total != release.size or digest.hexdigest() != release.digest:
                continue
            if target.exists():
                raise UpdateError("下载目录已有同名文件，请检查后重试。")
            path.rename(target)
            return target
        except (OSError, HTTPException):
            continue
        finally:
            path.unlink(missing_ok=True)
    if cancelled.is_set():
        raise UpdateError("下载已取消")
    raise UpdateError("下载失败或文件校验不符，请检查网络和磁盘空间后重试。")

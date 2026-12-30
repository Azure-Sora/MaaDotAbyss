"""Windows 单文件更新。旧程序的副本负责替换和回退；新版成功启动后清理。"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from . import releases
from .config import LOCAL_DIR
from .releases import UpdateError

HELPER = "update-helper.exe"
NEXT = "MaaDotAbyss.exe"
FROZEN = bool(getattr(sys, "frozen", False)) and sys.platform == "win32"


def checksum(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def confirm_digest(release):
    """代理不能同时决定要执行的文件和验证该文件的摘要。"""
    if release.source == "GitHub":
        return
    releases.version(release.tag)
    try:
        with releases.request(f"{releases.PROJECT}/releases/expanded_assets/{release.tag}", 10) as response:
            html = response.read(1024 * 1024).decode("utf-8")
        href = f'href="/{releases.REPO}/releases/download/{release.tag}/{release.filename}"'
        row = html.partition(href)[2].partition("</li>")[0]
        if row and f">sha256:{release.digest}<" in row:
            return
    except (OSError, ValueError, releases.HTTPException, UpdateError):
        pass
    raise UpdateError("无法从 GitHub 确认镜像文件的 SHA-256，已保留当前版本，请稍后重试。")


def extract(archive, dest, release):
    if archive.stat().st_size != release.size or checksum(archive) != release.digest:
        raise UpdateError("更新包校验失败")
    try:
        with ZipFile(archive) as package:
            entries = [info for info in package.infolist() if info.filename == NEXT]
            if len(entries) != 1 or not 0 < entries[0].file_size <= releases.MAX_SIZE:
                raise UpdateError("更新包内没有唯一的助手程序")
            # 仅流式读取主程序，其余文件（包括外部路径、游戏桥和配置）全部忽略。
            with package.open(entries[0]) as src, dest.open("xb") as out:
                if src.read(2) != b"MZ":
                    raise UpdateError("更新包内的程序格式错误")
                out.write(b"MZ")
                shutil.copyfileobj(src, out, 1024 * 1024)
    except (BadZipFile, RuntimeError) as exc:
        raise UpdateError("无法解压更新包") from exc


def environment():
    # PyInstaller 单文件的子进程必须自建解包目录，不能沿用即将退出的旧进程。
    return dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1",
                DOTABYSS_LOCAL_DIR=str(LOCAL_DIR.resolve()))


def check_program(exe, tag):
    with tempfile.TemporaryDirectory(dir=exe.parent) as tmp:
        env = dict(environment(), DOTABYSS_LOCAL_DIR=tmp, DOTABYSS_GAME_DIR=tmp,
                   QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software",
                   QML_DISABLE_DISK_CACHE="1")
        try:
            subprocess.run([str(exe), "--smoke-test", "--expect-version", tag.removeprefix("v")],
                           cwd=tmp, env=env, timeout=90, check=True)
        except (OSError, subprocess.SubprocessError) as exc:
            raise UpdateError("新版启动检查未通过，已保留当前版本。") from exc


def stage_path(token):
    if not re.fullmatch("[0-9a-f]{32}", token):
        raise ValueError("invalid update id")
    root = LOCAL_DIR.resolve()
    stage = root / ("update-" + token)
    if stage.resolve() != stage:
        raise ValueError("invalid update folder")
    return stage


def cleanup(stage):
    # 只删除本次事务创建的文件，不递归删除 .local 下的目录。
    for _ in range(100):
        try:
            for name in (HELPER, NEXT, "ready", "go", "abort", "started"):
                (stage / name).unlink(missing_ok=True)
            stage.rmdir()
            return
        except FileNotFoundError:
            return
        except PermissionError:
            time.sleep(.15)
        except OSError:
            return


def prepare(release, progress, cancelled, verifying):
    confirm_digest(release)
    token = uuid.uuid4().hex
    stage = stage_path(token)
    stage.mkdir()
    target = Path(sys.executable).resolve()
    try:
        archive = releases.download(release, stage, progress, cancelled)
        verifying()
        try:
            extract(archive, stage / NEXT, release)
        finally:
            archive.unlink(missing_ok=True)
        if cancelled.is_set():
            raise UpdateError("更新已取消")
        expected = checksum(stage / NEXT)
        check_program(stage / NEXT, release.tag)
        if cancelled.is_set():
            raise UpdateError("更新已取消")
        # 在关闭应用前确认目标目录可写、空间足够，旧副本也用作回退文件。
        with tempfile.NamedTemporaryFile(dir=target.parent):
            pass
        shutil.copyfile(target, stage / HELPER)
        worker = subprocess.Popen([str(stage / HELPER), "--update-helper", token,
                                   str(target), expected],
                                  env=environment(), cwd=target.parent)
        for _ in range(400):
            if worker.poll() is not None or cancelled.is_set():
                break
            if (stage / "ready").exists():
                return stage
            time.sleep(.1)
        (stage / "abort").touch()
        raise UpdateError("无法启动更新程序，已保留当前版本。")
    except Exception:
        cleanup(stage)
        raise


def replace_program(source, target, expected):
    """在目标所在卷完成原子替换，即使用户将 .local 迁到另一块盘也可用。"""
    temp = tempfile.NamedTemporaryFile(dir=target.parent, prefix=".maa-", suffix=".tmp", delete=False)
    path = Path(temp.name)
    try:
        with temp, source.open("rb") as stream:
            shutil.copyfileobj(stream, temp, 1024 * 1024)
        if checksum(path) != expected:
            raise UpdateError("写入后校验不符")
        for _ in range(150):
            try:
                os.replace(path, target)
                return
            except PermissionError:
                time.sleep(.2)
        raise UpdateError("程序仍在使用中")
    finally:
        path.unlink(missing_ok=True)


def restart(target, token, status):
    return subprocess.Popen([str(target), "--update-result", token, status],
                            cwd=target.parent, env=environment())


def apply_update(stage, target, token, expected, previous):
    replaced = False
    try:
        replace_program(stage / NEXT, target, expected)
        replaced = True
        child = restart(target, token, "ok")
        for _ in range(600):
            if (stage / "started").exists():
                return
            if child.poll() is not None:
                if (stage / "started").exists():
                    return
                raise UpdateError("新版未能启动")
            time.sleep(.2)
        # 若窗口初始化异常阻塞，保留旧副本，绝不强杀仍在运行的助手。
    except (OSError, UpdateError):
        if replaced:
            replace_program(stage / HELPER, target, previous)
        restart(target, token, "rollback")


def helper(token, filename, expected):
    stage = stage_path(token)
    target = Path(filename).resolve()
    if (not FROZEN or Path(sys.executable).resolve() != stage / HELPER
            or target.suffix.lower() != ".exe" or target.parent == stage):
        return 2
    previous = checksum(stage / HELPER)
    if previous != checksum(target) or checksum(stage / NEXT) != expected:
        return 3
    (stage / "ready").touch()
    for _ in range(600):
        if (stage / "abort").exists():
            return 4
        if (stage / "go").exists():
            apply_update(stage, target, token, expected, previous)
            return 0
        time.sleep(.1)
    return 5

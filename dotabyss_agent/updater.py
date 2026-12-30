"""桌面更新状态。网络与文件校验均在工作线程，Qt 线程只更新界面。"""
import threading
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QObject, Property, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from . import __version__, installer, releases
from .settings import read_json, write_json


class Updater(QObject):
    changed = Signal()
    available = Signal()
    notice = Signal(str)
    _result = Signal(object)
    _progress = Signal(str, int)
    _verifying = Signal()

    def __init__(self, parent, directory):
        super().__init__(parent)
        self.engine = parent.engine
        self.stage = None
        self.file = directory / "updates.json"
        self.release = None
        self.saved = None
        self.cancelled = threading.Event()
        self.closed = threading.Event()
        self._state = dict(phase="idle", message="GitHub 优先，连接失败时自动尝试 gh-proxy.com",
                           auto=read_json(self.file, {}).get("auto") is not False,
                           install=installer.FROZEN, current="v" + __version__, tag="", notes="", source="", size=0,
                           received=0, folder="")
        self._result.connect(self.finish)
        self._progress.connect(self.progress)
        self._verifying.connect(self.verifying)

    @Property("QVariantMap", notify=changed)
    def state(self):
        return self._state

    def update(self, **changes):
        self._state = {**self._state, **changes}
        self.changed.emit()

    @Slot(bool)
    def setAuto(self, enabled):
        try:
            write_json(self.file, {"auto": enabled})
        except OSError:
            self.notice.emit("无法保存更新设置，请检查目录权限。")
            return
        self.update(auto=enabled)

    @Slot()
    def startup(self):
        if self._state["phase"] == "idle" and self._state["auto"]:
            self.check()

    def run(self, operation, *, downloading=False):
        def work():
            try:
                value = operation()
            except releases.UpdateError as error:
                value = str(error)
            except Exception:
                value = "操作失败，请检查网络和下载目录权限后重试。"
            if not self.closed.is_set():
                self._result.emit(value)
            elif isinstance(value, Path) and installer.FROZEN:
                (value / "abort").touch()
                installer.cleanup(value)

        # 退出时允许下载线程完成 finally 并移除 .part，不在 Qt 主线程等待网络。
        threading.Thread(target=work, daemon=not downloading, name="release-update").start()

    @Slot()
    def check(self):
        if self.closed.is_set() or self._state["phase"] in ("checking", "downloading", "verifying", "installing"):
            return
        self.release = self.saved = None
        self.update(phase="checking", message="正在检查更新…", tag="", folder="", received=0,
                    notes="", source="", size=0)
        self.run(releases.latest)

    @Slot()
    def download(self):
        release = self.release
        if not release or not release.digest or self._state["phase"] not in ("available", "failed"):
            return
        if installer.FROZEN and not self.engine.reserve_update(True):
            self.notice.emit("请等待当前任务结束后再更新。")
            return
        folder = self.file.parent / "downloads"
        self.cancelled.clear()
        self.update(phase="downloading", message="正在下载…", received=0)
        if installer.FROZEN:
            self.run(lambda: installer.prepare(release, self._progress.emit, self.cancelled,
                                               self._verifying.emit), downloading=True)
        else:
            self.run(lambda: releases.download(release, folder, self._progress.emit, self.cancelled),
                     downloading=True)

    @Slot()
    def verifying(self):
        self.update(phase="verifying", message="正在校验文件并测试新版启动…")

    def handoff(self):
        if self.stage:
            (self.stage / "go").touch()

    @Slot()
    def cancel(self):
        self.cancelled.set()

    @Slot(str, int)
    def progress(self, source, amount):
        if self._state["phase"] == "downloading":
            percent = amount * 100 // self.release.size
            self.update(source=source, received=amount, message=f"正在下载 {percent}%  ·  {source}")

    @Slot(object)
    def finish(self, result):
        if self.closed.is_set():
            return
        if isinstance(result, str):
            if self.release:
                self.engine.reserve_update(False)
            self.update(phase="failed" if self.release else "error", message=result, received=0)
            if self.release:
                self.notice.emit(result)
        elif isinstance(result, Path) and installer.FROZEN:
            self.stage = result
            self.update(phase="installing", message="校验通过，正在重启助手…")
            QCoreApplication.quit()
        elif isinstance(result, Path):
            self.saved = result
            self.update(phase="saved", message="下载完成，SHA-256 校验通过", received=self.release.size, folder=str(result.parent))
            self.notice.emit("更新包已下载，可在设置中打开下载目录。")
        elif releases.version(result.tag) > releases.version(__version__):
            self.release = result
            self.update(phase="available", tag=result.tag, notes=result.notes, source=result.source,
                        size=result.size, message=f"发现新版本 {result.tag}  ·  {result.source}")
            self.available.emit()
        else:
            self.update(phase="current", message=f"已是最新版本  ·  {result.source}")

    @Slot()
    def openFolder(self):
        if self.saved and self.saved.is_file():
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.saved.parent))):
                self.notice.emit("无法打开目录，请按提示路径查找更新包。")
        else:
            self.update(phase="failed", message="未找到已下载的更新包，请重新下载。")

    def shutdown(self):
        self.closed.set()
        self.cancelled.set()

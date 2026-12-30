"""Qt Quick 桌面入口。"""
import os
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QEvent, QLockFile, Qt, QTimer, QUrl
from PySide6.QtGui import QFont, QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from . import __version__
from . import installer
from .config import LOCAL_DIR
from .control import ControlServer, EngineCommands
from .desktop import Desktop
from .engine import RunEngine
from .settings import Preferences

QML = Path(__file__).resolve().parent / "qml"


def application():
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication(sys.argv)
    app.setApplicationName("MaaDotAbyss")
    app.setApplicationVersion(__version__)
    app.setOrganizationName("MaaDotAbyss")
    app.setWindowIcon(QIcon(str(QML.parents[1] / "packaging" / "icon.png")))
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    if sys.platform == "win32":
        app.setFont(QFont("Microsoft YaHei UI", 10))
    return app


def create_window(desktop):
    qml = QQmlApplicationEngine()
    qml.addImageProvider("game", desktop.images)
    qml.setInitialProperties({"app": desktop})
    qml.load(QUrl.fromLocalFile(str(QML / "Main.qml")))
    if not qml.rootObjects():
        raise RuntimeError("无法加载 MaaDotAbyss 窗口")
    window = qml.rootObjects()[0]
    desktop.requestQuit.connect(window.close, Qt.ConnectionType.QueuedConnection)
    return qml, window


def check_runtime():
    """在打包环境试跑原生识别、模型图片编码及空宝箱流程。没有游戏输入接口。"""
    import numpy as np
    from openai import OpenAI
    from PySide6.QtGui import QImage

    from .abyss_vision import CodeVision, code_templates
    from .battle_plans import CRYSTALS
    from .brain import Brain
    from .daily import rewards
    from .daily.ui import Session

    class EmptyChest:
        hint_frames = 0

        def click_by_path(self, path):
            if path != "/Front/" + rewards.CHEST or self.hint_frames:
                raise AssertionError("空箱自检只允许点击宝箱")
            self.hint_frames = 3
            return path

        def ui_tree(self, **kwargs):
            chest = {"name": "Button_RewardsBox", "children": [{"name": "RewardsEmpty"}],
                     "button": {"path": "/Front/" + rewards.CHEST, "interactable": True}}
            front = {"name": "Front", "children": [chest]}
            if self.hint_frames:
                self.hint_frames -= 1
                hint = {"name": "Popup_HintBox(Clone)", "text": "探索報酬は14分後に受け取れるようになります。"}
                root = {"name": "NormalRoot", "children": [hint]}
                front["children"].append({"name": "PopupService", "children": [root]})
            return {"scene": "Home", "canvases": [
                front,
                {"name": "UICanvas", "children": [{"name": "RootUI", "children": [{"name": "Home"}]}]},
            ]}

    icons = QML.parent / "assets" / "crystals"
    if any(QImage(str(icons / f"{key}.png")).isNull() for key in CRYSTALS):
        return False
    chips = code_templates()
    if set(chips) != {"impact", "rush", "safe", "risk"}:
        return False
    # 仅构造 HTTPS 客户端和图片请求内容，绝不调用服务。
    with OpenAI(api_key="offline", base_url="https://127.0.0.1/"):
        Brain._image_part(chips["safe"])
    vision = CodeVision()
    red = np.full((12, 12, 3), (0, 0, 255), dtype=np.uint8)
    sample = np.pad(chips["safe"], ((8, 8), (8, 8), (0, 0)))
    match = vision.match_code_color(sample, (0, 0, sample.shape[1], sample.shape[0]))
    ctx = Session(EmptyChest(), log=lambda _: None)
    return (match and match[0] == "safe" and vision.icon_color(red, (0, 0, 12, 12)) == "rush"
            and "14 分钟后可领取" in rewards.idle(ctx) and ctx.steps == 1)


def main():
    smoke = "--smoke-test" in sys.argv
    if smoke:
        if "--expect-version" in sys.argv and sys.argv[-1] != __version__:
            return 7
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        if os.environ["QT_QPA_PLATFORM"] == "offscreen":
            os.environ.setdefault("QT_QUICK_BACKEND", "software")
    app = application()
    LOCAL_DIR.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(LOCAL_DIR / ("smoke.lock" if smoke else "desktop.lock")))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        if smoke:
            return 4
        # Windows 上双击单文件 exe 时可能连续启动两次。
        from .control import ctl_request
        ok, _ = ctl_request("activate", timeout=1)
        return 0 if ok else 1
    desktop = Desktop(RunEngine(Preferences()), monitor=not smoke)
    qml, window = create_window(desktop)
    server = None
    try:
        if smoke:
            if app.platformName() == "windows":
                window.setFlag(Qt.WindowType.WindowDoesNotAcceptFocus)
                window.setOpacity(0)
            if app.windowIcon().isNull():
                return 2
            if not check_runtime():
                return 6
            QTimer.singleShot(0, window.smokeTest)
        else:
            def activate(_):
                desktop.activate.emit()
                return {"activated": True}

            routes = EngineCommands(desktop.engine, desktop.requestQuit.emit).routes()
            routes["activate"] = activate
            server = ControlServer(routes)
            server.start()
            if installer.FROZEN and len(sys.argv) == 4 and sys.argv[1] == "--update-result":
                def complete_update():
                    stage = installer.stage_path(sys.argv[2])
                    if not (stage / "go").is_file():
                        return
                    (stage / "started").touch()
                    threading.Thread(target=installer.cleanup, args=(stage,), name="update-cleanup").start()
                    desktop.notice.emit("已更新至 v" + __version__ if sys.argv[3] == "ok"
                                        else "更新失败，已恢复旧版。")
                QTimer.singleShot(250, complete_update)
            else:
                QTimer.singleShot(1800, desktop.updater.startup)
        window.show()
        return app.exec()
    finally:
        desktop.shutdown()
        if server:
            server.shutdown()
        # exec 已退出。先销毁绑定了 desktop 的页面，再释放 Python 对象。
        qml.deleteLater()
        app.sendPostedEvents(qml, QEvent.Type.DeferredDelete)
        if lock.isLocked():
            lock.unlock()
        desktop.updater.handoff()


if __name__ == "__main__":
    raise SystemExit(main())

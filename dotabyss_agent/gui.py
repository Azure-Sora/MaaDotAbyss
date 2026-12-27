"""Qt Quick 桌面入口。"""
import os
import sys
from pathlib import Path

from PySide6.QtCore import QLockFile, Qt, QTimer, QUrl
from PySide6.QtGui import QFont, QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from .config import LOCAL_DIR
from .control import ControlServer, EngineCommands
from .desktop import Desktop
from .engine import RunEngine
from .settings import Preferences

QML = Path(__file__).resolve().parent / "qml"


def application():
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication(sys.argv)
    app.setApplicationName("DotAbyss")
    app.setOrganizationName("DotAbyss")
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
        raise RuntimeError("无法加载 DotAbyss 窗口")
    window = qml.rootObjects()[0]
    desktop.requestQuit.connect(window.close, Qt.ConnectionType.QueuedConnection)
    return qml, window


def main():
    smoke = "--smoke-test" in sys.argv
    if smoke:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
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
            from .abyss import _code_templates
            from .brain import Brain  # noqa: F401  也验证可选模型客户端能导入
            if set(_code_templates()) != {"impact", "rush", "safe", "risk"} or app.windowIcon().isNull():
                return 2
            QTimer.singleShot(0, window.smokeTest)
        else:
            def activate(_):
                desktop.activate.emit()
                return {"activated": True}

            routes = EngineCommands(desktop.engine, desktop.requestQuit.emit).routes()
            routes["activate"] = activate
            server = ControlServer(routes)
            server.start()
        window.show()
        return app.exec()
    finally:
        desktop.shutdown()
        if server:
            server.shutdown()
        qml.deleteLater()
        if lock.isLocked():
            lock.unlock()


if __name__ == "__main__":
    raise SystemExit(main())

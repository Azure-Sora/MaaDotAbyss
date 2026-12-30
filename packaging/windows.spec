# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import get_package_paths

root = Path(SPECPATH).parent
app = root / "dotabyss_agent"
maa_bin = Path(get_package_paths("maa")[1]) / "bin"
# 只用本机自定义控制器和 CPU。后面三个库是 MaaFramework.dll 的静态导入，
# 即使没有 OCR 节点也需要。控制器由 Maa 在执行时动态加载。
maa_dlls = ("MaaFramework", "MaaUtils", "MaaCustomControlUnit",
            "fastdeploy_ppocr_maa", "onnxruntime_maa", "opencv_world4_maa")
analysis = Analysis(
    [str(root / "run_gui.py")],
    hookspath=[str(root / "packaging/hooks")],
    binaries=[(str(maa_bin / (name + ".dll")), "maa/bin") for name in maa_dlls],
    datas=[
        (str(root / "build/pyinstaller/release-version.txt"), "dotabyss_agent"),
        (str(root / "build/pyinstaller/icon.png"), "packaging"),
        (str(app / "qml"), "dotabyss_agent/qml"),
        (str(app / "assets"), "dotabyss_agent/assets"),
        (str(app / "daily/resource"), "dotabyss_agent/daily/resource"),
    ],
    excludes=["matplotlib", "tkinter", "PIL", "cv2"],
)


def keep_binary(destination):
    path = Path(destination)
    name = path.name.lower()
    # 游戏和模型只处理静态 PNG。Qt 自带 PNG 支持，预览由 QImage 直接提供。
    if name == "directml.dll":
        return False
    if path.parts[:2] == ("PySide6", "plugins"):
        return path.parts[2:] in {
            ("platforms", "qwindows.dll"), ("platforms", "qoffscreen.dll"),
            ("tls", "qschannelbackend.dll"),
        }
    # 保留 Qt Quick 依赖的 QtOpenGL 绑定和 Qt6OpenGL。离屏渲染使用 Quick 的软件后端。
    return path.as_posix() not in {"PySide6/opengl32sw.dll", "PySide6/Qt6Svg.dll"}


analysis.binaries = [entry for entry in analysis.binaries if keep_binary(entry[0])]
# 界面文案在 QML 和 Python 中，没有加载 Qt 自带的翻译目录。
analysis.datas = [entry for entry in analysis.datas
                  if Path(entry[0]).parts[:2] != ("PySide6", "translations")]
exe = EXE(
    PYZ(analysis.pure), analysis.scripts, analysis.binaries, analysis.datas, [],
    name="MaaDotAbyss", icon=str(root / "build/pyinstaller/icon.ico"),
    console=False, upx=False,
)

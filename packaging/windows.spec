# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

root = Path(SPECPATH).parent
app = root / "dotabyss_agent"
analysis = Analysis(
    [str(root / "run_gui.py")],
    datas=[
        (str(root / "packaging/icon.png"), "packaging"),
        (str(app / "qml"), "dotabyss_agent/qml"),
        (str(app / "assets"), "dotabyss_agent/assets"),
    ],
    excludes=["matplotlib", "tkinter", "PIL"],
)
# 桥和模型只处理静态 PNG，不读取视频。OpenCV 的默认 hook 还会收集视频解码插件。
analysis.binaries = [
    entry for entry in analysis.binaries
    if not Path(entry[0]).name.lower().startswith("opencv_videoio_ffmpeg")
]
exe = EXE(
    PYZ(analysis.pure), analysis.scripts, analysis.binaries, analysis.datas, [],
    name="DotAbyssAgent", icon=str(root / "build/pyinstaller/icon.ico"),
    console=False, upx=False,
)

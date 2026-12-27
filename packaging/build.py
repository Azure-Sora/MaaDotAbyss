"""本地、CI 共用的 Windows 单文件构建与启动检查。"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "build" / "pyinstaller"
NAME = "DotAbyssAgent"


def build(out: Path):
    WORK.mkdir(parents=True, exist_ok=True)
    icon = WORK / "icon.ico"
    with Image.open(ROOT / "packaging/icon.png") as img:
        img.save(icon, sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--distpath", str(out),
        "--workpath", str(WORK / "work"), str(ROOT / "packaging/windows.spec")
    ], cwd=ROOT, check=True)
    return out / (NAME + ".exe")


def verify(exe: Path):
    with tempfile.TemporaryDirectory(prefix="DotAbyss-smoke-") as tmp:
        env = dict(os.environ, DOTABYSS_LOCAL_DIR=tmp, DOTABYSS_GAME_DIR=tmp,
                   QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software",
                   QML_DISABLE_DISK_CACHE="1")
        env.pop("PYTHONPATH", None)
        subprocess.run([str(exe), "--smoke-test"], check=True, timeout=90, cwd=tmp, env=env)
        if (Path(tmp) / "ctl.json").exists():
            raise RuntimeError("启动检查不应运行控制服务")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", default="local")
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    if not re.fullmatch(r"[\w.-]+", args.version):
        parser.error("版本名只允许字母、数字、下划线、点、连字符")
    out = args.out.resolve()
    exe = build(out)
    verify(exe)
    # 发布包严格按文件白名单组装，避免收进已有 dist/.local 或游戏文件。
    archive = out / f"{NAME}-{args.version}-win64.zip"
    with ZipFile(archive, "w", ZIP_DEFLATED, compresslevel=3) as package:
        for path in (exe, ROOT / "bridge/dist/DotAbyssBridge.dll",
                     ROOT / "packaging/README.txt", ROOT / "LICENSE"):
            package.write(path, path.name)
    print(f"Verified {exe} ({exe.stat().st_size / 2**20:.1f} MiB)")
    print(archive)


if __name__ == "__main__":
    main()

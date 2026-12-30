"""本地、CI 共用的 Windows 单文件构建与启动检查。"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from importlib.metadata import distribution
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image
from PyInstaller.archive.readers import CArchiveReader

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "build" / "pyinstaller"
NAME = "MaaDotAbyss"


def clean_env():
    # 防止 Qt 从用户 PATH 上的其他应用中收进一套无关的 OpenSSL 或插件。
    env = dict(os.environ)
    for key in ("PYTHONPATH", "PYTHONHOME", "MAAFW_BINARY_PATH", "QT_PLUGIN_PATH",
                "QT_QPA_PLATFORM_PLUGIN_PATH", "QML_IMPORT_PATH", "QML2_IMPORT_PATH"):
        env.pop(key, None)
    env["PATH"] = os.pathsep.join((str(Path(env["WINDIR"]) / "System32"), env["WINDIR"]))
    return env


def build(out: Path, version: str):
    WORK.mkdir(parents=True, exist_ok=True)
    # 正式包以发布标签为准。本地构建沿用源码的基线版本。
    if re.fullmatch(r"v?\d+\.\d+\.\d+", version):
        version = version.removeprefix("v")
    else:
        sys.path.insert(0, str(ROOT))
        from dotabyss_agent import __version__
        version = __version__
    (WORK / "release-version.txt").write_text(version, encoding="ascii")
    icon = WORK / "icon.ico"
    with Image.open(ROOT / "packaging/icon.png") as img:
        img.save(icon, sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
    # Brand.qml 只读取 128px。复用 ICO 的最大帧，保留原有资源路径和高清源文件。
    with Image.open(icon) as img:
        img.save(WORK / "icon.png")
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--distpath", str(out),
        "--workpath", str(WORK / "work"), str(ROOT / "packaging/windows.spec")
    ], cwd=ROOT, check=True, env=clean_env())
    return out / (NAME + ".exe")


def report_size(exe: Path):
    """按单文件内的实际压缩长度统计。Python 模块归入 PYZ，包含启动器的余量单列。"""
    size = exe.stat().st_size
    archive = CArchiveReader(str(exe))
    groups = Counter()
    files = set()
    for key, item in archive.toc.items():
        name = key.replace("\\", "/")
        files.add(name)
        root = name.split("/", 1)[0]
        if root in ("PySide6", "shiboken6"):
            group = "Qt / PySide6"
        elif root == "maa":
            group = "Maa native"
        elif root in ("numpy", "numpy.libs"):
            group = "NumPy / BLAS"
        elif root == "cv2":
            group = "Standalone OpenCV"
        elif name.startswith(("dotabyss_agent/assets/", "packaging/")):
            group = "Images"
        elif name.endswith(".pyz"):
            group = "Python modules"
        else:
            group = "Other libraries and data"
        groups[group] += item[1]
    groups["Launcher and archive metadata"] = size - sum(groups.values())
    print(f"{exe} ({size / 2**20:.2f} MiB)")
    for name, length in groups.most_common():
        print(f"  {name:32} {length / 2**20:6.2f} MiB  {length / size:5.1%}")
    return files


def verify(exe: Path):
    files = report_size(exe)
    archive = CArchiveReader(str(exe))
    stamp = "dotabyss_agent/release-version.txt"
    if stamp not in files or archive.extract(os.path.normpath(stamp)) != (WORK / "release-version.txt").read_bytes():
        raise RuntimeError("更新检测所需的发布版本与构建版本不一致")
    if "PySide6/plugins/platforms/qwindows.dll" not in files:
        raise RuntimeError("缺少 Windows 窗口插件，离屏测试无法覆盖此错误")
    with tempfile.TemporaryDirectory(prefix="MaaDotAbyss-smoke-") as tmp:
        env = dict(clean_env(), DOTABYSS_LOCAL_DIR=tmp, DOTABYSS_GAME_DIR=tmp,
                   QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software",
                   QML_DISABLE_DISK_CACHE="1")
        subprocess.run([str(exe), "--smoke-test"], check=True, timeout=90, cwd=tmp, env=env)
        if (Path(tmp) / "ctl.json").exists():
            raise RuntimeError("启动检查不应运行控制服务")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", default="local")
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    parser.add_argument("--inspect", type=Path, nargs="+", metavar="EXE",
                        help="仅统计已有单文件程序的压缩体积，不运行或重新构建")
    args = parser.parse_args()
    if args.inspect:
        for path in args.inspect:
            report_size(path)
        return
    if not re.fullmatch(r"[\w.-]+", args.version):
        parser.error("版本名只允许字母、数字、下划线、点、连字符")
    out = args.out.resolve()
    exe = build(out, args.version)
    verify(exe)
    # 发布包严格按文件白名单组装，避免收进已有 dist/.local 或游戏文件。
    archive = out / f"{NAME}-{args.version}-win64.zip"
    with ZipFile(archive, "w", ZIP_DEFLATED, compresslevel=3) as package:
        for path in (exe, ROOT / "bridge/dist/DotAbyssBridge.dll",
                     ROOT / "packaging/README.txt", ROOT / "LICENSE"):
            package.write(path, path.name)
        maa = distribution("MaaFw")
        license_file = next(p for p in maa.files if p.name == "LICENSE.md")
        package.write(maa.locate_file(license_file), "MaaFramework-LICENSE.md")
    print(f"Verified {archive} ({archive.stat().st_size / 2**20:.2f} MiB)")


if __name__ == "__main__":
    main()

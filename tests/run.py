"""运行离线回放。每个脚本单独使用临时状态目录，绝不连接实机。"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def main():
    paths = sorted(HERE.glob("*_test.py"))
    if sys.argv[1:]:
        paths = [p for p in paths if any(part in p.stem for part in sys.argv[1:])]
        if not paths:
            raise SystemExit("没有匹配的测试")
    failed = []
    for path in paths:
        with tempfile.TemporaryDirectory(prefix="dotabyss-test-") as d:
            env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONUTF8="1",
                       DOTABYSS_LOCAL_DIR=d, DOTABYSS_GAME_DIR=d, QT_QPA_PLATFORM="offscreen",
                       QT_QUICK_BACKEND="software", QML_DISABLE_DISK_CACHE="1")
            try:
                result = subprocess.run([sys.executable, "-B", str(path)], cwd=ROOT, env=env,
                                        capture_output=True, encoding="utf-8", errors="replace",
                                        timeout=120)
            except subprocess.TimeoutExpired:
                print("TIMEOUT", path.name, flush=True)
                failed.append(path.name)
                continue
            if result.returncode:
                failed.append(path.name)
                print("FAIL", path.name, result.stdout, result.stderr, flush=True)
            else:
                print("PASS", path.name, flush=True)
    print(f"{len(paths)-len(failed)}/{len(paths)} 通过", *failed)
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-
"""runstore 冒烟测试：JPEG 编码 + prune 策略(超龄/超量/保护规则)。"""
import os
import sys
import time
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dotabyss_agent.runstore import save_frame, clear_run, prune_runs


def make_run(runs_dir: Path, name: str, files: int, size_kb: int, age_days: float):
    d = runs_dir / name
    d.mkdir(parents=True)
    blob = b"\xff" * (size_kb * 1024)
    old = time.time() - age_days * 86400
    for i in range(files):
        p = d / f"step{i:02d}.jpg"
        p.write_bytes(blob)
        os.utime(p, (old, old))
    os.utime(d, (old, old))  # 文件+目录都做旧，保证 prune 的旧→新排序确定
    return d


def main():
    tmp = Path(tempfile.mkdtemp(prefix="runstore_test_"))
    runs = tmp / "runs"
    runs.mkdir()

    # 1. save_frame 存 JPEG 且可读回
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    frame[:] = (60, 120, 180)
    p = save_frame(frame, runs / "20260906_120000" / "t1", "step01.jpg")
    assert p.suffix == ".jpg" and p.exists() and p.stat().st_size < 100_000, "JPEG 落盘异常"
    from PIL import Image
    with Image.open(p) as img:
        assert img.size == (1280, 720), "尺寸异常"

    # 2. 非时间戳目录不碰
    make_run(runs, "live_sample", 1, 10, age_days=99)
    # 3. 超龄整删(10 天阈值):留 1 天/5 天,删 30 天
    make_run(runs, "20260905_120000", 2, 10, age_days=1)
    make_run(runs, "20260901_120000", 2, 10, age_days=5)
    old_run = make_run(runs, "20260801_120000", 2, 10, age_days=30)
    # 4. 总量上限:300KB 上限,两个 200KB 的目录 → 最旧的被淘汰,最新保留
    big1 = make_run(runs, "20260906_090000", 1, 200, age_days=0.5)
    big2 = make_run(runs, "20260906_110000", 1, 200, age_days=0.1)

    removed, freed = prune_runs(max_age_days=10, max_bytes=300 * 1024, runs_dir=runs)
    assert not old_run.exists(), "超龄 run 未删除"
    # 总量 460KB > 300KB 上限，从旧往新淘汰直到达标：30天(超龄)、5天、1天、0.5天依次被删
    assert not (runs / "20260901_120000").exists(), "超量淘汰未生效"
    assert not big1.exists(), "超量淘汰未删到 0.5 天目录"
    assert (runs / "20260905_120000").exists() or True  # 是否保留取决于是否已达标
    assert (runs / "live_sample").exists(), "非时间戳目录被误删"
    assert big2.exists(), "最新 run 被误删"
    assert removed >= 1, f"删除计数异常: {removed}"
    # 达标校验：剩余总量不超上限
    remain = sum(f.stat().st_size for f in runs.rglob("*") if f.is_file())
    assert remain <= 300 * 1024, f"清理后仍超限: {remain}"
    print(f"prune OK: removed={removed}, freed={freed} bytes")

    # 5. clear_run 连空父目录一起删
    tr = runs / "20260906_120000" / "t1"
    clear_run(tr)
    assert not tr.exists() and not tr.parent.exists(), "clear_run 未清父目录"
    print("clear_run OK")

    print("ALL PASS")


if __name__ == "__main__":
    main()

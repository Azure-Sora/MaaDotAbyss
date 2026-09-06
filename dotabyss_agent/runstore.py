"""run 产物存储：统一截图编码与保留策略。

runs/ 下的截图定位是运行日志（排查用），锚点等资产在 tasks/flows/anchors：
- 日志截图一律 JPEG（1280x720 PNG 约 1.6MB → JPEG 约 0.2MB）；record/teach 的
  pre 帧同走 JPEG，generate_flow 按 record.json 里记录的相对路径读图，不关心扩展名
- 保留策略：时间戳目录按「超龄整删 + 总量上限从最旧淘汰」，非时间戳条目
  （live_sample 等手工调试目录）不碰
"""
import re
import shutil
import time
from pathlib import Path

import numpy as np
from PIL import Image

from .config import RUNS_DIR, RUN_JPEG_QUALITY, RUN_MAX_BYTES, RUN_RETENTION_DAYS

_TS_RE = re.compile(r"^\d{8}_\d{6}$")


def save_frame(frame: np.ndarray, run_dir: Path, name: str) -> Path:
    """BGR ndarray 存为 JPEG；name 需带 .jpg 后缀。"""
    run_dir.mkdir(parents=True, exist_ok=True)
    path = run_dir / name
    Image.fromarray(frame[:, :, ::-1]).save(path, quality=RUN_JPEG_QUALITY)
    return path


def clear_run(run_dir: Path) -> None:
    """成功 run 收尾：run_dir 里只有截图日志，整删；空的父时间戳目录一并删。"""
    shutil.rmtree(run_dir, ignore_errors=True)
    try:
        run_dir.parent.rmdir()
    except OSError:
        pass


def prune_runs(max_age_days: float = RUN_RETENTION_DAYS,
               max_bytes: int = RUN_MAX_BYTES,
               runs_dir: Path = RUNS_DIR) -> tuple[int, int]:
    """按「保留天数 + 总量上限」清理 runs；返回（删除目录数，释放字节）。

    只处理时间戳命名的顶层目录，手工目录不动；正在写入的最新目录永不删。
    单条清理失败就跳过，绝不影响正常流程。
    """
    if not runs_dir.is_dir():
        return 0, 0
    cutoff = time.time() - max_age_days * 86400
    entries = []
    for entry in runs_dir.iterdir():
        if not entry.is_dir() or not _TS_RE.match(entry.name):
            continue
        try:
            newest_mtime = entry.stat().st_mtime
            size = 0
            for f in entry.rglob("*"):
                if f.is_file():
                    st = f.stat()
                    size += st.st_size
                    newest_mtime = max(newest_mtime, st.st_mtime)
            entries.append((entry, newest_mtime, size))
        except OSError:
            continue
    if not entries:
        return 0, 0
    entries.sort(key=lambda e: e[1])           # 旧 → 新
    newest = entries[-1][0]
    total = sum(size for _, _, size in entries)
    removed = freed = 0
    for entry, mtime, size in entries:
        if entry is newest:
            break
        if mtime < cutoff or total > max_bytes:
            shutil.rmtree(entry, ignore_errors=True)
            total -= size
            removed += 1
            freed += size
        else:
            break                               # 已超龄/超量的只可能在更旧的条目里
    return removed, freed

"""MaaDotAbyss 日常与深渊助手。"""

from pathlib import Path

_stamp = Path(__file__).with_name("release-version.txt")
__version__ = _stamp.read_text(encoding="ascii").strip() if _stamp.is_file() else "1.2.2"

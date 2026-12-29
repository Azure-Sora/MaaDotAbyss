"""深渊商店页勘探：游戏停在商店弹窗时 dump UI 树+截图，供分析购买逻辑。

用法:
  python tools/abyss_shop_probe.py dump
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dotabyss_agent.config import LOCAL_DIR
from dotabyss_agent.device_bridge import BridgeDevice  # noqa: E402

DUMP = LOCAL_DIR / "debug/shop_probe"


def main() -> None:
    dev = BridgeDevice()
    tree = dev.ui_tree(max_nodes=30000)
    DUMP.mkdir(parents=True, exist_ok=True)
    base = DUMP / f"shop_{time.strftime('%H%M%S')}"
    base.with_suffix(".tree.json").write_text(
        json.dumps(tree, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        from dotabyss_agent.control import save_frame
        save_frame(dev.screenshot(), base.with_suffix(".png"))
    except Exception as e:
        print(f"[dump] 截图失败: {e}")
    print(base)


if __name__ == "__main__":
    main()

"""在深渊地图页只读导出房间及道路，调用正式解析器。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dotabyss_agent.abyss_ui import read_map
from dotabyss_agent.config import LOCAL_DIR
from dotabyss_agent.device_bridge import BridgeDevice


def main():
    tree = BridgeDevice().ui_tree(canvas="MapCanvas", max_nodes=30000)
    data = read_map(tree)
    out = LOCAL_DIR / "debug"
    out.mkdir(parents=True, exist_ok=True)
    for name, value in (("abyss_map_ui", tree), ("abyss_rooms", data)):
        (out / f"{name}.json").write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(data['rooms'])} 个房间，{len(data['roads'])} 条道路，已保存到 {out}")


if __name__ == "__main__":
    main()

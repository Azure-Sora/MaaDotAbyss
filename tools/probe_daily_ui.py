"""读取当前游戏按钮和文本。--shot 保存截图，只有明确指定 --click 时才点击。"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotabyss_agent.control import save_frame
from dotabyss_agent.device_bridge import BridgeDevice
from dotabyss_agent.ui_tree import collect_buttons, wait_transition_done, walk


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shot", metavar="FILE.png")
    parser.add_argument("--click", metavar="BUTTON_PATH")
    args = parser.parse_args()
    device = BridgeDevice()
    if args.click:
        print("click", device.click_by_path(args.click))
        if not wait_transition_done(device):
            raise SystemExit("转场未结束")
    if args.shot:
        print("screenshot", save_frame(device.screenshot(), args.shot))
    tree = device.ui_tree(max_nodes=30000)
    print("scene", tree.get("scene"))
    for b in collect_buttons(tree):
        if "/Engine/" not in b["path"]:
            print("Y" if b["interactable"] else "n", b["path"], "|", b["text"][:24])
    for canvas in tree.get("canvases", []):
        print("----", canvas.get("name"), "----")
        for node, visible in walk(canvas):
            if visible and node.get("text"):
                print(node.get("name"), node.get("screen"), str(node["text"])[:80])


if __name__ == "__main__":
    main()

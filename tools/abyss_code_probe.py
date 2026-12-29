"""深渊持有代码浮层勘探：点开右侧 アビスコード 按钮，dump 浮层树+截图，供续局恢复持码数设计。

只点 アビスコード 按钮与其关闭按钮，不碰房间不推进。

用法（游戏停在深渊地图内）:
  python tools/abyss_code_probe.py            # 点开→dump→自动关闭→核验回图
  python tools/abyss_code_probe.py --keep     # 点开后停住等回车（人工翻页看），回车后关闭
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dotabyss_agent.abyss import _scene, _walk_all  # noqa: E402
from dotabyss_agent.config import LOCAL_DIR
from dotabyss_agent.device_bridge import BridgeDevice  # noqa: E402

DUMP = LOCAL_DIR / "debug/code_probe"


def dump(device, tag: str):
    DUMP.mkdir(parents=True, exist_ok=True)
    tree = device.ui_tree(max_nodes=30000)
    base = DUMP / f"{time.strftime('%H%M%S')}_{tag}"
    base.with_suffix(".tree.json").write_text(
        json.dumps(tree, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        from dotabyss_agent.control import save_frame
        save_frame(device.screenshot(), base.with_suffix(".png"))
    except Exception as e:
        print(f"  [dump] 截图失败: {e}")
    print(f"== dump {base.name}")
    return tree


def subtree_texts(n):
    yield n
    for c in n.get("children", []):
        yield from subtree_texts(c)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()
    d = BridgeDevice()
    scene = _scene(d)
    print(f"scene={scene}")
    if scene != "Nether":
        raise SystemExit(f"请停在深渊地图（Nether），当前场景: {scene or '未知'}")

    tree = dump(d, "map")
    # 1) 找アビスコード侧边按钮：带 button 的节点，子树文本含 アビスコード
    target = None
    for n in _walk_all(tree):
        if "button" not in n:
            continue
        txt = "|".join(t for t in ((x.get("text") or "").strip()
                                   for x in subtree_texts(n)) if t)
        if "アビスコード" in txt:
            target = (n["name"], n["button"]["path"], txt)
            break
    if not target:
        raise SystemExit("地图上未找到 アビスコード 按钮")
    print(f"按钮: {target[0]}  文本: {target[2]}  path: {target[1]}")

    d.click_by_path(target[1])
    time.sleep(2.0)
    otree = dump(d, "overlay")

    # 2) 浮层结构速览：全部带 text 的节点（名字+文本），及全部 button
    print("---- 文本节点 ----")
    for n in _walk_all(otree):
        t = (n.get("text") or "").strip()
        if t:
            print(f"TXT {n['name']}: {t}")
    print("---- 按钮 ----")
    for n in _walk_all(otree):
        if "button" in n:
            print(f"BTN {n['name']}  interactable={n['button'].get('interactable')}  "
                  f"path={n['button']['path']}")

    if args.keep:
        input("-- 浮层停留中，翻完页按回车继续 --")
        otree = dump(d, "overlay_after")

    # 3) 关闭：优先自带关闭按钮
    closed = False
    for n in _walk_all(otree):
        if "button" not in n:
            continue
        if n["name"] in ("Button_Close", "Popup_Close", "FullScreenCloseButton") \
                and n["button"].get("interactable", True):
            print(f"关闭: {n['name']}")
            d.click_by_path(n["button"]["path"])
            closed = True
            break
    if not closed:
        print("未找到关闭按钮，留人工处理")
        return
    time.sleep(2.0)
    print(f"关闭后 scene={_scene(d)}")


if __name__ == "__main__":
    main()

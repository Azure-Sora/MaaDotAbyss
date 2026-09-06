"""日常任务改造的 UI 探针：读当前场景全部按钮与文本。用法:
python poc/probe_daily_ui.py            # 只读
python poc/probe_daily_ui.py <path>    # 点击后读
"""
import sys
import time

sys.path.insert(0, ".")

from dotabyss_agent.device_select import get_device
from dotabyss_agent.macros import click_path, collect_buttons, collect_texts, scene, walk

d, _ = get_device()
if len(sys.argv) > 1:
    ok = click_path(d, sys.argv[1])
    print("click", ok)
    time.sleep(1.5)
t = d.ui_tree(max_nodes=30000)
print("scene", t.get("scene") or scene(d))
for b in collect_buttons(t):
    if "/Engine/" in b["path"]:
        continue
    print("Y" if b["interactable"] else "n", b["path"], "|", b["text"][:24])
print("---- texts ----")
for n, a in walk(t):
    if a and n.get("text"):
        s = str(n.get("text"))
        if len(s) < 30:
            print(s)

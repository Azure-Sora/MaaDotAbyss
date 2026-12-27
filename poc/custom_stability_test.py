"""教学模式与通用工具回归，包括锚点裁剪和转场屏障。"""
import sys
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotabyss_agent import agent, flowgen
from dotabyss_agent.macros import TransitionTimeout, click_path, wait_transition_done


class TransitionDevice:
    def __init__(self, states):
        self.states = list(states)
        self.polls = 0
        self.clicks = []

    def ui_tree(self, canvas=None, max_nodes=300):
        busy = self.states[min(self.polls, len(self.states) - 1)]
        self.polls += 1
        children = ([{"name": f"n{i}", "children": []} for i in range(6)]
                    if busy else [])
        return {"scene": "Home", "canvases": [{"name": "Transition", "children": children}]}

    def click_by_path(self, path):
        self.clicks.append(path)
        self.polls = 0
        return path


class StaticHomeDevice:
    def __init__(self):
        anchor = cv2.imread("tasks/flows/anchors/common/home_btn.png")
        self.frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        h, w = anchor.shape[:2]
        self.frame[80:80 + h, 80:80 + w] = anchor
        self.taps = 0

    def screenshot(self):
        return self.frame.copy()

    def tap(self, *_args):
        self.taps += 1
        return True


class AutoBrain:
    def decide(self, *_args, **_kwargs):
        return {"thought": "交给程序", "action": "auto", "routine": "test_blocked"}


def check(cond, msg):
    print(("OK  " if cond else "FAIL") + " | " + msg)
    assert cond, msg


def main():
    original_sleep = time.sleep
    time.sleep = lambda *_: None
    try:
        late = TransitionDevice([False, False, False, True, True, False, False])
        check(wait_transition_done(late, timeout=3, poll=0.25, initial=1.5, quiet=0.5),
              "晚启动 Transition 被观察到并等到连续空闲")
        check(late.polls >= 7, f"没有在首次 idle 时提前放行（polls={late.polls}）")

        stuck = TransitionDevice([True])
        check(not wait_transition_done(stuck, timeout=1, poll=0.25, initial=0, quiet=0.5),
              "永久 busy 有界超时")

        guarded = TransitionDevice([False, False, True, True, False, False, False])
        check(click_path(guarded, "Front/Button") and guarded.polls >= 6,
              "click_path 点击后统一等待延迟启动的 Transition")
        blocked = TransitionDevice([True])
        try:
            click_path(blocked, "Front/Button")
            check(False, "点击前永久 busy 应熔断")
        except TransitionTimeout:
            check(not blocked.clicks, "点击前永久 busy 熔断且未发出输入")

        # 录制帧和回放帧相同会令所有候选近乎满分；应选最小稳定模板而非首个 150x75。
        rng = np.random.default_rng(7)
        arr = rng.integers(0, 256, (160, 240, 3), dtype=np.uint8)
        best = flowgen._best_candidate(Image.fromarray(arr[:, :, ::-1]), 120, 80, arr)
        check(best[2:4] == (64, 32), f"同分时选择最小候选，实际 {best[2:4]}")

        old_agent_run_dir = agent.RUNS_DIR
        old_blocked_routine = agent.ROUTINES.get("test_blocked")
        agent.RUNS_DIR = Path(tempfile.mkdtemp(prefix="daily_stability_"))

        def raise_transition(*_args, **_kwargs):
            raise TransitionTimeout("post-click transition stuck")

        agent.ROUTINES["test_blocked"] = raise_transition
        blocked_result = agent.run_task(
            {"id": "blocked", "name": "blocked", "prompt": "", "exit_condition": ""},
            StaticHomeDevice(), AutoBrain(), update_knowledge=False, log=lambda *_: None,
        )
        check(blocked_result["status"] == "blocked" and blocked_result["steps"] == 1,
              "auto 的 TransitionTimeout 直接 task blocked，不再请求 LLM 接管")
        agent.RUNS_DIR = old_agent_run_dir
        if old_blocked_routine is None:
            agent.ROUTINES.pop("test_blocked", None)
        else:
            agent.ROUTINES["test_blocked"] = old_blocked_routine
    finally:
        time.sleep = original_sleep

    print("\nALL PASS")


if __name__ == "__main__":
    main()

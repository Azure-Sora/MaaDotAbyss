"""三项日常修复的无游戏回归：fast routine 路由、锚点裁剪、Transition barrier。"""
import sys
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotabyss_agent import agent, flowgen, runner
from dotabyss_agent.daily_routines import claim_gifts, claim_idle_reward, claim_missions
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


class FastDevice:
    def bring_to_front(self):
        pass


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


class BombBrain:
    def __getattr__(self, name):
        raise AssertionError(f"fast routine 不应调用 Brain.{name}")


class AutoBrain:
    def decide(self, *_args, **_kwargs):
        return {"thought": "交给程序", "action": "auto", "routine": "test_blocked"}


class IdleDevice:
    def __init__(self, equipment_full=False):
        anchor = cv2.imread("tasks/flows/anchors/common/home_btn.png")
        self.home = np.zeros((720, 1280, 3), dtype=np.uint8)
        h, w = anchor.shape[:2]
        self.home[80:80 + h, 80:80 + w] = anchor
        self.reward = np.full_like(self.home, 80)
        self.state = "home"
        self.equipment_full = equipment_full
        self.clicked = []

    def screenshot(self):
        return (self.home if self.state == "home" else self.reward).copy()

    def ui_tree(self, canvas=None, max_nodes=4000):
        if canvas == "Transition":
            return {"scene": "Home", "canvases": [{"name": "Transition", "children": []}]}
        kids = []
        if self.state == "disassemble":
            kids.append({"name": "Button_Confirm", "text": "分解する", "children": [],
                         "button": {"path": "Front/AutoDisassembly/Button_Confirm",
                                    "interactable": True}})
        elif self.state == "close":
            kids.append({"name": "Popup_Close", "children": [],
                         "button": {"path": "Front/DisassemblyReward/Popup_Close",
                                    "interactable": True}})
        return {"scene": "Home", "canvases": [{"name": "Front", "children": kids}]}

    def tap(self, x, y):
        self.clicked.append((x, y))
        if self.state != "home":
            return False
        self.state = "result"
        return True

    def skip_page(self):
        self.clicked.append("skip")
        self.state = "disassemble" if self.equipment_full else "home"
        return "FullScreen"

    def click_by_path(self, path):
        self.clicked.append(path)
        if self.state == "home" and path.endswith("Button_RewardsBox"):
            self.state = "result"
        elif self.state == "disassemble":
            self.state = "close"
        elif self.state == "close":
            self.state = "home"
        return path

    def wait_settled(self, _ref, **_kwargs):
        return self.screenshot()

    @staticmethod
    def diff_ratio(a, b):
        d = np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=2)
        return float((d > 12).mean())


class GiftDevice:
    """claim_gifts 的状态机：红点→开盒→一括→OK→关盒回主页。"""

    def __init__(self, has_gift=True):
        anchor = cv2.imread("tasks/flows/anchors/common/home_btn.png")
        self.frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        h, w = anchor.shape[:2]
        self.frame[80:80 + h, 80:80 + w] = anchor
        self.has_gift = has_gift
        self.state = "home"
        self.clicked = []

    def screenshot(self):
        return self.frame.copy()

    def ui_tree(self, canvas=None, max_nodes=30000):
        if canvas == "Transition":
            return {"scene": "Home", "canvases": [{"name": "Transition", "children": []}]}
        btns = []
        if self.state == "home":
            btns.append({"name": "Button_PresentBox", "text": "5" if self.has_gift else "",
                         "button": {"path": "/Home/UICanvas/RootUI/Home/ButtonGroup/Button_PresentBox",
                                    "interactable": True}})
        elif self.state == "box":
            btns.append({"name": "Button_Confirm", "text": "一括受け取り",
                         "button": {"path": "Front/PopupService/Popup_PresentBox(Clone)/"
                                            "Box/Contents/Popup_ButtonSet2/Button_Confirm",
                                    "interactable": True}})
        elif self.state == "received":
            btns.append({"name": "Button_Confirm", "text": "OK",
                         "button": {"path": "Front/PopupService/Popup_Confirm_Received(Clone)/"
                                            "Box/Contents/Popup_ButtonSet/Button_Confirm",
                                    "interactable": True}})
        return {"scene": "Home", "canvases": [{"name": "Front", "children": btns}]}

    def click_by_path(self, path):
        self.clicked.append(path)
        if self.state == "home":
            self.state = "box"
        elif self.state == "box":
            self.state = "received"
        else:
            self.state = "home"
        return path

    def wait_settled(self, _ref, **_kwargs):
        return self.screenshot()

    @staticmethod
    def diff_ratio(a, b):
        return 0.0


class MissionDevice:
    """claim_missions：开浮层→一括→OK(升级浮层)→一括灰→关闭回主页。"""

    def __init__(self):
        anchor = cv2.imread("tasks/flows/anchors/common/home_btn.png")
        self.frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        h, w = anchor.shape[:2]
        self.frame[80:80 + h, 80:80 + w] = anchor
        self.state = "home"
        self.bulk_rounds = 0
        self.clicked = []

    def screenshot(self):
        return self.frame.copy()

    def ui_tree(self, canvas=None, max_nodes=30000):
        if canvas == "Transition":
            return {"scene": "Home", "canvases": [{"name": "Transition", "children": []}]}
        kids = []
        if self.state == "received":
            kids.append({"name": "FullScreenCloseButton", "children": [],
                         "button": {"path": "Front/PopupService/PlayerLvUpStaminaMax(Clone)/"
                                            "Box/Parent/FullScreenCloseButton",
                                    "interactable": True}})
        elif self.state == "mission":
            kids.append({"name": "Button_BulkReceive", "children": [],
                         "button": {"path": "Home/UICanvas/RootUI/Mission/Right/Anim/"
                                            "Button_BulkReceive",
                                    "interactable": self.bulk_rounds == 0}})
        return {"scene": "Home", "canvases": [{"name": "Front" if self.state == "received"
                                              else "UICanvas", "children": kids}]}

    def click_by_path(self, path):
        self.clicked.append(path)
        if path.endswith("Button_BulkReceive"):
            self.bulk_rounds += 1
            self.state = "received"
        elif path.endswith("FullScreenCloseButton"):
            self.state = "mission"
        elif path.endswith("Button_Back"):
            self.state = "home"
        elif self.state == "home":
            self.state = "mission"
        return path

    def wait_settled(self, _ref, **_kwargs):
        return self.screenshot()

    @staticmethod
    def diff_ratio(a, b):
        return 0.0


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

        normal = claim_idle_reward(IdleDevice(), log=lambda *_: None)
        check(normal["status"] == "done" and normal["actions"] == 2,
              f"挂机常规路径固定两动作完成: {normal}")
        full = claim_idle_reward(IdleDevice(equipment_full=True), log=lambda *_: None)
        check(full["status"] == "done" and full["actions"] == 4,
              f"装备满路径只多处理分解和关闭: {full}")

        no_gift = claim_gifts(GiftDevice(has_gift=False), log=lambda *_: None)
        check(no_gift["status"] == "done" and "无可领礼物" in no_gift["detail"],
              f"主页无礼物红点时 routine 幂等完成: {no_gift}")
        got = claim_gifts(GiftDevice(has_gift=True), log=lambda *_: None)
        check(got["status"] == "done" and got["actions"] == 3,
              f"礼物一键领取三动作完成: {got}")
        miss = claim_missions(MissionDevice(), log=lambda *_: None)
        check(miss["status"] == "done" and miss["claims"] == 1,
              f"任务一键领取含升级浮层收尾: {miss}")

        old_load_tasks = runner.load_tasks
        old_precondition = runner.check_precondition
        old_routine = runner.ROUTINES.get("test_fast")
        runner.load_tasks = lambda: [{"id": "fast", "name": "fast",
                                      "fast_routine": "test_fast", "prompt": "", "exit_condition": ""}]
        runner.check_precondition = lambda *_: (False, "")
        runner.ROUTINES["test_fast"] = lambda *_a, **_k: {
            "status": "done", "actions": 2, "detail": "deterministic"
        }
        result = runner.run_selected(["fast"], _device=FastDevice(), _brain=BombBrain(),
                                     log=lambda *_: None)
        check(result == [{"task": "fast", "status": "done", "steps": 2,
                          "detail": "程序快跑：deterministic"}],
              "任务级 fast_routine 完成后不进入 LLM")
        runner.load_tasks = old_load_tasks
        runner.check_precondition = old_precondition
        if old_routine is None:
            runner.ROUTINES.pop("test_fast", None)
        else:
            runner.ROUTINES["test_fast"] = old_routine

        old_agent_run_dir = agent.RUNS_DIR
        old_blocked_routine = agent.ROUTINES.get("test_blocked")
        agent.RUNS_DIR = Path(tempfile.mkdtemp(prefix="daily_stability_"))

        def raise_transition(*_args, **_kwargs):
            raise TransitionTimeout("post-click transition stuck")

        agent.ROUTINES["test_blocked"] = raise_transition
        blocked_result = agent.run_task(
            {"id": "blocked", "name": "blocked", "prompt": "", "exit_condition": ""},
            IdleDevice(), AutoBrain(), update_knowledge=False, log=lambda *_: None,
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

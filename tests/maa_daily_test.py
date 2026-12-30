"""运行实际 MaaFramework 和内置任务图。只替换游戏桥，不连接游戏。"""
import threading
import unittest
from contextlib import contextmanager
from unittest.mock import Mock, patch

from maa.tasker import Tasker

from daily_stability_test import Device, gift, offer, put, received, reward, screen
from dotabyss_agent import runner
from dotabyss_agent.daily import navigation, rewards
from dotabyss_agent.device_bridge import BridgeError


def home():
    s = screen(home=True)
    put(s.ui, "Home/ButtonGroup/Button_Mission", enabled=True)
    put(s.ui, "Home/ButtonGroup/Button_PresentBox", enabled=True)
    put(s.ui, navigation.ADVENTURE, enabled=True)
    return s


def missions(active=True):
    s = screen()
    put(s.ui, rewards.BULK, enabled=active)
    put(s.ui, "MultiScrollerV")
    put(s.ui, navigation.HOME, enabled=True)
    return s


def chest(state):
    s = home()
    put(put(s.front, rewards.CHEST, enabled=True), state)
    return s


def receipt(exp):
    s = reward("Popup_Rewards", "FullScreenButton")
    put(s.popup, "Box/Contents/ContentsMiddle/Info/Exp/Value", exp)
    return s


@contextmanager
def fast_timeout(node, ms=550):
    """只压缩预期超时的那一次等待，分支和识别仍交给原生 Tasker。"""
    post = Tasker.post_task

    def start(tasker, entry):
        return post(tasker, entry, {node: {"timeout": ms, "rate_limit": 50}})

    with patch.object(Tasker, "post_task", start):
        yield


class MaaDailyTests(unittest.TestCase):
    def run_task(self, device, key="claim_missions", **kwargs):
        logs = []
        results = runner.run_selected([key], _device=device, log=logs.append, **kwargs)
        self.assertTrue(any("MaaFramework" in line for line in logs), logs)
        self.assertEqual(len(results), 1)
        return results[0]

    def test_offer_at_start_and_after_chest(self):
        device = Device(offer(), chest("RewardsCharge"), offer(), receipt("100"), chest("RewardsEmpty"))
        result = self.run_task(device, "claim_idle_reward")
        self.assertEqual(result["status"], "done", result)
        close = "/test/Anim/ButtonSet/Button_Close"
        self.assertEqual(device.actions, [close, "/test/" + rewards.CHEST, close, "/test/FullScreenButton"])

    def test_chest_always_checks_once_regardless_of_icon_or_cap(self):
        for hours, icon in ((12, "RewardsCharge"), (16, "RewardsEmpty"), (20, "Unknown")):
            with self.subTest(hours=hours):
                initial = chest(icon)
                put(initial.front, "Footer/BgL1/Default/TextTime", f"{hours - 1}:58")
                device = Device(initial, receipt("100"), chest("RewardsEmpty"))
                result = self.run_task(device, "claim_idle_reward")
                self.assertEqual(result["status"], "done", result)
                self.assertIn("已收取", result["detail"])
                self.assertEqual(device.actions, ["/test/" + rewards.CHEST, "/test/FullScreenButton"])

    def test_disabled_or_missing_chest_cannot_be_clicked(self):
        disabled = home()
        put(disabled.front, rewards.CHEST, enabled=False)
        for initial in (disabled, home()):
            device = Device(initial)
            with fast_timeout("Idle"):
                result = self.run_task(device, "claim_idle_reward")
            self.assertEqual(result["status"], "blocked", result)
            self.assertFalse(device.actions)

    def test_empty_chest_waits_for_hint_and_continues_without_dismissing_it(self):
        empty = chest("RewardsEmpty")
        hint = screen(modal="Popup_HintBox")
        put(hint.popup, "Text", "探索報酬は14分後に受け取れるようになります。")
        device = Device(empty, empty, missions(False), home())
        # 点击后主页可能还没更新。提示会自行消失，不应该点击提示或再次点箱子。
        frames = iter([empty.tree] * 5 + [hint.tree] * 4)
        read = device.ui_tree
        device.ui_tree = lambda **kw: next(frames, empty.tree) if len(device.actions) == 1 else read(**kw)
        results = runner.run_selected(["claim_idle_reward", "claim_missions"],
                                      _device=device, log=lambda _: None)
        self.assertEqual([r["status"] for r in results], ["done", "done"], results)
        self.assertIn("14 分钟后可领取", results[0]["detail"])
        self.assertEqual(results[0]["steps"], 1)
        self.assertEqual([p.split("/")[-1] for p in device.actions],
                         ["Button_RewardsBox", "Button_Mission", "Button_Home"])

    def test_no_chest_response_or_unrelated_hint_never_counts_as_claim(self):
        hint = screen(modal="Popup_HintBox")
        put(hint.popup, "Text", "其他提示")
        for after in (chest("RewardsEmpty"), hint, screen(modal="Popup_Confirm_Purchase")):
            device = Device(chest("RewardsEmpty"), after)
            with fast_timeout("OpenChest"):
                result = self.run_task(device, "claim_idle_reward")
            self.assertEqual(result["status"], "blocked", result)
            self.assertEqual(device.actions, ["/test/" + rewards.CHEST])

    def test_chest_numbers_change_before_receipt_closes(self):
        # 第一次确认后 EXP 还在变化，宝箱不能重复打开。退出后继续下一项。
        empty = chest("RewardsEmpty")
        device = Device(chest("RewardsFull"), receipt("0"), receipt("253,248"), empty,
                        gift(0, rewards.LIMITED), gift(0, rewards.PERMANENT), empty)
        results = runner.run_selected(["claim_idle_reward", "claim_gifts"],
                                      _device=device, log=lambda _: None)
        self.assertEqual([r["status"] for r in results], ["done", "done"], results)
        self.assertEqual([p.split("/")[-1] for p in device.actions], [
            "Button_RewardsBox", "FullScreenButton", "FullScreenButton",
            "Button_PresentBox", "Button_Tab", "Popup_Close",
        ])

    def test_resume_chest_receipt_without_opening_chest(self):
        device = Device(receipt("253,248"), chest("RewardsEmpty"))
        result = self.run_task(device, "claim_idle_reward")
        self.assertEqual(result["status"], "done", result)
        self.assertIn("已收取", result["detail"])
        self.assertEqual(device.actions, ["/test/FullScreenButton"])

    def test_chest_never_reopens_or_confirms_another_dialog(self):
        # 领取后的主页尚未刷新、其他遮罩或翻页提示消失时，均不能重发输入。
        missing_next = screen(modal="Popup_Rewards")
        put(missing_next.popup, "FullScreenButton", enabled=True)
        for stale in (chest("RewardsCharge"), reward("Popup_Confirm_Purchase", "FullScreenButton"),
                      missing_next):
            device = Device(receipt("253,248"), stale)
            with fast_timeout("ChestReceipt", 2200):
                result = self.run_task(device, "claim_idle_reward")
            self.assertEqual(result["status"], "blocked", result)
            self.assertEqual(device.actions, ["/test/FullScreenButton"])

    def test_chest_stuck_has_a_limit_and_never_reports_success(self):
        device = Device(receipt("0"), receipt("1"), receipt("2"), receipt("3"))
        with fast_timeout("ChestReceipt", 2200):
            result = self.run_task(device, "claim_idle_reward")
        self.assertEqual(result["status"], "blocked", result)
        self.assertEqual(device.actions, ["/test/FullScreenButton"] * 3)

    def test_native_jump_back_and_return_home(self):
        level = screen(modal="Popup_PlayerLvUpStamina")
        put(level.popup, "Box/Parent/FullScreenCloseButton", enabled=True)
        device = Device(home(), missions(), received(), level, missions(), received(),
                        missions(False), home())
        result = self.run_task(device)
        self.assertEqual(result["status"], "done", result)
        self.assertIn("2 轮", result["detail"])
        self.assertEqual([p.split("/")[-1] for p in device.actions], [
            "Button_Mission", "Button_BulkReceive", "Button_Confirm", "FullScreenCloseButton",
            "Button_BulkReceive", "Button_Confirm", "Button_Home",
        ])

    def test_no_retry_or_click_through_overlay(self):
        bad = screen(modal="Popup_Confirm_Purchase")
        put(bad.popup, rewards.OK, enabled=True)
        put(bad.ui, rewards.BULK, enabled=True)
        for stale in (missions(), bad):
            device = Device(home(), missions(), stale)
            with fast_timeout("TakeMissions"):
                result = self.run_task(device)
            self.assertEqual(result["status"], "blocked", result)
            self.assertIn("TakeMissions", result["detail"])
            self.assertEqual(len(device.actions), 2)

    def test_no_next_batch_until_stock_decreases(self):
        initial = gift(100, rewards.LIMITED)
        device = Device(home(), initial, received(), initial)
        with fast_timeout("GiftReceipt"):
            result = self.run_task(device, "claim_gifts")
        self.assertEqual(result["status"], "blocked", result)
        self.assertEqual(len(device.actions), 3)

    def test_reopen_on_permanent_tab_and_empty_both(self):
        permanent = gift(0, rewards.PERMANENT)
        put(permanent.popup, f"{rewards.LIMITED}/Button_Tab", enabled=True)
        device = Device(home(), permanent, gift(0, rewards.LIMITED), permanent, home())
        result = self.run_task(device, "claim_gifts")
        self.assertEqual(result["status"], "done", result)
        self.assertIn("均为空", result["detail"])
        self.assertEqual(len(device.actions), 4)
        self.assertTrue(device.actions[1].endswith("/Tab_Deadline/Button_Tab"))
        self.assertTrue(device.actions[2].endswith("/Tab_Nondeadline/Button_Tab"))
        self.assertFalse(any(p.endswith(rewards.GIFT_BULK) for p in device.actions))

    def test_transient_disabled_button_does_not_finish_missions(self):
        device = Device(home(), missions(), received(), missions(False), home())
        read = device.ui_tree
        transient = [missions(False).tree]

        def observe(**kwargs):
            if len(device.actions) == 1 and transient:
                return transient.pop()
            return read(**kwargs)

        device.ui_tree = observe
        result = self.run_task(device)
        self.assertEqual(result["status"], "done", result)
        self.assertIn("1 轮", result["detail"])
        self.assertEqual(len(device.actions), 4)

    def test_revalidate_before_action(self):
        device = Device()
        device.ui_tree = Mock(side_effect=[home().tree, home().tree,
                                           screen(modal="Popup_Confirm_Purchase").tree])
        result = self.run_task(device)
        self.assertIn("界面已变化", result["detail"])
        self.assertEqual(result["status"], "blocked")
        self.assertFalse(device.actions)

    def test_action_and_recognition_errors_reach_runner(self):
        device = Device(home())
        device.click_by_path = Mock(side_effect=BridgeError("未收到点击响应"))
        result = self.run_task(device)
        self.assertEqual((result["status"], result["detail"]), ("blocked", "未收到点击响应"))
        device.click_by_path.assert_called_once()
        error = screen(modal="Popup_Error")
        put(error.popup, "Text", "通信エラー")
        device = Device(home(), error)
        result = self.run_task(device)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("网络异常", result["detail"])
        self.assertEqual(len(device.actions), 1)

    def test_stop_while_awaiting_next_node_and_start_again(self):
        stop, waiting = threading.Event(), threading.Event()
        device = Device(home(), screen("Loading"))
        read = device.ui_tree

        def observe(**kwargs):
            if device.actions:
                waiting.set()
            return read(**kwargs)

        device.ui_tree = observe
        result = []
        thread = threading.Thread(target=lambda: result.extend(runner.run_selected(
            ["claim_missions"], _device=device, log=lambda _: None, stop_event=stop)), daemon=True)
        thread.start()
        try:
            self.assertTrue(waiting.wait(5))
        finally:
            stop.set()
            thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(result[0]["status"], "incomplete")
        self.assertEqual(len(device.actions), 1)
        done = Device(home(), missions(False), home())
        self.assertEqual(self.run_task(done)["status"], "done")
        self.assertEqual(len(done.actions), 2)


if __name__ == "__main__":
    unittest.main()

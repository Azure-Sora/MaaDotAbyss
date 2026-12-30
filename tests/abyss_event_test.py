"""事件入场、四门和多轮退场的离线回放，无真实游戏点击。"""
import unittest
from unittest.mock import patch

from abyss_refresh_test import Replay, a, button, map_frame, node
from dotabyss_agent.abyss_modes import AbyssMode

POPUP = "/PopupService/NormalRoot/Popup_NetherEvent(Clone)"
CONFIRM = POPUP + "/Anim/ButtonSet/Button_Confirm"
REWARD = "/PopupService/NormalRoot/Popup_NetherRewards(Clone)/Box/Parent/FullScreenCloseButton"
HINT = "/PopupService/NormalRoot/Popup_HintBoxNetherEvent(Clone)/Anim/FullScreenCloseButton"
DOORS = [("打开智慧之门", "浸食率30上昇"), ("打开力量之门", "HP30%減少"),
         ("打开财富之门", "アビスコイン50個消費"), ("打开生命之门", "特殊なバトル開始")]


def path(i):
    return f"{POPUP}/Anim/Contnet/Choice/Choice{i}/Button"


def result_layer(close=HINT, text="确认后继续", enabled=True):
    return node(close.split("/")[3], button(close, enabled=enabled),
                node("Next", node("Text", text=text)))


def result_frame(*layers):
    tree = map_frame(12, 85, unlocked=False)
    tree["canvases"][1]["children"].extend(layers)
    return tree


def event(cards=DOORS, *, selected=None, hidden=(), disabled=(), skip=False, offset=0):
    """激活的卡槽和卡片内容可以分开加载，未启用的预留卡槽保留在树里。"""
    t = map_frame(12, 50, unlocked=False)
    choices = []
    for i in range(1, 5):
        left = 80 + 300 * (i - 1)
        title, desc = cards[i - 1] if i <= len(cards) else ("模板", "HP50%減少")
        body = node("RootUI",
            node("Selected", active=i == selected),
            node("TitleText", text=title, screen=[left, 344 + offset, left + 220, 458 + offset]),
            node("Text", text=desc, screen=[left, 460 + offset, left + 220, 576 + offset]),
            node("Text", text="HP99%減少", active=False, screen=[left, 460, left + 220, 576]),
            active=i not in hidden)
        choices.append(node(f"Choice{i}", button(path(i), body, enabled=i not in disabled),
                            active=i <= len(cards)))
    popup = node("Popup_NetherEvent(Clone)", node("Choice", *choices),
                 button(CONFIRM, enabled=selected is not None),
                 node("SkipButton", active=skip, button={"path": POPUP + "/SkipButton", "interactable": True}))
    t["canvases"][1]["children"].append(popup)
    return t


class EventDevice(Replay):
    def __init__(self, *steps):
        super().__init__(*steps)
        self.now = 0
        self.first_click = None

    def advance(self, seconds):
        self.now += seconds

    def ui_tree(self, **kwargs):
        step = self.steps[0]
        return step(self.now) if callable(step) else step

    def click_ui(self, x, y):
        if self.first_click is None:
            self.first_click = self.now
        self.click_by_path((x, y))
        return path(1 + (x - 190) // 300) + "/Ray"


class EventTests(unittest.TestCase):
    def setUp(self):
        ctx = patch.object(a, "time")
        self.clock = ctx.start()
        self.addCleanup(ctx.stop)
        self.logs = []
        self.led = AbyssMode.REFRESH.planner.AbyssLedger(12, 50, 1, 286, quota={"rush": 5, "risk": 5})

    def play(self, d):
        self.clock.monotonic.side_effect = lambda: d.now
        self.clock.sleep.side_effect = d.advance
        a._resolve_event(d, self.led, None, log=self.logs.append)

    def test_four_doors_fast_and_delayed(self):
        for delay in (0, 4.2, 12):
            with self.subTest(delay=delay):
                self.led.erosion = 50
                empty = event(hidden=(1, 2, 3, 4))
                ready = event()
                d = EventDevice(lambda t: empty if t < delay else ready, event(selected=1), map_frame(12, 85))
                self.play(d)
                self.assertGreaterEqual(d.first_click, delay)
                self.assertLess(d.first_click, delay + 1.1)
                self.assertEqual(d.clicks, [(190, 401), CONFIRM])
                self.assertEqual((self.led.erosion, self.led.hp_lost_pct, self.led.coins), (80, 0, 286))
                self.assertIn("特殊战斗", self.logs[0])

    def test_reward_then_translated_result(self):
        # 9F 回收物资。选择卡和结果正文仍用日文效果，翻页提示已汉化。
        cards = [("确认\n周围地形", "HP40%減少 アビスコード獲得"),
                 ("回收\n遗留物资", "侵食率10上昇 アビスコイン60獲得"),
                 ("为后来者\n留下物资", "アビスコイン30個消費 アイテム獲得")]
        for prompt in ("确认后继续", "確認して次へ", ""):
            with self.subTest(prompt=prompt):
                reward = event(cards, selected=2)
                reward["canvases"][1]["children"].append(result_layer(REWARD, prompt))
                hint = result_frame(result_layer(text=prompt))
                d = EventDevice(event(cards), event(cards, selected=2), reward, hint, map_frame(9, 70))
                self.led = AbyssMode.REFRESH.planner.AbyssLedger(8, 60, 0, 441, target_floor=10)
                self.play(d)
                self.assertEqual(d.clicks, [(490, 401), CONFIRM, REWARD, HINT])
                self.assertEqual((self.led.erosion, self.led.coins, self.led.hp_lost_pct), (70, 501, 0))

    def test_resume_result_without_replaying_event(self):
        d = EventDevice(result_frame(result_layer()), map_frame(12, 85))
        self.clock.monotonic.side_effect = lambda: d.now
        self.clock.sleep.side_effect = d.advance
        state = a.run_to_floor(d, self.led, log=self.logs.append, max_rooms=0)
        self.assertEqual(state["rooms"], 0)
        self.assertEqual(d.clicks, [HINT])
        self.assertEqual(self.led.erosion, 85)

    def test_prepare_run_restores_codes_after_draining_results(self):
        ready = map_frame(12, 85)
        ready["canvases"][1]["children"].append(button("/Map/Button_AbyssCode"))
        inventory = result_frame(node("Popup_NetherAbyssCodeList(Clone)",
            node("Tab3", node("Selected_Tab")), node("Amount_AbyssCode", node("Text", text="1/10")),
            node("CellView(Clone)", node("AbyssCode", node("AbyssCodeName", node("Text", text="护盾")))),
            node("Text", text="请选择要替换的\n深渊代码。", active=False),
            button(a._CODE_LIST + "Button_Close")))
        d = EventDevice(result_frame(result_layer(REWARD)), result_frame(result_layer()), ready, inventory, ready)
        self.clock.monotonic.side_effect = lambda: d.now
        self.clock.sleep.side_effect = d.advance
        with patch.dict(a.CODE_COLORS):
            led = a.prepare_run(d, AbyssMode.REFRESH, 1, 20, {}, log=self.logs.append)
        self.assertEqual(d.clicks, [REWARD, HINT, "/Map/Button_AbyssCode", a._CODE_LIST + "Button_Close"])
        self.assertEqual((led.levels, led.buffs), ({"护盾": 1}, {"safe": 1}))
        self.assertEqual(led.floor, 12)

    def test_translated_result_waits_for_button_and_exit_animation(self):
        opening = result_frame(result_layer(enabled=False))
        ready = result_frame(result_layer())
        done = map_frame(12, 85)
        d = EventDevice(event(), event(selected=1), lambda t: opening if t < 4 else ready,
                        lambda t: ready if t < 7 else done)
        self.play(d)
        self.assertEqual(d.clicks, [(190, 401), CONFIRM, HINT])
        self.assertGreaterEqual(d.now, 7)

    def test_unknown_popup_or_ambiguous_close_stops(self):
        unknown = node("Popup_Confirm_Purchase(Clone)",
                       button("/Popup_Confirm_Purchase(Clone)/Button_Close"),
                       node("Text", text="确认后继续"))
        duplicate = result_layer()
        duplicate["children"].append(button(HINT))
        for layers in ((result_layer(text="確認して次へ"), unknown), (duplicate,),
                       (result_layer(enabled=False),), (unknown,)):
            self.led.erosion = 50
            d = EventDevice(event(), event(selected=1), result_frame(*layers))
            with self.assertRaises(a.AbyssStop):
                self.play(d)
            self.assertEqual(d.clicks, [(190, 401), CONFIRM])

    def test_door_spends_one_key_without_spending_hp(self):
        cards = [("尝试打开门锁", "<color=#4cf37b>アイテム獲得</color>\r\n<color=#ff8232>ナゾの鍵1個消費</color>"),
                 ("强行撬开门", "アビスコード獲得 HP40%減少"), ("绕过门", "浸食率10減少")]
        d = EventDevice(event(cards), event(cards, selected=1), map_frame(17))
        self.play(d)
        self.assertEqual(d.clicks, [(190, 401), CONFIRM])
        self.assertEqual((self.led.keys, self.led.hp_lost_pct), (0, 0))
        self.assertIn("钥匙-1", self.logs[0])
        d = EventDevice(event(cards, disabled=(1,)), event(cards, selected=3, disabled=(1,)), map_frame(17))
        self.play(d)
        self.assertEqual(d.clicks, [(790, 401), CONFIRM])
        self.assertEqual((self.led.keys, self.led.hp_lost_pct, self.led.erosion), (0, 0, 40))

    def test_no_erosion_for_key_without_a_reachable_chest(self):
        cards = [("观察", "ナゾの鍵1個獲得 浸食率80上昇"), ("拿走逃跑", "アビスコード獲得 HP50%減少"),
                 ("购物", "アイテム獲得 アビスコイン70個消費")]
        plain = ("battle", "event", "shop", "boss")
        chest = ("battle", "treasure", "shop", "boss")
        for target, routes, choice in [
                (20, (plain,), 3), (20, (plain, ("elite", "treasure", "shop", "boss")), 3),
                (20, (plain, chest), 1), (30, (plain,), 1), (20, (("battle",),), 1)]:
            with self.subTest(routes=routes, target=target):
                led = AbyssMode.REFRESH.planner.AbyssLedger(15, 75, 0, 465, target_floor=target)
                d = EventDevice(event(cards), event(cards, selected=choice), map_frame(16))
                self.clock.monotonic.side_effect = lambda: d.now
                self.clock.sleep.side_effect = d.advance
                a.resolve_room(d, a.Candidate("event", 391, 490, 16, routes=routes), led, None,
                               log=self.logs.append)
                self.assertEqual(d.clicks, [(790 if choice == 3 else 190, 401), CONFIRM])
                expected = (395, 0, 75) if choice == 3 else (465, 1, 155)
                self.assertEqual((led.coins, led.keys, led.erosion), expected)
                self.assertEqual((led.floor, led.hp_lost_pct), (16, 0))

    def test_leave_optional_roulette_before_chaos_code(self):
        for label in ("成功確率80%", "成功確率60%", "成功率40％", "成功概率 20%"):
            cards = [("【挑战】\n听天由命", f"<color=#4cf37b>{label}</color>"), ("【撤离】\n就此撤离", "")]
            self.logs.clear()
            d = EventDevice(event(cards), event(cards, selected=2), map_frame(12, 55))
            self.play(d)
            self.assertEqual(d.clicks, [(490, 401), CONFIRM])
            self.assertIn("成功率", self.logs[0])
        # 不把带代价的第二项误当成退出，不用概率规则强制卖血。
        cards[1] = ("穿过火墙", "HP40%減少")
        d = EventDevice(event(cards), event(cards, selected=1), map_frame(12, 55))
        self.play(d)
        self.assertEqual(d.clicks, [(190, 401), CONFIRM])

    def test_direct_chaos_or_battle_or_erosion(self):
        # 8F 实测。第二项曾经直发「恶意连结」让敌方攻击力提高 20%。
        cards = [("帮助\n非法探索者", "特殊なバトル開始"),
                 ("逮捕\n非法探索者", "<color=#ff8232>カオスコード付与</color>"),
                 ("观望\n战斗结果", "<color=#ff8232>浸食率20上昇</color>")]
        d = EventDevice(event(cards), event(cards, selected=3), map_frame(12, 75))
        self.play(d)
        self.assertEqual(d.clicks, [(790, 401), CONFIRM])
        self.assertIn("强制混沌代码", self.logs[0])
        self.assertEqual(self.led.erosion, 70)

    def test_direct_chaos_code_is_not_a_free_exit(self):
        # 刷新版 13F 实测。“停下”直接获得生机崩毁（我方最大生命 -20%），没有三选一。
        cards = [("继续\n照直行走", "特殊なバトル開始"),
                 ("停下\n调查周围", "<color=#ff8232>カオスコード付与</color>")]
        d = EventDevice(event(cards), event(cards, selected=1), {"scene": "ExplorationBattle"})
        with patch.object(a, "resolve_battle") as fight:
            self.play(d)
        self.assertEqual(d.clicks, [(190, 401), CONFIRM])
        self.assertIn("强制混沌代码", self.logs[0])
        fight.assert_called_once()
        # 如另一张不可选，不得误点锁定卡。
        d = EventDevice(event(cards, disabled=(1,)), event(cards, selected=2), map_frame(12, 55))
        self.play(d)
        self.assertEqual(d.clicks, [(490, 401), CONFIRM])

    def test_partial_cards_skip_loading_and_blockers(self):
        empty = event(hidden=(1,))
        loading = event()
        loading["canvases"][1]["children"][0]["active"] = True
        skip = event(skip=True)
        blocked = event()
        blocked["canvases"][1]["children"].append(node("Popup_Confirm_Button2(Clone)"))
        locked = event(disabled=(1, 2, 3, 4))
        ready = event()
        stages = [empty, loading, skip, blocked, locked, ready]
        d = EventDevice(lambda t: stages[min(int(t), 5)], event(selected=1), map_frame(12, 85))
        self.play(d)
        self.assertGreaterEqual(d.first_click, 5.4)
        self.assertEqual(d.clicks, [(190, 401), CONFIRM])

    def test_selected_card_must_match_before_confirmation(self):
        d = EventDevice(event(), event(selected=3))
        with self.assertRaisesRegex(a.AbyssStop, "选中项"):
            self.play(d)
        self.assertEqual(d.clicks, [(190, 401)])
        self.assertEqual(self.led.erosion, 50)

    def test_ray_hits_another_door(self):
        d = EventDevice(event(), event(selected=2))
        def hit(x, y):
            d.click_by_path((x, y))
            return path(2) + "/Ray"
        d.click_ui = hit
        with self.assertRaisesRegex(a.AbyssStop, "未点中"):
            self.play(d)
        self.assertEqual(d.clicks, [(190, 401)])

    def test_resume_selected_door(self):
        d = EventDevice(event(selected=1), map_frame(12, 85))
        self.play(d)
        self.assertEqual(d.clicks, [CONFIRM])

    def test_stuck_popup_stops_without_clicks(self):
        d = EventDevice(event(hidden=(1, 2, 3, 4)))
        with self.assertRaisesRegex(a.AbyssStop, "卡片加载"):
            self.play(d)
        self.assertFalse(d.clicks)
        self.assertLess(d.now, 31)

    def test_exit_movement_is_not_a_new_round(self):
        moving, done = event(offset=14), map_frame(12, 85)
        d = EventDevice(event(), event(selected=1), lambda t: moving if t < 3 else done)
        self.play(d)
        self.assertEqual(d.clicks, [(190, 401), CONFIRM])
        self.assertGreaterEqual(d.now, 3)

    def test_new_round_keeps_free_exit_and_ignores_hidden_template(self):
        cards = [("付出代价", "HP40%減少"), ("离开", "")]
        d = EventDevice(event(), event(selected=1), event(cards), event(cards, selected=2), map_frame(12, 85))
        self.play(d)
        self.assertEqual(d.clicks, [(190, 401), CONFIRM, (490, 401), CONFIRM])
        self.assertEqual(self.led.hp_lost_pct, 0)

    def test_disabled_wisdom_door_is_never_selected(self):
        d = EventDevice(event(disabled=(1, 4)), event(disabled=(1, 4), selected=3), map_frame(12, 55))
        self.play(d)
        self.assertEqual(d.clicks, [(790, 401), CONFIRM])
        self.assertEqual((self.led.coins, self.led.hp_lost_pct), (236, 0))

    def test_text_on_map_does_not_hijack_event_hit(self):
        t = event()
        t["canvases"][1]["children"].insert(0, node("Text", text="打开智慧之门", screen=[1, 2, 9, 8]))
        d = EventDevice(t, event(selected=1), map_frame(12, 85))
        self.play(d)
        self.assertEqual(d.clicks, [(190, 401), CONFIRM])


if __name__ == "__main__":
    unittest.main()

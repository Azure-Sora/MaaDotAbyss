"""刷新版深渊离线回放。python tests/abyss_refresh_test.py，不连接游戏或模型。"""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dotabyss_agent import abyss as a
from dotabyss_agent.abyss_plan import AbyssLedger, pick_debuff, pick_shop_code, ticket_decision
from dotabyss_agent.abyss_ui import read_candidates


def node(name, *children, **kw):
    return dict(name=name, children=list(children), **kw)


def button(path, *children, enabled=True):
    return node(path.split("/")[-1], *children, button=dict(path=path, interactable=enabled))


def frame(*children, scene="Nether", busy=False, loading=False):
    return dict(scene=scene, canvases=[
        node("Transition", *(node("busy") for _ in range(6 if busy else 0))),
        node("Front", node("Loading(Clone)", active=loading), *children)])


def hud(floor=0, erosion=0):
    return node("UICanvas",
                node("StageName", node("Base", node("Text", text=f"{floor}フロア目"))),
                node("Gauge_Abyss", node("Value", text=str(erosion))),
                node("Coin", node("Value", text="300")),
                node("Key", node("Value", text="1")))


def map_frame(floor=0, erosion=0, unlocked=True, **kw):
    t = frame(node("HeaderRoot", node("SubHeader", node("Default",
              node("TextTitle", text="深淵-禁踏領域-")))), **kw)
    t["canvases"] += [hud(floor, erosion), node("MapCanvas", node("Front",
        node("MapFloor_Single_Battle(Clone)", button("/Front/MapFloor_Single_Battle(Clone)/Button",
             enabled=unlocked), screen=[148, 354, 420, 626], pos=[-534, -360], size=[408, 408]),
        node("MapRoad_Fire(Clone)", pos=[-534, -471]),
        node("MapRoad_Fire(Clone)", pos=[-534, -561]),
        node("MapFloor_Single_BattleMiniBoss(Clone)", pos=[-534, -720], size=[408, 408])))]
    return t


class Replay:
    def __init__(self, *steps):
        self.steps = list(steps)
        self.clicks = []

    def ui_tree(self, **kwargs):
        return self.steps[0]

    def click_by_path(self, path):
        self.clicks.append(path)
        self.steps.pop(0)


CARD = "/PartyNether/Box/Layout_Difficulty/Anim/ChoiceBoxL_Difficulty"


def difficulty_page(selected, levels=(1, 2), locked=False, popup=False):
    cards = []
    for i, level in enumerate(levels):
        path = CARD + (f" ({i})" if i else "") + "/Button"
        cards.append(button(path, node("RootUI", node("Selected", active=level == selected),
                                       node("Info", node("TextTitle", text=f"難易度：{level}")),
                                       node("Parts", node("Inactive", active=locked and level == 2)))))
    return frame(*cards, button(a._DIFFICULTY), node("Popup_Error(Clone)", active=popup),
                 scene="PartyNether")


def replacement_frame(old="护盾", stage="list", *, new="减速", hap=True, slots="3/3", pair=None):
    def title(name, negative=False):
        return node("AbyssCodeName", node("Text_Hap" if negative else "Text", text=name))

    def held(name, x, level=0, negative=False):
        target = button("/CellView(Clone)/AbyssCode/Waiting/Button")
        target["screen"] = [x, 260, x + 180, 440]
        return node("AbyssCode", title(name, negative), target,
                    node("AbyssCodeLv", *(node("On") for _ in range(level))))

    cards = node("Popup_AbyssCodeSelect(Clone)", button("/ButtonSet/Button_Confirm"), *(
        node(f"Code_{i}", button(f"/Code_{i}/AbyssCode_{i}"), title(name, True),
             node("TextArea", node("Text", text="敌方防御力上升")), node("PowerUP", node("Value", text="0")))
        for i, name in enumerate([new, "扭曲", "抗性"], 1)))
    if stage == "cards":
        return frame(cards)
    layout = node("Layout_CodeReplace", node("ReplaceDetail_Before", title(old)),
                  node("ReplaceDetail_After", title(new, hap)), button(a._REPLACE_BUTTON),
                  node("Text", text="请选择要替换的深渊代码", active=False))
    popups = [cards, node("Popup_NetherAbyssCodeList(Clone)", layout,
              node("Amount_AbyssCode", node("Text", text=slots)), node("Tab3", node("Selected_Tab")),
              node("CellView(Clone)", held("护盾", 430, 2), held("轻甲", 630), held("旧负面", 830, negative=True)))]
    labels = title(pair or old), title(new, hap)
    if stage == "confirm":
        popups.append(node(a._REPLACE_CONFIRM, *labels, button(a._REPLACE_OK)))
    if stage == "result":
        popups.append(node(a._REPLACED, *labels, node("Text2", text="セーフコード系統減少、ラッシュコード系統上昇"),
                           button(f"/{a._REPLACED}/Box/Parent/FullScreenCloseButton")))
    return frame(*popups)


class RefreshTests(unittest.TestCase):
    def setUp(self):
        clock = patch.object(a, "time").start()
        self.addCleanup(patch.stopall)
        clock.monotonic.side_effect = (i * 0.1 for i in range(10000))
        self.led = AbyssLedger(0, 0, 1, 300)
        self.log = lambda *args: None

    def test_entry(self):
        steps = [frame(button(a._START), scene="NetherTop"),
                 difficulty_page(1),
                 frame(button(a._DEPLOY)), frame(button(a._SKIP)),
                 frame(button(a._USE), node("Text", text="1倍")),
                 frame(button(a._PARTY), node("Text", text="1倍")), map_frame()]
        dev = Replay(*steps)
        a.enter_run(dev, 90, self.log)
        self.assertEqual(dev.clicks, [a._START, a._DIFFICULTY, a._DEPLOY, a._SKIP, a._USE, a._PARTY])
        a.enter_run(dev, log=self.log)
        self.assertEqual(len(dev.clicks), 6)
        for value in ("", "2倍", "3倍"):
            dev = Replay(frame(button(a._USE), node("Text", text=value)))
            with self.assertRaises(a.AbyssStop):
                a._use_ticket(dev, self.log)
            self.assertFalse(dev.clicks)

    def test_difficulty_by_title_and_selected_marker(self):
        for initial, target, levels, expected in [
                (1, 2, (1, 2), [CARD + " (1)/Button"]),
                (2, 1, (1, 2), [CARD + "/Button"]),
                (1, 2, (2, 1), [CARD + "/Button"]),
                (2, 2, (1, 2), []), (1, 1, (1,), [])]:
            with self.subTest(initial=initial, target=target, levels=levels):
                pages = [difficulty_page(initial, levels)]
                if expected:
                    pages.append(difficulty_page(target, levels))
                dev = Replay(*pages, frame(button(a._DEPLOY)), frame(button(a._USE), node("Text", text="1倍")),
                             map_frame())
                a.enter_run(dev, log=self.log, difficulty=target)
                self.assertEqual(dev.clicks, expected + [a._DIFFICULTY, a._DEPLOY, a._USE])
                a.enter_run(dev, log=self.log, difficulty=3-target)
                self.assertEqual(dev.clicks, expected + [a._DIFFICULTY, a._DEPLOY, a._USE])

    def test_difficulty_not_verified_never_confirms(self):
        for page in (difficulty_page(1, (1,)), difficulty_page(1, locked=True),
                     difficulty_page(2, popup=True), difficulty_page(2, (2, 2))):
            dev = Replay(page)
            with self.assertRaises(a.AbyssStop):
                a.enter_run(dev, log=self.log, difficulty=2)
            self.assertFalse(dev.clicks)
        dev = Replay(difficulty_page(1), difficulty_page(1))
        with self.assertRaises(a.AbyssStop):
            a.enter_run(dev, log=self.log, difficulty=2)
        self.assertEqual(dev.clicks, [CARD + " (1)/Button"])
        for invalid in (0, 3, True, "2"):
            with self.assertRaises(a.AbyssStop):
                a.enter_run(Replay(), difficulty=invalid)

    def test_wait_for_loaded_state(self):
        dev = Mock()
        result = frame(button("/Button_Next"), scene="ExplorarionNetherResult")
        code = frame(node("Popup_AbyssCodeSelect(Clone)"), scene="ExplorarionNetherResult")
        dev.ui_tree.side_effect = [result, frame(busy=True), *[
            frame(button("/Button_Next"), scene="ExplorarionNetherResult", loading=True)
            for _ in range(45)], *[code] * 8]
        self.assertIs(a._ready_tree(dev, a._result_state, "奖励"), code)
        dev.click_by_path.assert_not_called()
        with self.assertRaises(a.AbyssStop):
            a._ready_tree(Replay(frame(loading=True)), lambda t: True, "超时", timeout=1)

    def test_entry_closes_completed_mileage_only(self):
        close = "/PopupService/NormalRoot/Popup_MileageResult(Clone)/Box/Popup_Close"
        result = node("Popup_MileageResult(Clone)", button(close),
                      node("Text", text="201個の装備を分解して以下のマイレージ報酬を獲得しました。"),
                      node("TextNote", text="所持している装備の数が上限に達した為自動分解しました。"))
        difficulty = frame(button(a._DIFFICULTY), node("TextTitle", text="難易度：1"))
        dev = Replay(frame(result, scene="NetherTop"), difficulty)
        messages = []
        self.assertIs(a._wait_after_start(dev, a.AbyssMode.REFRESH, messages.append), difficulty)
        self.assertEqual(dev.clicks, [close])
        self.assertIn("201", messages[0])
        confirmation = node("Popup_Confirm(Clone)", button("/Button_Confirm", node("Text", text="分解する")))
        for overlay in [(confirmation,), (result, confirmation), (node("Popup_MileageResult(Clone)", button(close)),),
                        (result, node("Popup_AutoDisassemblyList(Clone)"))]:
            dev = Replay(frame(button(a._DIFFICULTY), *overlay))
            with self.assertRaisesRegex(a.AbyssStop, "分解"):
                a._wait_after_start(dev, a.AbyssMode.REFRESH, self.log)
            self.assertFalse(dev.clicks)

    def test_fast_and_slow_loading(self):
        for delay in (0, 1.2, 4.5, 12):
            now = 0.0

            def advance(seconds):
                nonlocal now
                now += seconds

            a.time.monotonic.side_effect = lambda: now
            a.time.sleep.side_effect = advance
            dev = Mock()
            dev.ui_tree.side_effect = lambda **kwargs: frame(
                button("/Button_Next"), scene="ExplorarionNetherResult", loading=now < delay)
            a._ready_tree(dev, a._result_state, "结算")
            self.assertGreaterEqual(now, delay + 0.3)
            self.assertLess(now, delay + 0.65)
            dev.click_by_path.assert_not_called()

    def test_map(self):
        ready = map_frame(11, 105)
        dev = Mock()
        dev.ui_tree.side_effect = [map_frame(10, unlocked=False), map_frame(999),
                                   map_frame(11, 999999999), *[ready] * 10]
        self.assertIs(a._wait_map_stable(dev), ready)
        c = read_candidates(Replay(ready), 11, self.log)[0]
        self.assertEqual(c.exits, ("elite",))

    def test_end_to_end(self):
        # 逐房走完整控制器，检查目标层恰好等于房间预算时仍完成归还。
        def gate(floor):
            t = map_frame(floor, unlocked=False)
            t["canvases"][1]["children"].append(node("Popup_Comfirm_ExploreContinue_New(Clone)",
                button("/PopupService/Popup_Comfirm_ExploreContinue_New(Clone)/Button"),
                node("Text", text="続行する", screen=[750, 542, 930, 600]),
                node("Text", text="帰還する", screen=[540, 542, 740, 600])))
            return t

        def result(floor):
            return frame(node("Scene_NetherResult", node("ScoreList", node("FloorScore",
                         node("Base", node("Value", text=str(floor)))))), scene="NetherTop")

        class Rooms(Replay):
            def click_ui(self, x, y):
                self.click_by_path((x, y))
                return "/Front/MapFloor_Single_Battle(Clone)/Button"

        for target in (10, 20, 30):
            steps = [map_frame()]
            for floor in range(1, target + 1):
                steps.append(frame(button("/Button_Next"), scene="ExplorarionNetherResult"))
                if floor == 30:
                    steps.append(result(floor))
                elif floor == target:
                    steps.extend([gate(floor), frame(node("Popup_Confirm_Button2(Clone)",
                        node("Text", text="本当に帰還しますか？"),
                        button("/Popup_Confirm_Button2(Clone)/Box/Contents/Popup_ButtonSet2/Button_Confirm"))),
                        result(floor)])
                elif floor % 10 == 0:
                    steps.extend([gate(floor), frame(button(a._USE), node("Text", text="1倍")), map_frame(floor)])
                else:
                    steps.append(map_frame(floor))
            dev = Rooms(*steps)
            self.led.target_floor = target
            r = a.run_to_floor(dev, self.led, max_rooms=target, log=self.log)
            self.assertEqual(r, dict(status="settled", floor=target, rooms=target))
            self.assertEqual(dev.clicks.count(a._USE), target // 10 - 1)
            self.assertEqual(dev.clicks.count((840, 571)), target // 10 - 1)
            self.assertEqual(dev.clicks.count((640, 571)), int(target != 30))
            self.assertEqual(len(dev.steps), 1)

    def test_target_without_gate(self):
        self.led.target_floor = 20
        for floor in (20, 23, 30):
            dev = Replay(map_frame(floor))
            r = a.run_to_floor(dev, self.led, log=self.log)
            self.assertEqual(r["status"], "target_reached")
            self.assertFalse(dev.clicks)
        gate = node("Popup_Comfirm_ExploreContinue_New(Clone)",
                    button("/PopupService/Popup_Comfirm_ExploreContinue_New(Clone)/Button"))
        other = node("Popup_Confirm_Button2(Clone)", button("/PopupService/Popup_Confirm_Button2(Clone)/Button"))
        self.assertFalse(a._gate_present(frame(gate, other)))
        dev = Replay(frame(button(a._USE), node("Text", text="2倍"), node("Text", text="1倍", active=False)))
        with self.assertRaises(a.AbyssStop):
            a._use_ticket(dev, self.log)
        self.assertFalse(dev.clicks)

    def test_gate_after_last_room(self):
        t = map_frame(10, unlocked=False)
        t["canvases"][1]["children"].append(node("Popup_Comfirm_ExploreContinue_New(Clone)",
            button("/PopupService/Popup_Comfirm_ExploreContinue_New(Clone)/Button_Confirm")))
        dev = Replay(t)
        with patch.object(a, "boss_floor_continue") as click:
            r = a.run_to_floor(dev, self.led, log=self.log, max_rooms=0)
            self.assertEqual(r["status"], "rooms_exhausted")
            self.led.target_floor = 10
            r = a.run_to_floor(dev, self.led, log=self.log, max_rooms=0, settle_mode="takeover")
            self.assertEqual(r["status"], "takeover")
            click.assert_not_called()
        self.led.floor, self.led.target_floor = 30, 150
        self.assertEqual(ticket_decision(self.led), "settle")

    def test_shop(self):
        def item(name, price, bag=True):
            return node("List_NetherShop", node("TextName", text=name),
                        node("Text", text=str(price)), node("EquipmentNether", active=bag),
                        button("/List_NetherShop/Button_Price"))
        t = frame(node("Popup_NetherShop(Clone)",
                       node("NetherCoinHeader", node("Coin", node("Value", text="489"))),
                       item("鉴定透镜「装备」", 300, False), item("谜之袋(弓)", 100),
                       item("谜之袋(弓)", 300)))
        offers, coins = a._collect_shop_offers(t)
        self.assertEqual(coins, 489)
        self.assertEqual([o["gold_bag"] for o in offers], [False, False, True])
        def confirm(after):
            return frame(node("Popup_Confirm_NetherShop(Clone)", node("EquipmentNether"),
                              node("Text", text="谜之袋(弓)"), node("ValueBefore", text="489"),
                              node("ValueAfter", text=after)))
        self.assertTrue(a._verify_purchase(confirm("189"), offers[-1], coins))
        self.assertFalse(a._verify_purchase(confirm("389"), offers[-1], coins))
        self.assertFalse(a._verify_purchase(confirm("189"), offers[0], coins))

    def test_shop_reserve_and_upgrade(self):
        self.led.quota = {"safe": 5}
        code = dict(name="护盾", color="safe", code=True, gold_bag=False, sold=False, price=100)
        for coins, allowed in ((299, False), (300, False), (399, False), (400, True)):
            self.led.coins = coins
            self.assertEqual(pick_shop_code([code], self.led) is not None, allowed)
        self.led.carry_cap = 1
        self.led.grant("护盾", "safe")
        self.assertEqual(pick_shop_code([code], self.led), code)
        for other in [dict(code, name="新码"), dict(code, sold=True),
                      dict(code, color=None), dict(code, code=False)]:
            self.assertIsNone(pick_shop_code([other], self.led))
        self.led.grant("护盾", "safe")
        self.led.grant("护盾", "safe")
        self.assertIsNone(pick_shop_code([code], self.led))
        t = frame(node("Popup_Confirm_NetherShop(Clone)", node("AbyssCode"),
                       node("Text", text="护盾"), node("ValueBefore", text="400"),
                       node("ValueAfter", text="300")))
        self.assertTrue(a._verify_purchase(t, code, 400))
        self.assertFalse(a._verify_purchase(t, dict(code, price=101), 400))

    def test_shop_buy_once(self):
        def shop(sold):
            return frame(node("Popup_NetherShop(Clone)",
                node("NetherCoinHeader", node("Coin", node("Value", text="189" if sold else "489"))),
                node("List_NetherShop", node("TextName", text="谜之袋(弓)"),
                     node("EquipmentNether"), node("Text", text="300"), node("SoldOut", active=sold),
                     node("Button_Price", screen=[862, 89, 1050, 369],
                          button=dict(interactable=True, path="/List_NetherShop/Button_Price"))),
                button("/Popup_NetherShop(Clone)/Button_Close")))

        def confirm(after):
            return frame(node("Popup_Confirm_NetherShop(Clone)", node("EquipmentNether"),
                         node("Text", text="谜之袋(弓)"), node("ValueBefore", text="489"),
                         node("ValueAfter", text=str(after)),
                         button("/Popup_Confirm_NetherShop(Clone)/Box/Contents/Popup_ButtonSet2/Button_Confirm")))
        reward = frame(node("Popup_NetherRewards(Clone)", node("Text", text="報酬獲得"),
                            button("/Popup_NetherRewards(Clone)/FullScreenCloseButton")))
        for after in (189, 389):
            dev = Replay(shop(False), confirm(after), reward, shop(True), map_frame(15))
            dev.click_ui = lambda x, y: dev.click_by_path((x, y))
            if after == 189:
                a._resolve_shop(dev, self.led, None, self.log)
                self.assertEqual(self.led.coins, 189)
                self.assertEqual(len(dev.clicks), 4)
                self.assertIn("Button_Confirm", dev.clicks[1])
                self.assertIn("FullScreenClose", dev.clicks[2])
            else:
                with self.assertRaises(a.AbyssStop):
                    a._resolve_shop(dev, self.led, None, self.log)
                self.assertEqual(dev.clicks, [(956, 339)])

    def test_debuff(self):
        # 20 层实测。强化敌方的卡战力变化为零，不能按普通卡战力选择。
        descs = ["战斗开始时，我方全体的最大生命降低【20%】",
                 "战斗开始时，敌方全体的防御力提升【30%】",
                 "战斗开始时，敌方全体的攻击力提升【20%】"]
        self.assertEqual(pick_debuff([dict(desc=d) for d in descs]), 1)
        self.assertEqual(pick_debuff([dict(desc="敵全体の攻撃力が上昇"),
                                      dict(desc="味方全体の攻撃力が低下")]), 1)
        self.assertEqual(pick_debuff([dict(desc=descs[2]), dict(desc=descs[1])]), 1)
        def card(i, desc):
            return node(f"Code_{i}", button(f"/Code_{i}/AbyssCode_{i}"),
                        node("TextArea", node("Text", text=desc)),
                        node("AbyssCodeName", node("Text_Hap", text=str(i))),
                        node("PowerUP", node("Value", text="-9,000" if i == 1 else "0")))
        popup = node("Popup_AbyssCodeSelect(Clone)",
                     *(card(i, d) for i, d in enumerate(descs, 1)),
                     node("Amount_AbyssCode", node("Text", text="7/10")),
                     button("/ButtonSet/Button_Confirm"))
        t = frame(popup)
        dev = Replay(t, t, map_frame(20, 100))
        # 即使截图不可用，强制惩罚也只按效果选择，不能重摇或跳过。
        brain = Mock()
        a._handle_code_popup(dev, self.led, brain, log=self.log)
        brain.read_json_from_image.assert_not_called()
        self.assertEqual(dev.clicks, ["/Code_2/AbyssCode_2", "/ButtonSet/Button_Confirm"])
        self.assertEqual(self.led.total_codes(), 8)

    def test_survival_before_side_or_percent(self):
        safe = ["我方全体的攻击力降低【30%】", "敵全体の防御力が上昇",
                "敌人受到的伤害降低30%", "敌方全体的最大生命提升【20%】", "味方の与ダメージ低下",
                "敌方暴击抗性提升20%", "敵全体の被クリティカル率が低下", "我方防御穿透降低10%"]
        risks = ["战斗开始时，我方全体的防御力降低【30%】", "味方の最大ＨＰが低下",
                 "我方受到的伤害提高5%", "敌方全体暴击率提升10%", "敵全体の攻撃が上昇",
                 "我方全体的治疗量降低", "我方魔法抗性降低", "敌方全体的伤害提升5%",
                 "我方伤害减免率降低30%", "我方全体受暴击率提升20%", "味方のダメージカット率が低下",
                 "敌方无视防御增加10%", "敵全体の防御貫通が上昇"]
        for good in safe:
            for bad in risks:
                with self.subTest(good=good, bad=bad):
                    self.assertEqual(pick_debuff([dict(desc=d) for d in [bad, "未知效果", good]]), 2)
        for descs, expected in [
                (["我方防御力降低20%", "我方生命降低<color=red>１０％</color>", "敌方攻击力提升30%"], 1),
                (["我方防御力降低5%", "我方攻击力降低20%", "我方攻击力降低10%"], 2),
                (["敌方攻击力提升20%", "我方最大生命降低20%", "我方受到治疗降低30%"], 2),
                (["我方生命降低10%", "未知", "敌方攻击力提升20%"], 1)]:
            self.assertEqual(pick_debuff([dict(desc=d) for d in descs]), expected)

    def test_successive_cards_or_covered_confirm_do_not_receive_retry(self):
        def popup(names):
            confirm = button("/ButtonSet/Button_Confirm")
            confirm["screen"] = [720, 570, 900, 620]
            return node("Popup_AbyssCodeSelect(Clone)", confirm, *(
                node(f"Code_{i}", node("AbyssCodeName", node("Text_Hap", text=name)),
                     node("TextArea", node("Text", text="敌方防御力上升")),
                     node("PowerUP", node("Value", text="0"))) for i, name in enumerate(names, 1)))

        previous = popup("甲乙丙")
        fresh = popup("丁戊己")
        dev = Replay(frame(fresh))
        a._close_out_popup(dev, previous, log=self.log)
        self.assertFalse(dev.clicks)
        for current in (frame(fresh), frame(previous, node("Popup_Confirm_Insurance(Clone)")),
                        frame(previous, node("Popup_FullScreen_AbyssCodeReceived(Clone)"))):
            dev = Replay(current)
            dev.click_ui = Mock()
            self.assertFalse(a._ray_click_popup_btn(dev, previous, "ButtonSet/Button_Confirm", self.log))
            dev.click_ui.assert_not_called()
        replace = node("Popup_NetherAbyssCodeList(Clone)", node("Text", text="入れ替える対象のアビスコード"))
        with self.assertRaisesRegex(a.AbyssStop, "持码已满"):
            a._close_out_popup(Replay(frame(previous, replace)), previous, log=self.log)

    def test_log_direct_chaos_effect_without_double_count(self):
        desc = "战斗开始时，我方全体的最大生命降低【20%】"
        received = frame(node("Popup_FullScreen_AbyssCodeReceived(Clone)",
                         node("AbyssCodeName", node("Text_Hap", text="生机崩毁")),
                         node("TextArea", node("Text", text=desc)),
                         node("Text2", text="インパクトコード系統の恩恵ゲージが1上昇")))
        logs = []
        with patch.dict(a.CODE_COLORS):
            a._ack_received_page(None, self.led, None, logs.append, received)
            self.led.grant_ack_pending = "生机崩毁"
            a._ack_received_page(None, self.led, None, logs.append, received)
        self.assertEqual(sum("生机崩毁" in s and desc in s for s in logs), 1)
        self.assertEqual(self.led.levels["生机崩毁"], 1)
        self.assertEqual(self.led.total_codes(), 1)

    def test_three_cards_and_upgrade(self):
        def card(i, power):
            return node(f"Code_{i}", button(f"/Code_{i}/AbyssCode_{i}"),
                        node("AbyssCodeName", node("Text", text=f"代码{i}"),
                             node("Text_Hap", text="隐藏负面名", active=False)),
                        node("Label_LvUp", active=i == 2),
                        node("PowerUP", node("Value", text=power)))
        def cards(power):
            return frame(node("Popup_AbyssCodeSelect(Clone)", card(1, "1000"), card(2, power),
                         card(3, "1000"), node("Amount_AbyssCode", node("Text", text="1/1")),
                         button("/ButtonSet/Button_Confirm")))
        received = frame(node("Popup_FullScreen_AbyssCodeReceived(Clone)",
                         node("AbyssCodeName", node("Text", text="代码2")),
                         node("Text2", text="セーフコード系統の恩恵ゲージが1上昇")))
        self.assertIsNone(a._code_options(cards("+9999999")))
        self.led.quota = {"safe": 5}
        self.led.grant("代码2", "safe")
        self.led.grant("代码2", "safe")
        dev = Replay(cards("200"), cards("200"), received)
        with patch.dict(a.CODE_COLORS, {f"代码{i}": "safe" for i in (1, 2, 3)}):
            a._handle_code_popup(dev, self.led, None, self.log)
            a._ack_received_page(dev, self.led, None, self.log)
        self.assertEqual(dev.clicks[0], "/Code_2/AbyssCode_2")
        self.assertEqual((self.led.total_codes(), self.led.buffs["safe"]), (1, 3))
        self.assertFalse(self.led.grant_ack_pending)

    def test_forced_debuff_replaces_lower_level_and_closes_result(self):
        cards = replacement_frame(stage="cards")
        dev = Replay(cards, cards, replacement_frame(), replacement_frame("轻甲"),
                     replacement_frame("轻甲", "confirm"), replacement_frame("轻甲", "result"), map_frame(27))

        def select(x, y):
            self.assertEqual((x, y), (720, 350))
            dev.steps.pop(0)
            return "/CellView(Clone)/AbyssCode/Waiting/Button"

        dev.click_ui = select
        with patch.dict(a.CODE_COLORS, dict.fromkeys(["减速", "扭曲", "抗性"], "rush")), \
                patch.object(a, "pick_debuff", return_value=0):
            a._result_step(dev, self.led, None, self.log)
            a._result_step(dev, self.led, None, self.log)
        self.assertEqual(dev.clicks, ["/Code_1/AbyssCode_1", "/ButtonSet/Button_Confirm",
                                     a._REPLACE_BUTTON, a._REPLACE_OK,
                                     f"/{a._REPLACED}/Box/Parent/FullScreenCloseButton"])
        self.assertEqual(self.led.levels, {"护盾": 2, "旧负面": 1, "减速": 1})
        self.assertEqual(self.led.buffs, {"safe": 3, "rush": 1})
        self.assertEqual(self.led.total_codes(), 3)
        self.assertIsNone(self.led.grant_ack_pending)

    def test_resume_replacement_confirmation_checks_pair(self):
        dev = Replay(replacement_frame(stage="confirm"), replacement_frame(stage="result"))
        a._result_step(dev, self.led, None, self.log)
        self.assertEqual(dev.clicks, [a._REPLACE_OK])
        self.assertEqual(self.led.total_codes(), 3)
        self.assertEqual(self.led.buffs["rush"], 1)

    def test_resume_empty_tab_and_recover_inventory(self):
        start = map_frame(27, 115, unlocked=False)
        empty = node("Popup_NetherAbyssCodeList(Clone)",
                     node("Amount_AbyssCode", node("Text", text="3/3")),
                     node("Layout_CodeReplace", node("ReplaceDetail_After",
                          node("AbyssCodeName", node("Text_Hap", text="减速"))),
                          node("Text", text="请选择要替换的深渊代码")),
                     node("Tab1", node("Selected_Tab")),
                     button(a._CODE_LIST + "CodeList/Right/Tab/Tab2/Button_Tab"))
        start["canvases"][1]["children"].append(empty)
        steps = [replacement_frame("轻甲", stage) for stage in ("list", "confirm", "result")]
        for t in steps:
            for n, on in a._walk_active(a._inventory_popup(t)):
                if n["name"] == "Tab3":
                    n["name"] = "Tab2"
        dev = Replay(start, *steps, map_frame(27, 115))
        with patch.object(a, "restore_held_codes") as restore:
            led = a.prepare_run(dev, a.AbyssMode.REFRESH, 1, 30, {}, log=self.log)
            restore.assert_called_once()
        self.assertEqual(led.total_codes(), 3)
        self.assertEqual(led.buffs, {"impact": 0, "rush": 4})
        self.assertTrue(dev.clicks[0].endswith("/Tab2/Button_Tab"))
        self.assertEqual(dev.clicks[1:3], [a._REPLACE_BUTTON, a._REPLACE_OK])
        self.assertEqual(len(dev.clicks), 4)

    def test_replacement_refuses_unverified_pages(self):
        covered = replacement_frame()
        covered["canvases"][-1]["children"].append(node("Popup_Confirm_Insurance(Clone)"))
        for t in (covered, replacement_frame(hap=False), replacement_frame(slots="2/3"),
                  replacement_frame(stage="confirm", pair="其他"), replacement_frame("旧负面", "confirm")):
            dev = Replay(t)
            with self.assertRaises(a.AbyssStop):
                a._result_step(dev, self.led, None, self.log)
            self.assertFalse(dev.clicks)
            self.assertFalse(self.led.levels)

    def test_replacement_never_accounts_unverified_result(self):
        dev = Replay(replacement_frame(stage="confirm"), replacement_frame(stage="result", pair="其他"))
        with self.assertRaisesRegex(a.AbyssStop, "核对替换结果"):
            a._result_step(dev, self.led, None, self.log)
        self.assertEqual(dev.clicks, [a._REPLACE_OK])
        self.assertFalse(self.led.levels)

    def test_inventory(self):
        t = frame(node("Popup_NetherAbyssCodeList(Clone)",
                       node("Tab3", node("Selected_Tab")),
                       node("CellView(Clone)",
                            node("AbyssCode", node("AbyssCodeName", node("Text", text="护盾")),
                                 node("AbyssCodeLv", node("On"), node("On"), node("On", active=False))),
                            node("AbyssCode (1)", node("AbyssCodeName", node("Text_Hap", text="负面"))),
                            node("AbyssCode (2)", node("AbyssCodeName", node("Text", text="隐藏")),
                                 active=False))))
        self.assertEqual(a._inventory_tab(t), (3, {"护盾": 2, "负面": 1}))

    def test_return(self):
        gate = map_frame(20, unlocked=False)
        gate["canvases"][1]["children"].append(node("Popup_Comfirm_ExploreContinue_New(Clone)",
            button("/PopupService/Popup_Comfirm_ExploreContinue_New(Clone)/Button_Confirm"),
            node("Text", text="帰還する", screen=[540, 540, 740, 600])))
        confirm = frame(node("Popup_Confirm_Button2(Clone)", node("Text", text="本当に帰還しますか？"),
                             button("/Popup_Confirm_Button2(Clone)/Box/Contents/Popup_ButtonSet2/Button_Confirm")))
        result = frame(node("Scene_NetherResult", node("ScoreList", node("FloorScore",
                       node("Base", node("Value", text="20"))))), scene="NetherTop")
        dev = Replay(gate, confirm, result)
        def ray(x, y):
            self.assertEqual((x, y), (640, 570))
            return dev.steps.pop(0)["scene"]
        dev.click_ui = ray
        self.led.target_floor = 20
        r = a.run_to_floor(dev, self.led, log=self.log, max_rooms=0)
        self.assertEqual((r["status"], r["floor"]), ("settled", 20))
        self.assertEqual(len(dev.clicks), 1)
        self.assertIn("Popup_Confirm_Button2", dev.clicks[0])

    def test_event_choice_and_return(self):
        def card(i, title, desc):
            screen = [200 * i, 344, 200 * i + 180, 458]
            return button(f"/Popup_NetherEvent(Clone)/Choice{i}/Button",
                          node("TitleText", text=title, screen=screen),
                          node("Text", text=desc, screen=screen))
        path = "/Popup_NetherEvent(Clone)/Anim/ButtonSet/Button_Confirm"
        t = frame(node("Popup_NetherEvent(Clone)",
                       card(1, "牺牲", "アビスコード獲得 HP40%減少"),
                       card(2, "警戒", "アイテム獲得 浸食率20上昇"),
                       button(path, enabled=False)))
        dev = Replay(t, frame(button(path)), map_frame(3, 115))
        def ray(x, y):
            dev.click_by_path((x, y))
            return "event"
        dev.click_ui = ray
        self.led.erosion = 95
        a._resolve_event(dev, self.led, None, self.log)
        self.assertEqual(dev.clicks, [(490, 401), path])
        self.assertEqual((self.led.erosion, self.led.hp_lost_pct), (115, 0))

    def test_treasure(self):
        prefix = "/Popup_NetherTreasure(Clone)/Anim/"
        path = prefix + "ButtonSet/Button_Confirm"
        for key in (True, False):
            def option(name, label, enabled=True):
                return node(name, button(prefix + "Contnet/Select/" + name + "/Button",
                                         node("Text", text=label), enabled=enabled))
            t = frame(node("Popup_NetherTreasure(Clone)", node("Select",
                      option("Key", "-1", key), option("Hp", "HP-40%"), option("Abyss", "浸食+40"))))
            dev = Replay(t, frame(button(path)), map_frame(7))
            led = AbyssLedger(7, 90, int(key), 0)
            a._open_treasure(dev, led, None, self.log)
            self.assertIn("/Key/" if key else "/Abyss/", dev.clicks[0])
            self.assertEqual(dev.clicks[1:], [path])
            self.assertEqual((led.keys, led.hp_lost_pct, led.erosion), (0, 0, 90 if key else 130))

    def test_free_event_card(self):
        t = frame(node("Popup_NetherEvent(Clone)", button("/Choice3/Button",
                       node("TitleText", text="离开", screen=[830, 344, 1050, 458]))))
        self.assertEqual(a._collect_event_options(t)[0][0]["desc"], "")


if __name__ == "__main__":
    unittest.main()

"""清日常离线回归。模拟桥的 UI 树和每次输入后的界面，不连接游戏或模型。"""
import sys
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotabyss_agent import runner
from dotabyss_agent.abyss_battle import BattleStrategy
from dotabyss_agent.daily import combat, expedition, forces, intercept, rewards, shop, tavern, ui
from dotabyss_agent.device_bridge import BridgeError


def put(root, path, value=None, *, enabled=None, x=200):
    for part in path.split("/"):
        kids = root.setdefault("children", [])
        node = next((n for n in kids if n["name"] == part), None)
        if node is None:
            node = {"name": part, "screen": [x - 20, 200, x + 20, 260]}
            kids.append(node)
        root = node
    if value is not None:
        root["text"] = value
    if enabled is not None:
        root["button"] = {"interactable": enabled, "path": "/test/" + path}
    return root


def screen(scene="Home", modal="", *, home=False):
    front, canvas = {"name": "Front"}, {"name": "UICanvas"}
    if modal:
        put(front, "PopupService/NormalRoot/" + modal + "(Clone)")
    if home:
        put(canvas, "RootUI/Home")
    return ui.Screen({"scene": scene, "canvases": [front, canvas]})


class Clock:
    now = 0

    def monotonic(self):
        return self.now

    def sleep(self, duration):
        self.now += duration


class Device:
    """每帧保持到下一次输入，超时即算失败，防止脚本跳过验证。"""
    def __init__(self, *frames):
        self.frames = frames
        self.actions = []

    def ui_tree(self, **kwargs):
        return self.frames[len(self.actions)].tree

    def click_by_path(self, path):
        self.actions.append(path)
        return path


def context(*frames):
    return ui.Session(Device(*frames), lambda _: None)


def gift(n, tab):
    s = screen(modal=rewards.GIFT)
    put(s.popup, "Box/Popup_Close", enabled=True)
    tabs = "Box/Contents/TabH_Three/"
    put(s.popup, tabs + tab + "/Selected_Tab")
    if tab == "Tab_Deadline":
        put(s.popup, tabs + "Tab_Nondeadline/Button_Tab", enabled=True)
    put(s.popup, "Box/Contents/Anim/Content_Deadline/FooterContent/StockAmount", f"{n}/300")
    put(s.popup, rewards.GIFT_BULK, enabled=n > 0)
    return s


def received():
    s = screen(modal=rewards.RECEIVED)
    put(s.popup, rewards.OK, "OK", enabled=True)
    return s


def purchase(amount="0", name="每日免费礼包", currency="DMM点数"):
    s = screen("Shop", shop.CONFIRM)
    put(s.popup, "Box/Contents/LineupDetail/TextLineupName", name)
    layout = put(s.popup, "Box/Contents/Normal/Layout")
    put(layout, "CountSet/Count/Value", "1回")
    put(layout, "PointSet/Layout/TextDMM", currency)
    put(layout, "PointSet/Layout/Value", amount)
    put(s.popup, shop.BUY, enabled=True)
    return s


def force_card(stage, left):
    s = screen("UnionRequest")
    root = put(s.ui, forces.TOP)
    for i in range(4):
        put(root, f"List_Country_{i}/Lock")
    country = put(root, "List_Country_A/Open")
    put(country, "Label_Ribbon/TextTitle", f"STAGE{stage}")
    put(root, "List_Country_A/Open/ButtonChallenge", f"{left}/3", enabled=True)
    return s


def force_detail(left):
    s = screen("UnionRequest", forces.DETAIL)
    put(s.popup, "Box/Contents/L/StageInfo/TitleArea/TextTitle", "STAGE55")
    put(s.popup, forces.CONFIRM, f"{left}/3", enabled=True)
    put(s.popup, "Popup_ButtonSet2/Button_SkipMode", enabled=True)
    return s


def sweep(stage, left, value):
    s = screen("UnionRequest", forces.SWEEP)
    put(s.popup, "Box/Contents/StageInfo/TextTitle", f"STAGE{stage}")
    layout = put(s.popup, "Box/Contents/SliderValueMaxMin/SliderValue/Volume/Set/Layout")
    put(layout, "Value", str(value))
    put(layout, "ValueDeno", str(left))
    put(s.popup, "SliderValueMaxMin/Button_Max", enabled=True)
    put(s.popup, forces.CONFIRM, enabled=True)
    return s


def offer(scene="Home", *, enabled=True):
    s = screen(scene, "Popup_Recommend")
    put(s.popup, "Anim/ButtonSet/Button_Buy", "DMM 1,000", enabled=True)
    put(s.popup, "Anim/ButtonSet/Button_Close", enabled=enabled)
    return s


def reward(modal="Popup_ClearRewards", close="FullScreenCloseButton", *, scene="Home"):
    s = screen(scene, modal)
    put(s.popup, "Box/Parent/Frame/Back/Next")
    put(s.popup, close, enabled=True)
    return s


class DailyTests(unittest.TestCase):
    def setUp(self):
        clock = Clock()
        for module in (ui, combat, tavern):
            p = patch.object(module, "time", clock)
            p.start()
            self.addCleanup(p.stop)

    def test_force_clear_offer_then_next(self):
        result = screen("ExploreResult")
        put(result.ui, "UIRoot/UIGroup/LeftContents/ClearStatus/Status/Clear")
        put(result.ui, combat.NEXT, enabled=True)
        ctx = context(reward(scene="ExploreResult"), offer("ExploreResult"), result)
        self.assertTrue(combat.fight(ctx, "forces"))
        self.assertEqual(ctx.device.actions, ["/test/FullScreenCloseButton",
                                              "/test/Anim/ButtonSet/Button_Close",
                                              "/test/" + combat.NEXT])

    def test_offer_cannot_be_closed_twice_or_replaced_with_buy(self):
        for enabled in (True, False):
            s = offer(enabled=enabled)
            ctx = context(s, s)
            with self.assertRaisesRegex(ui.DailyError, "超时"):
                ctx.wait(lambda v: v.popup, "导航", timeout=1)
            self.assertEqual(ctx.device.actions, ["/test/Anim/ButtonSet/Button_Close"] if enabled else [])

    def test_offer_only_on_top_and_no_equipment_authorization(self):
        other = screen(modal="Popup_Confirm_Button2")
        put(other.popup, "Anim/ButtonSet/Button_Close", enabled=True)
        put(other.popup, "Box/TextTitle", "自动分解确认")
        put(other.popup, "Button_Confirm", "确认分解", enabled=True)
        ctx = context(offer(), other)
        self.assertEqual(ctx.task_screen().modal, other.modal)
        self.assertEqual(ctx.wait(lambda v: v.popup, "弹窗").modal, other.modal)
        self.assertEqual(ctx.device.actions, ["/test/Anim/ButtonSet/Button_Close"])

    def test_purchase_confirmation_over_offer_is_left_alone(self):
        s = offer()
        put(s.front, "PopupService/NormalRoot/Popup_Confirm_Purchase(Clone)/Button_Confirm",
            enabled=True)
        ctx = context(s)
        self.assertEqual(ctx.task_screen().modal, "Popup_Confirm_Purchase")
        self.assertFalse(ctx.device.actions)

    def test_offer_waits_for_button_then_for_animation(self):
        opening, ready, home = offer(enabled=False), offer(), screen(home=True)
        ctx = context()
        ctx.device.ui_tree = Mock(side_effect=[opening.tree, ready.tree, ready.tree, home.tree])
        self.assertTrue(ctx.task_screen().home)
        self.assertEqual(ctx.device.actions, ["/test/Anim/ButtonSet/Button_Close"])

    def test_fixed_order_and_legacy_gift_name(self):
        ids = ["claim_missions", "claim_gifts_new", "claim_gifts", "tavern"]
        self.assertEqual([t.id for t in runner.select(ids)], ["claim_gifts", "tavern", "claim_missions"])
        self.assertEqual(len(runner.TASKS), 8)
        with patch.object(runner, "BridgeDevice") as factory:
            with self.assertRaises(ValueError):
                runner.run_selected(ids + ["unknown"])
            factory.assert_not_called()

    def test_stop_before_first_input(self):
        stop = Event()
        stop.set()
        device = Device()
        result = runner.run_selected(["claim_idle_reward", "tavern"], _device=device,
                                     log=lambda _: None, stop_event=stop)
        self.assertEqual([r["status"] for r in result], ["incomplete"])
        self.assertEqual(device.actions, [])

    def test_network_does_not_start_next_task(self):
        s = screen(modal="Popup_Error")
        put(s.popup, "Text", "通信エラー 403")
        d = Device(s)
        results = runner.run_selected(["claim_missions", "claim_idle_reward"], log=lambda _: None,
                                      _device=d)
        self.assertEqual([r["status"] for r in results], ["blocked"])
        self.assertIn("网络", results[0]["detail"])
        self.assertFalse(d.actions)

    def test_hidden_and_underlying_buttons_are_never_clicked(self):
        s = screen(modal="Popup_Confirm_Recover")
        hidden = put(s.ui, "RootUI/Button_Skip", enabled=True)
        put(s.popup, "Button_Confirm", enabled=False)
        ctx = context(s)
        for target in (hidden, "Button_Confirm", "Button_Skip"):
            with self.assertRaises(ui.DailyError):
                ctx.click(s, target, "禁止")
        self.assertFalse(ctx.device.actions)

    def test_only_zero_cost_daily_pack(self):
        self.assertTrue(shop.is_free(purchase()))
        self.assertTrue(shop.is_free(purchase(name="デイリー無料パック", currency="DMMポイント")))
        for s in (purchase("500"), purchase(""), purchase("0.00"), purchase(name="每周免费礼包"),
                  purchase(currency="宝石")):
            ctx = context(s)
            with self.assertRaises(ui.DailyError):
                shop.confirm(ctx, s)
            self.assertFalse(ctx.device.actions)

    def test_mask_recheck_and_no_retry_on_unknown_outcome(self):
        s = screen("Shop")
        b = put(s.ui, "Tab1/Button_Tab", enabled=True)
        mask = BridgeError("命中 RaycastMask，但无 PointerClick 处理器")
        ctx = context(s)
        ctx.device.click_ui = Mock(side_effect=[mask, ui.path(b) + "/Ray"])
        ctx.click(s, b, "分类", ray=True)
        self.assertEqual(ctx.steps, 1)
        for alternative, error in ((screen("Home"), mask), (s, BridgeError("读取超时"))):
            ctx = context(alternative)
            ctx.device.click_ui = Mock(side_effect=error)
            with self.assertRaises((BridgeError, ui.DailyError)):
                ctx.click(s, b, "分类", ray=True)
            self.assertEqual(ctx.device.click_ui.call_count, 1)

    def test_gifts_both_tabs_and_partial_batches(self):
        home = screen(home=True)
        put(home.ui, "Home/ButtonGroup/Button_PresentBox", enabled=True)
        limited, forever = "Tab_Deadline", "Tab_Nondeadline"
        ctx = context(home, gift(101, limited), received(), gift(1, limited), received(),
                      gift(0, limited), gift(1, forever), received(), gift(0, forever), home)
        self.assertIn("102", rewards.gifts(ctx))
        self.assertEqual(ctx.steps, 9)

    def test_idle_empty_and_configured_auto_salvage(self):
        empty, full = screen(home=True), screen(home=True)
        put(put(empty.front, rewards.CHEST, enabled=True), "RewardsEmpty")
        put(put(full.front, rewards.CHEST, enabled=True), "RewardsCharge")
        ctx = context(empty, reward("Popup_Rewards", "FullScreenButton"), empty)
        self.assertIn("已收取", rewards.idle(ctx))
        self.assertEqual(ctx.steps, 2)
        prompt = screen(modal="Popup_Confirm_Button2")
        put(prompt.popup, "Box/TextTitle", "自動分解確認")
        put(prompt.popup, "Button_Confirm", "分解する", enabled=True)
        result = screen(modal="Popup_MileageResult")
        put(result.popup, "Text", "装備を自動分解しました")
        put(result.popup, "Box/Popup_Close", enabled=True)
        ctx = context(full, prompt, result, reward("Popup_Rewards", "FullScreenButton"), empty)
        rewards.idle(ctx)
        self.assertEqual(ctx.steps, 4)
        put(prompt.popup, "Box/TextTitle", "分解確認")
        self.assertIsNone(ui.equipment_notice(prompt))

    def test_translated_auto_equipment_prompt_excludes_manual_and_paid(self):
        prompt = screen(modal="Popup_Confirm_Button2")
        put(prompt.popup, "Box/TextTitle", "确认自动分解")
        put(prompt.popup, "Box/Contents/Text", "将根据自动分解设置分解42件装备。")
        btn = put(prompt.popup, "Popup_ButtonSet2/Button_Confirm", "分解", enabled=True)
        self.assertIs(ui.equipment_notice(prompt)[0], btn)
        for title, extra in (("分解确认", ""), ("确认自动分解", "消耗1个魔晶石"), ("确认自动分解", "DMM 100")):
            put(prompt.popup, "Box/TextTitle", title)
            put(prompt.popup, "Box/Price", extra)
            self.assertIsNone(ui.equipment_notice(prompt))

    def test_translated_chest_hint_is_only_a_cooldown(self):
        flow = rewards.Rewards(None)
        s = screen(modal="Popup_HintBox")
        for hint, delay in (("探索报酬将在 14 分钟后可领取。", "14 分钟"),
                            ("探索奖励<color=#22AA11>30</color>秒后可以领取", "30 秒")):
            put(s.popup, "Text", hint)
            step = flow.match("ChestCooldown", s)
            self.assertIn(delay, step.label)
            self.assertFalse(step.target)
        put(s.popup, "Text", "消耗宝石后可领取探索奖励")
        self.assertIsNone(flow.match("ChestCooldown", s))

    def test_missions_recheck_after_level_up(self):
        active, done = screen(), screen()
        for s in (active, done):
            put(s.ui, rewards.BULK, enabled=s is active)
            put(s.ui, "MultiScrollerV")
        level = screen(modal="Popup_PlayerLvUpStamina")
        put(level.popup, "Box/Parent/FullScreenCloseButton", enabled=True)
        ctx = context(active, received(), level, active, received(), done)
        self.assertIn("2 轮", rewards.collect(ctx, active))
        self.assertEqual(ctx.steps, 5)

    def test_failed_stage_sweeps_actual_balance_including_refunds(self):
        for left in (3, 2):
            first = force_card(55, 3)
            start = screen("UnionRequest", forces.SORTIE)
            diff = put(start.popup, "Box/Contents/Amount_Comparison_Light/Comparison")
            put(diff, "ValueBefore", "3")
            put(diff, "ValueAfter", "2")
            put(start.popup, forces.CONFIRM, enabled=True)
            ctx = context(first, force_detail(3), start, force_card(55, left), force_detail(left),
                          sweep(54, left, 1), sweep(54, left, left),
                          reward(scene="UnionRequest"), force_card(55, 0))
            with patch.object(forces, "fight", return_value=False) as fight:
                _, won, lost, swept = forces.finish_country(ctx, first, "List_Country_A")
            self.assertEqual((won, lost, swept), (0, 1, left))
            fight.assert_called_once_with(ctx, "forces")
            self.assertFalse(any("Retry" in a for a in ctx.device.actions))

    def test_cleared_force_only_sweeps(self):
        first = force_card(80, 3)
        ctx = context(first, sweep(80, 3, 1), sweep(80, 3, 3),
                      reward(scene="UnionRequest"), force_card(80, 0))
        with patch.object(forces, "fight") as fight:
            self.assertEqual(forces.finish_country(ctx, first, "List_Country_A")[1:], (0, 0, 3))
        fight.assert_not_called()

    def test_sweep_refuses_wrong_stage_or_balance(self):
        card = forces.Force("A", "STAGE55", 3)
        for confirm in (sweep(55, 3, 3), sweep(54, 2, 2)):
            ctx = context(confirm)
            with self.assertRaises(ui.DailyError):
                forces.sweep(ctx, confirm, card, previous=True)
            self.assertFalse(ctx.device.actions)

    def test_read_clear_reward_instead_of_drop_icons(self):
        root = {"name": "CellView(Clone)"}
        card = put(root, "EncounterQuestList")
        put(card, "QuestName/TextTitle", "目标")
        put(card, "Rewards/Item/Value", "×3")
        put(card, "Drop/Value", "×2")
        put(card, "Button_Challenge", enabled=True)
        put(card, "Button_Challenge/RootUI/Parts/Label", "3/3")
        self.assertFalse(expedition.read_quest(root, 0)[0].skip)
        put(card, "Button_Challenge/RootUI/Parts/SkipBadge")
        q, _ = expedition.read_quest(root, 0)
        self.assertEqual((q.amount, q.skip, q.left), (3, True, 3))

    def test_complete_scan_before_choosing_and_deduplicate_overlap(self):
        q = expedition.Quest
        a, b = q("A", 2, True, 3, 200), q("B", 2, False, 3, 560)
        c, d = q("C", 3, True, 3, 1280), q("D", 3, False, 3, 1650)
        pages = [[a, b], [b, c], [c, d]]
        with patch.object(expedition, "bounds", side_effect=lambda i: (i * 700, (2-i) * 700)), \
                patch.object(expedition, "cards", side_effect=lambda i: [(x, {}) for x in pages[i]]), \
                patch.object(expedition, "slide", side_effect=lambda ctx, i, dx: i+1):
            self.assertEqual(expedition.scan(context(), 0, 4), (2, d))
            with self.assertRaises(ui.DailyError):
                expedition.scan(context(), 0, 5)
        self.assertLess(c.priority(), b.priority())

    def test_no_exploration_recovery_or_skip_with_zero_attempts(self):
        s = screen("IdleExploration", "Popup_Confirm_SkipSimple")
        put(s.popup, "Box/Contents/Text", "クエストをスキップします。")
        put(s.popup, "Box/Contents/Charenge", "挑戦回数【0/3】")
        put(s.popup, "Popup_ButtonSet2/Button_Confirm", enabled=True)
        ctx = context(s)
        with self.assertRaises(ui.DailyError):
            combat.collect_skip(ctx, s, 0)
        self.assertFalse(ctx.device.actions)

    def test_daily_battles_share_strategy_and_stop_check(self):
        for room in ("intercept", "forces", "expedition"):
            for strategy in BattleStrategy:
                ctx = context()
                ctx.strategy = strategy
                ctx.stop_event = Event()
                with patch.object(combat, "play_battle", return_value=6) as play:
                    self.assertEqual(combat.battle(ctx, room), 6)
                source = play.call_args.args[1]
                self.assertIs(source(), strategy)
                self.assertEqual(play.call_args.kwargs["room"], room)
                result = "DisasterResult" if room == "intercept" else "ExploreResult"
                self.assertEqual(play.call_args.kwargs["result_scene"], result)
                ctx.stop_event.set()
                with self.assertRaises(ui.Stopped):
                    source()

    def test_explore_battle_passes_task_to_controller_and_settles(self):
        for room in ("forces", "expedition"):
            result = screen("ExploreResult")
            put(result.ui, "UIRoot/UIGroup/LeftContents/ClearStatus/Status/Clear")
            put(result.ui, combat.NEXT, enabled=True)
            ctx = context(screen("ExplorationBattle"), result)
            with patch.object(combat, "battle", side_effect=lambda c, r: c.device.actions.append(r)):
                self.assertTrue(combat.fight(ctx, room))
            self.assertEqual(ctx.device.actions, [room, "/test/" + combat.NEXT])

    def test_tavern_saves_conversions_and_then_prioritizes_all_great(self):
        p = tavern.Preview
        empty = (0,) * 9
        drink = (2,) * 9
        good = (3,) * 9
        great = (7,) * 9
        # 开头三间局部转换暂时分高，消耗了关键提案却很难再补全其余房间。
        self.assertGreater(p(100, empty).rank(empty, 2, True),
                           p(500, (3,)*3 + (0,)*6, True).rank(empty, 2, True))
        self.assertGreater(p(204, drink).rank(empty, 1, False),
                           p(400, (1,) + (0,)*8).rank(empty, 1, False))
        # 第三回合才来 5% 时，转换铺到全体仍优于 3 间局部加分。
        self.assertGreater(p(702, good, True).rank(drink, 3, True),
                           p(1350, drink).rank(drink, 3, True))
        self.assertGreater(p(2800, great, True).rank(good, 4, True),
                           p(3200, good).rank(good, 4, True))
        self.assertGreater(p(4150, great).rank(great, 5, True),
                           p(1660, great).rank(great, 5, True))

    def test_tavern_preview_does_not_leak_between_cards(self):
        s = screen("Tavern")
        root = put(s.ui, tavern.TOP)
        for i in range(9):
            card = put(root, f"Room/{i}/TavernCast/Button/RootUI/Set/Anim/Game/Card")
            put(card, "Wait/FloorFrame")
            put(card, "PlusInDrink/FloorFrame")
        plan = tavern.Plan()
        self.assertEqual(plan.preview(s, True).board, (6,)*9)
        self.assertEqual(plan.board, (0,)*9)
        plan.board = (1,)*9
        self.assertEqual(plan.preview(s, True).great, 9)

    def campaign(self, left, modal=""):
        s = screen("Tavern", modal)
        root = put(s.ui, tavern.BUTTONS)
        put(root, "Badge_Mark")
        button = put(s.ui, tavern.BUTTONS + "/Campaign", enabled=True)
        layout = put(button, "RootUI/Parts/Label/Layout")
        put(layout, "Value", str(left))
        put(layout, "ValueDeno", "2")
        return s

    def tavern_result(self):
        s = screen("Tavern")
        put(s.ui, tavern.FINISH, enabled=True)
        score = put(s.ui, "RootUI/UIGroup/Mode_Result/RightContents/Score")
        put(score, "List_Satisfaction/Value", "24231")
        put(score, "List_Combo/Great/Value", "3")
        return s

    def skip_frames(self):
        option = self.campaign(1, "Popup_Confirm_Button3")
        put(option.popup, "Box/Contents/Text", "営業回数UPキャンペーン開催中！\nあと1回営業できます。")
        put(option.popup, tavern.SKIP, "スキップ", enabled=True)
        put(option.popup, "Popup_ButtonSet3/Button_Confirm", "再営業", enabled=True)
        confirm = self.campaign(1, "Popup_Confirm_TavernSkip")
        put(confirm.popup, tavern.ACCEPT, "跳过", enabled=True)
        box = put(confirm.popup, "Box/Contents")
        put(box, "Text", "営業をスキップします。")
        put(box, "TextWarning3/TextWarning", "用完活动提供的全部跳过次数后，将恢复普通跳过方式")
        slider = put(box, "SliderValueMaxMin")
        put(slider, "Title/Box/Text", "営業回数UPキャンペーン開催中！")
        layout = put(slider, "SliderValue/Volume/Set/Layout")
        put(layout, "Value", "1")
        put(layout, "ValueDeno", "1")
        closed = screen("Tavern")
        put(closed.ui, tavern.BUTTONS + "/Closed", "恢复营业", enabled=True)
        return [self.campaign(1), option, confirm, self.tavern_result(), closed]

    def test_tavern_skip_resumes_without_retry_or_ticket(self):
        frames = [self.tavern_result(), *self.skip_frames()]
        actions = [tavern.FINISH, tavern.BUTTONS + "/Campaign", tavern.SKIP, tavern.ACCEPT, tavern.FINISH]
        for index in range(4):
            ctx = context(*frames[index:])
            summary = tavern.run(ctx)
            self.assertIn("活动跳过", summary)
            self.assertEqual(summary.count("24231"), 2 if index == 0 else 1)
            self.assertEqual(ctx.device.actions, ["/test/" + a for a in actions[index:]])

    def test_tavern_japanese_skip_does_not_repeat_when_count_stalls(self):
        frames = self.skip_frames()
        put(frames[2].popup, "Box/Contents/TextWarning3/TextWarning",
            "キャンペーン分のスキップ回数を全て消費すると通常のスキップになります")
        put(frames[2].popup, tavern.ACCEPT, "スキップ", enabled=True)
        frames[-1] = self.campaign(1)
        ctx = context(*frames)
        with self.assertRaisesRegex(ui.DailyError, "确认免费营业已完成"):
            tavern.run(ctx)
        self.assertEqual(ctx.device.actions.count("/test/" + tavern.ACCEPT), 1)
        self.assertEqual(ctx.steps, 4)

    def test_tavern_rejects_ambiguous_campaign_or_wrong_option(self):
        frames = self.skip_frames()
        put(frames[1].popup, tavern.SKIP, "再営業", enabled=True)
        ctx = context(*frames)
        with self.assertRaisesRegex(ui.DailyError, "活动剩余"):
            tavern.run(ctx)
        self.assertEqual(ctx.steps, 1)
        for left in ("", "3", "-1"):
            ctx = context(self.campaign(left))
            with self.assertRaises(ui.DailyError):
                tavern.run(ctx)
            self.assertEqual(ctx.steps, 0)

    def test_tavern_refuses_paid_or_ambiguous_skip(self):
        for key, value in [("Text", "将消耗追加营业许可证跳过营业。"),
                           ("SliderValueMaxMin/Title/Box/Text", ""),
                           ("TextWarning3/TextWarning", ""),
                           ("SliderValueMaxMin/SliderValue/Volume/Set/Layout/Value", "2")]:
            frames = self.skip_frames()
            put(frames[2].popup, "Box/Contents/" + key, value)
            ctx = context(*frames)
            with self.assertRaisesRegex(ui.DailyError, "免费跳过"):
                tavern.run(ctx)
            self.assertEqual(ctx.steps, 2)

    def test_tavern_first_game_uses_normal_or_campaign_entry_once(self):
        for campaign in (False, True):
            s = self.campaign(2) if campaign else screen("Tavern")
            if not campaign:
                put(s.ui, tavern.BUTTONS + "/Badge_Mark")
                put(s.ui, tavern.BUTTONS + "/Start", enabled=True)
            for i in range(9):
                put(s.ui, tavern.TOP + f"/Room/{i}/TavernCast/Button/RootUI/Set/Anim/Top/Gauge_BondLv/Value", "20")
            prompt = screen("Tavern", "Popup_Confirm_Button2")
            put(prompt.popup, "Box/Contents/Text", "本日の営業を開始しますか？")
            put(prompt.popup, tavern.ACCEPT, enabled=True)
            turn = screen("Tavern")
            put(turn.ui, tavern.TOP + "/Game/Turn/Value", "1")
            put(turn.ui, tavern.TOP + "/Game/Turn/ValueDeno", "5")
            rest = self.skip_frames()
            ctx = context(s, prompt, turn, *(rest if campaign else rest[-1:]))
            with patch.object(tavern, "ready", side_effect=lambda v: tavern.turn(v) == 1), patch.object(
                    tavern, "play", return_value=self.tavern_result()) as play:
                summary = tavern.run(ctx)
            play.assert_called_once()
            self.assertIn("2 局" if campaign else "1 局", summary)
            self.assertEqual(ctx.steps, 7 if campaign else 3)

    def test_tavern_never_reopens_with_tickets(self):
        s = screen("Tavern")
        put(s.ui, tavern.TOP + "/ButtonSet/Button_GameStart/Closed", "恢复营业", enabled=True)
        ctx = context(s)
        self.assertIn("今日已营业", tavern.run(ctx))
        self.assertEqual(ctx.steps, 0)


if __name__ == "__main__":
    unittest.main()

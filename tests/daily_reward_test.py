"""日常战斗结算回放。按点击切换画面，转场可在一次点击后短暂露出下层。"""
import unittest
from unittest.mock import patch

from daily_stability_test import Clock, context, force_card, put, reward, screen
from dotabyss_agent.daily import combat, expedition, forces, intercept, ui


def board(pending):
    s = screen("DisasterTop")
    for i in intercept.AREAS:
        area = f"RootUI/UIGroup/DisasterTop/ContentsR/DisasterArea/Area{i}/Disaster"
        root = put(s.ui, area + "/RootUI", enabled=i in pending)
        if i in pending:
            put(root, "Anim/Waiting")
            put(s.ui, area + "/Label/Text", "Lv29")
        else:
            put(root, "Anim/None")
    return s


def stack(s, *popups):
    root = put(s.front, "PopupService/NormalRoot")
    root["children"] = [v.popup for v in popups]
    return ui.Screen(s.tree)


def detail():
    s = screen("DisasterTop", intercept.DETAIL)
    put(s.popup, "Box/Contents/L/Disaster/Text", "沙暴之灾厄")
    for button in ("Button_Confirm", "Button_Skip"):
        put(s.popup, "Box/Contents/Popup_ButtonSet3/" + button, enabled=True)
    return s


def confirmation(scene="DisasterTop", message="討伐をスキップします。"):
    s = screen(scene, "Popup_Confirm_SkipSimple")
    put(s.popup, "Box/Contents/Text", message)
    put(s.popup, intercept.CONFIRM, enabled=True)
    return s


def skip_reward(amount="×200", scene="DisasterTop"):
    s = reward("Popup_SkipRewards", "FullScreenButton", scene=scene)
    put(s.popup, "Box/Contents/Item/Value", amount)
    return s


class DailyRewardTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        for module in (ui, combat):
            p = patch.object(module, "time", self.clock)
            p.start()
            self.addCleanup(p.stop)

    def test_translated_skip_checks_the_same_task_when_resuming(self):
        confirm = confirmation(message="将跳过讨伐。")
        initial = stack(board([2, 3]), detail(), confirm, skip_reward())
        ctx = context(initial, board([3]), detail(), confirm, skip_reward(), board([]))
        self.assertIn("全部完成", intercept.run(ctx))
        self.assertEqual(sum(p.endswith("/Button_Confirm") for p in ctx.device.actions), 1)
        for message in ("将跳过任务。", "消耗体力跳过关卡。", "将跳过剧情。"):
            initial = stack(board([3]), detail(), confirmation(message=message), skip_reward())
            ctx = context(initial)
            with self.assertRaises(ui.DailyError):
                intercept.resume_skip(ctx, initial)
            self.assertFalse(ctx.device.actions)

    def test_translated_expedition_skip_checks_count_and_prompt(self):
        confirm = confirmation("IdleExploration", "将跳过关卡。")
        put(confirm.popup, "Box/Contents/Charenge", "挑战次数【1/3】")
        after = screen("IdleExploration")
        put(after.ui, expedition.LIST + "/Box/ScrollerH/Container")
        ctx = context(confirm, skip_reward(scene="IdleExploration"), after)
        self.assertTrue(expedition.list_open(combat.collect_skip(ctx, confirm, 1)))
        for prompt, expected in (("将跳过讨伐。", 1), ("消耗体力跳过关卡。", 1), ("将跳过任务。", 2)):
            put(confirm.popup, "Box/Contents/Text", prompt)
            ctx = context(confirm)
            with self.assertRaises(ui.DailyError):
                combat.collect_skip(ctx, confirm, expected)
            self.assertFalse(ctx.device.actions)

    def test_translated_sortie_requires_exact_target(self):
        dialog = screen("DisasterTop", "Popup_Confirm_NoteButton2")
        put(dialog.popup, intercept.CONFIRM, enabled=True)
        with patch.object(intercept, "battle", return_value=3) as battle:
            put(dialog.popup, "Box/Contents/Text", "将出战沙暴之灾厄。")
            ctx = context(detail(), dialog, board([]))
            self.assertEqual(intercept.sortie(ctx, ctx.read()), 3)
            for message in ("将出战另一个灾厄。", "消耗宝石将出战沙暴之灾厄。"):
                put(dialog.popup, "Box/Contents/Text", message)
                ctx = context(detail(), dialog)
                with self.assertRaises(ui.DailyError):
                    intercept.sortie(ctx, ctx.read())
                self.assertEqual(ctx.steps, 1)
            battle.assert_called_once()

    def test_resume_then_skip_remaining_once_even_if_animation_changes_drops(self):
        initial = stack(board([2, 3]), detail(), confirmation(), skip_reward())
        ctx = context(initial, board([3]), detail(), confirmation(),
                      skip_reward("×0"), skip_reward(), board([]))
        # 关闭时会露出下层确认框，列表也可能先短暂显示旧委托。
        read = ctx.device.ui_tree
        frames = [confirmation(), board([2, 3]), board([2, 3]), board([2, 3]), board([2, 3])]

        def transient(**kwargs):
            if ctx.steps == 1 and frames:
                return frames.pop(0).tree
            return read(**kwargs)

        ctx.device.ui_tree = transient
        self.assertIn("全部完成", intercept.run(ctx))
        self.assertEqual([p.split("/")[-1] for p in ctx.device.actions], [
            "FullScreenButton", "RootUI", "Button_Skip", "Button_Confirm",
            "FullScreenButton", "FullScreenButton",
        ])
        self.assertIn("/Area3/", ctx.device.actions[1])

    def test_transient_underlying_skip_confirmation_is_not_a_finished_page(self):
        ctx = context(skip_reward(), skip_reward(), board([]))
        read = ctx.device.ui_tree
        overlay = [confirmation().tree]
        ctx.device.ui_tree = lambda **kw: (overlay.pop() if ctx.steps == 1 and overlay
                                          else read(**kw))
        combat.close_skip_reward(ctx, "DisasterTop", intercept.list_ready)
        self.assertEqual(ctx.device.actions, ["/test/FullScreenButton"] * 2)

    def test_stale_quest_or_invalid_stack_never_repeats_a_skip(self):
        initial = stack(board([2, 3]), detail(), confirmation(), skip_reward())
        ctx = context(initial, board([2, 3]))
        with self.assertRaises(ui.DailyError):
            intercept.run(ctx)
        self.assertEqual(ctx.device.actions, ["/test/FullScreenButton"])
        for invalid in (skip_reward(), stack(board([2, 3]), detail(),
                        confirmation(message="購入"), skip_reward())):
            ctx = context(invalid)
            with self.assertRaises(ui.DailyError):
                intercept.run(ctx)
            self.assertFalse(ctx.device.actions)

    def test_different_scene_overlay_missing_next_and_replaced_button_block_retry(self):
        replaced = skip_reward()
        replaced.btn("FullScreenButton")["button"]["path"] = "/different/FullScreenButton"
        missing = screen("DisasterTop", "Popup_SkipRewards")
        put(missing.popup, "FullScreenButton", enabled=True)
        for stale in (skip_reward(scene="IdleExploration"), confirmation(), replaced, missing,
                      reward("Popup_Confirm_Purchase", "FullScreenButton", scene="DisasterTop")):
            ctx = context(skip_reward(), stale)
            with self.assertRaises(ui.DailyError):
                combat.close_skip_reward(ctx, "DisasterTop", intercept.list_ready)
            self.assertEqual(ctx.device.actions, ["/test/FullScreenButton"])

    def test_bounded_confirmation_and_stop(self):
        ctx = context(*[skip_reward(str(i)) for i in range(4)])
        with self.assertRaisesRegex(ui.DailyError, "3 次"):
            combat.close_skip_reward(ctx, "DisasterTop", intercept.list_ready)
        self.assertEqual(ctx.device.actions, ["/test/FullScreenButton"] * 3)
        self.assertLess(self.clock.now, 10)
        ctx = context(skip_reward(), skip_reward())
        check = ctx.check

        def stop_after_click():
            if ctx.steps:
                raise ui.Stopped("已停止")
            check()

        ctx.check = stop_after_click
        with self.assertRaises(ui.Stopped):
            combat.close_skip_reward(ctx, "DisasterTop", intercept.list_ready)
        self.assertEqual(ctx.steps, 1)

    def test_expedition_resume_rechecks_remaining_attempts(self):
        confirm = confirmation("IdleExploration", "クエストをスキップします。")
        put(confirm.popup, "Box/Contents/Charenge", "挑戦回数【1/3】")
        start = stack(screen("IdleExploration"), screen("IdleExploration", expedition.DETAIL),
                      confirm, skip_reward(scene="IdleExploration"))
        after = screen("IdleExploration")
        put(after.ui, expedition.LIST + "/Box/ScrollerH/Container")
        for left in (0, 1):
            ctx = context(start, skip_reward(scene="IdleExploration"), after)
            card = expedition.Quest("探索", 3, True, left, 150)
            with patch.object(expedition, "cards", return_value=[(card, {})]):
                if left:
                    with self.assertRaisesRegex(ui.DailyError, "未按预期减少"):
                        expedition.run(ctx)
                else:
                    expedition.run(ctx)
            self.assertEqual(ctx.device.actions, ["/test/FullScreenButton"] * 2)

    def test_union_sweep_waits_for_the_list_not_the_drop_text(self):
        sweep = screen("UnionRequest", forces.SWEEP)
        put(sweep.popup, "Box/Contents/StageInfo/TextTitle", "STAGE80")
        start = stack(force_card(80, 3), sweep, reward(scene="UnionRequest"))
        changed = reward(scene="UnionRequest")
        put(changed.popup, "Box/Contents/Gold", "×150000")
        ctx = context(start, changed, force_card(80, 0))
        forces.run(ctx)
        self.assertEqual(ctx.device.actions, ["/test/FullScreenCloseButton"] * 2)

    def test_expedition_retries_only_the_receipt(self):
        confirm = confirmation("IdleExploration", "クエストをスキップします。")
        put(confirm.popup, "Box/Contents/Charenge", "挑戦回数【1/3】")
        after = screen("IdleExploration")
        put(after.ui, expedition.LIST + "/Box/ScrollerH/Container")
        ctx = context(confirm, skip_reward("×0", "IdleExploration"),
                      skip_reward("×10", "IdleExploration"), after)
        self.assertTrue(expedition.list_open(combat.collect_skip(ctx, confirm, 1)))
        self.assertEqual([p.split("/")[-1] for p in ctx.device.actions],
                         ["Button_Confirm", "FullScreenButton", "FullScreenButton"])

    def test_first_clear_waits_for_battle_result_before_next(self):
        first = reward(scene="ExploreResult")
        changed = reward(scene="ExploreResult")
        put(changed.popup, "Box/Contents/Exp", "500")
        result = screen("ExploreResult")
        put(result.ui, "UIRoot/UIGroup/LeftContents/ClearStatus/Status/Clear")
        put(result.ui, combat.NEXT, enabled=True)
        ctx = context(first, changed, result)
        self.assertTrue(combat.fight(ctx, "forces"))
        self.assertEqual([p.split("/")[-1] for p in ctx.device.actions],
                         ["FullScreenCloseButton", "FullScreenCloseButton", "Button_Next"])


if __name__ == "__main__":
    unittest.main()

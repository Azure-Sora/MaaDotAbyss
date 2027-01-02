"""本地连锁策略、实战预览保护、策略库及任务入口的离线验证。"""
import itertools
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from abyss_battle_test import ASSIST, AUTO, BACK, CANCEL, CENTER, COLLAPSE, FRONT, SWITCH, BattleDevice, fight
from abyss_refresh_test import frame, node
from dotabyss_agent import abyss_battle as battle, telemetry
from dotabyss_agent.battle_plans import (CRYSTALS, MAX_CONDITIONS, Condition, Plan, PlanState,
                                        Rule, Situation, SlotState)
from dotabyss_agent.daily import combat, ui
from dotabyss_agent.engine import Busy, RunEngine
from dotabyss_agent.settings import Preferences, write_json
from dotabyss_agent.strategy_editor import editor_specs, simulate

ID = "plan_" + "a" * 32
# 上一版用户可能已经保存过这套策略。它必须能继续执行，但不再是新建模板。
LEGACY = dict(id=ID, name="刚力双崩坏", gems=dict(assist="heal", back="collapse", front="power"),
              priority=[dict(slot="assist", trigger="lowest", threshold=50, reserve=True),
                        dict(slot="front", price="cut", amount=3, advance=True)],
              rotation=[dict(slot="front"), dict(slot="back", members=3), dict(slot="back", members=3)])
SAMPLE = Plan.parse(LEGACY)


def context(mana=10, price=5, **kw):
    return Situation(mana, {"front": SlotState(price, 3, True), "back": SlotState(4, 4, True),
                            "assist": SlotState(3, 2, True)}, **kw)


class RuleTests(unittest.TestCase):
    def test_offers_require_current_price_and_enough_mana_including_zero(self):
        for key, amount, cost, mana, expected in [
                ("cut", 3, 2, 2, True), ("cut", 3, 3, 10, False), ("cut", 3, 1, 1, True),
                ("discount", 0, 4, 4, True), ("discount", 0, 5, 10, False), ("discount", 0, 6, 10, False),
                ("max", 2, 2, 1, False), ("max", 2, 2, 2, True), ("max", 0, 0, 0, True),
                ("max", 0, None, 10, False), ("any", 0, -1, 10, False), ("any", 0, 4, None, False)]:
            rule = Rule.parse(dict(slot="front", price=key, amount=amount))
            plan = replace(SAMPLE, priority=(rule,), rotation=())
            self.assertEqual(bool(PlanState(plan).choose(context(mana, cost), 0)), expected, (key, cost, mana))

    def test_discount_cannot_repeat_without_reset(self):
        state = PlanState(replace(SAMPLE, rotation=()))
        action = state.choose(context(2, 2), 0)
        self.assertFalse(state.confirm(action, 0, members=2, mana=2))
        for price in (2, None, 2, 5):
            self.assertIsNone(state.choose(context(5, price), 1))
        self.assertEqual(state.choose(context(2, 2), 2), action)

    def test_emergency_can_reserve_or_yield_and_does_not_skip_the_rotation(self):
        state = PlanState(SAMPLE)
        self.assertIsNone(state.choose(context(2, 2, lowest=50), 0))
        self.assertIn("回复", state.waiting)
        emergency = state.choose(context(6, 2, lowest=50), 1)
        self.assertEqual(emergency.rule.slot, "assist")
        state.confirm(emergency, 1, members=2, mana=6)
        self.assertEqual(state.cursor, 0)
        offer = state.choose(context(2, 2, lowest=51), 2)
        self.assertTrue(state.confirm(offer, 2, members=1, mana=2))
        self.assertEqual(state.cursor, 1)
        for i in [1, 2, 0, 1]:
            action = state.choose(context(), 3)
            self.assertTrue(action.rotation)
            self.assertEqual(action.index, i)
            state.confirm(action, 3, members=4, mana=10)
        self.assertEqual(state.uses, [1, 1])
        rule = replace(SAMPLE.priority[0], reserve=False)
        plan = replace(SAMPLE, priority=(rule, SAMPLE.priority[1]))
        self.assertEqual(PlanState(plan).choose(context(2, 2, lowest=15), 0).index, 1)

    def test_credit_requires_the_same_slot_matching_members_and_mana(self):
        for front, num, power, enabled, expected in [
                (True, 3, 6, True, 1), (False, 3, 6, True, 0),
                (True, 2, 6, True, 0), (True, 3, 5, True, 0), (True, 3, 6, False, 0)]:
            state = PlanState(replace(SAMPLE, rotation=(Rule("front" if front else "back", 3, 6), Rule("back")),
                                      priority=(replace(SAMPLE.priority[1], advance=enabled),)))
            action = state.choose(context(power, 2), 1)
            state.confirm(action, 1, members=num, mana=power)
            self.assertEqual(state.cursor, expected)

    def test_triggers_are_inclusive_and_ignore_missing_values(self):
        for trigger, threshold, arg, value, outside in [
                ("lowest", 50, "lowest", 50, 51), ("average", 70, "average", 70, 70.1),
                ("fallen", 2, "fallen", 2, 1), ("last", 10, "remaining", 10, 11),
                ("shield", 0, "shield", True, False), ("before", 0, "before", True, False)]:
            rule = Rule.parse(dict(slot="back", trigger=trigger, threshold=threshold, scope="boss"))
            state = PlanState(SAMPLE)
            self.assertTrue(state.matches(rule, context(room="boss", **{arg: value})))
            self.assertFalse(state.matches(rule, context(room="battle", **{arg: value})))
            self.assertFalse(state.matches(rule, context(room="boss", **{arg: outside})))
            self.assertFalse(state.matches(rule, context(room="boss")))

    def test_all_in_each_group_and_any_between_groups(self):
        groups = ((Condition("shield"), Condition("last", 20, "le")),
                  (Condition("lowest", 40, "le"), Condition("average", 75, "ge")))
        rule = Rule("back", scope="boss", members=3, mana=5, groups=groups)
        state = PlanState(replace(SAMPLE, priority=(rule,), rotation=()))
        for shield, secs, low, avg, ok in [
                (True, 20, None, None, True), (False, 15, 40, 75, True),
                (False, 15, 40, 74, False), (True, 21, 41, 99, False),
                (True, None, 20, 80, True), (False, 5, None, 100, False)]:
            ctx = context(5, room="boss", shield=shield, remaining=secs, lowest=low, average=avg)
            self.assertEqual(bool(state.choose(ctx, 0)), ok)
            self.assertIsNone(state.choose(replace(ctx, room="elite"), 0))
            self.assertIsNone(state.choose(replace(ctx, mana=4), 0))
            self.assertFalse(state.matches(rule, ctx, portraits=2))
        self.assertEqual(Plan.parse(state.plan.export()), state.plan)

    def test_discount_blocks_only_the_price_branch_and_never_waives_cost(self):
        rule = Rule("front", groups=((Condition("cut", 3), Condition("members", 3, "ge")),
                                     (Condition("last", 5, "le"),)))
        state = PlanState(replace(SAMPLE, priority=(rule,), rotation=()))
        self.assertIsNone(state.choose(context(1, 2, remaining=4), 0))
        self.assertIsNone(state.choose(context(10, 3), 0))
        action = state.choose(context(2, 2), 0)
        state.confirm(action, 0, members=3, mana=2)
        self.assertIsNone(state.choose(context(2, 2), 1))
        self.assertEqual(state.choose(context(2, 2, remaining=5), 1).price, 2)
        self.assertIsNone(state.choose(context(2, None, remaining=4), 1))
        self.assertIsNone(state.choose(context(2, 5, remaining=4), 2))
        self.assertEqual(state.choose(context(2, 2), 3).price, 2)

    def test_conditions_and_thresholds_share_limits_across_branches(self):
        rule = Rule("assist", groups=((Condition("fallen", 1, "ge"), Condition("lowest", 60, "ge")),
                                      (Condition("mana", 9, "ge"), Condition("before"))),
                    limit=1, reserve=True)
        state = PlanState(replace(SAMPLE, priority=(rule, Rule("front"))))
        self.assertEqual(state.choose(context(2, 2, fallen=1, lowest=59), 0).rule.slot, "front")
        self.assertIsNone(state.choose(context(2, 2, fallen=1, lowest=60), 1))
        self.assertIn("回复", state.waiting)
        action = state.choose(context(9, before=True), 2)
        self.assertEqual(action.rule.slot, "assist")
        state.confirm(action, 2, members=2, mana=9)
        self.assertEqual(state.choose(context(9, fallen=1, lowest=80), 3).rule.slot, "front")
        self.assertEqual(state.cursor, 0)

    def test_trial_reuses_same_decisions_and_charges_on_commit_only(self):
        state = PlanState(SAMPLE)
        data = dict(mana=2, lowest=100, average=100, elapsed=5, phase="normal", remaining=40,
                    room="battle", fallen=0, members=dict(assist=2, front=3, back=4),
                    costs=dict(assist=3, front=2, back=4))
        view = simulate(state, data)
        self.assertEqual((view["slot"], view["price"], view["cursor"]), ("front", 2, 0))
        self.assertEqual(simulate(state, data), view)
        self.assertEqual(state.uses, [0, 0])
        self.assertEqual(simulate(state, data, True)["cursor"], 1)
        self.assertEqual(simulate(state, {**data, "mana": 4})["slot"], "back")


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.bot = battle.BattleController(room="battle")
        self.messages = []

    def act(self, plan=SAMPLE, now=0, clock=None, **kw):
        t = fight(**kw)
        if clock:
            t["canvases"][-1]["children"].append(
                node("UIExplore_TopRight_ver2", node("TimeBase", node("Text Count", text=clock))))
        d = BattleDevice(t)
        self.bot.step(d, t, plan, now, self.messages.append)
        return d.clicks

    def test_real_price_is_checked_in_hud_and_preview(self):
        self.assertEqual(self.act(mana=1, front_cost=2), [])
        self.assertEqual(self.act(mana=2, front_cost=2, front_enabled=False), [])
        self.assertEqual(self.act(mana=2, front_cost=2), [FRONT])
        self.assertEqual(self.act(now=.3, mana=2, front_cost=2, preview="热情能量水晶【刚力】"), [CENTER])
        self.assertEqual(self.bot.plan_state.cursor, 1)
        self.assertEqual(self.bot.slot_casts, dict(assist=0, back=0, front=1))
        self.assertIn("2 费（原 5）", self.messages[-1])
        self.assertEqual(self.act(now=1, mana=2, front_cost=2, preview="刚力"), [])
        self.assertEqual(self.act(now=2, front_cost=5), [BACK])
        self.assertEqual(self.act(now=3, preview="崩坏", portraits=2), [CANCEL])
        self.assertEqual(self.bot.plan_state.cursor, 1)

    def test_missing_changed_price_lost_mana_and_partial_preview_do_not_spend(self):
        for change in [dict(front_cost=5), dict(front_cost=None), dict(portraits=0),
                       dict(mana=1), dict(auto=True), dict(preview="")]:
            self.setUp()
            current = dict(front_cost=2, mana=2)
            self.assertEqual(self.act(**current), [FRONT])
            invalid = {**current, "preview": "刚力", **change}
            self.assertEqual(self.act(now=.2, **invalid), [])
            self.assertEqual(self.act(now=1, **invalid), [CANCEL])
            self.assertEqual(self.bot.count, 0)
            self.assertEqual(self.bot.plan_state.cursor, 0)
            self.assertEqual(self.act(now=2, **current), [FRONT])

    def test_wrong_same_cost_crystal_blocks_just_one_slot_and_never_auto_equips(self):
        plan = replace(SAMPLE, rotation=(Rule("back"),))
        self.assertEqual(self.act(plan), [BACK])
        self.assertEqual(self.act(plan, now=1, preview="冲击能量水晶【虚空】"), [CANCEL])
        self.assertEqual(self.act(plan, now=2), [])
        self.assertIn("不符", self.bot.plan_status)
        self.assertEqual(self.act(plan, now=3, hp=[32], assist_cost=3), [ASSIST])
        self.assertEqual(self.act(plan, now=4, hp=[32], assist_cost=3, preview="能量水晶【回复】"), [CENTER])
        self.assertEqual(self.bot.slot_casts, dict(assist=1, back=0, front=0))
        self.assertEqual(self.bot.plan_state.blocked, {"back"})
        self.assertEqual(self.act(plan, now=5, front_cost=2), [FRONT])

    def test_switch_cancels_owned_previews_and_ignores_manual_ones(self):
        for old, new in [(SAMPLE, AUTO), (COLLAPSE, SAMPLE), (SAMPLE, COLLAPSE),
                         (SAMPLE, replace(SAMPLE, label="B"))]:
            self.setUp()
            self.assertEqual(self.act(old, front_cost=5, mana=5), [BACK if old is COLLAPSE else FRONT])
            self.assertEqual(self.act(new, now=.1, preview="崩坏" if old is COLLAPSE else "刚力"), [CANCEL])
            self.assertFalse(self.bot.count)
            self.assertIsNone(self.bot.action)
        self.setUp()
        self.assertFalse(self.act(preview="刚力"))
        self.assertFalse(self.act(AUTO, now=10, preview="回复"))
        self.assertEqual(self.act(AUTO, now=11), [SWITCH + "Off"])

    def test_custom_plan_never_runs_builtin_fallbacks(self):
        self.bot = battle.BattleController(allow_revive=True)
        never = replace(SAMPLE, priority=(Rule("back", groups=((Condition("shield"),),)),), rotation=())
        self.assertFalse(self.act(never, now=1, fallen=[3], mana=10, front_cost=0))
        self.assertEqual(self.act(never, now=2, shield=True), [BACK])
        self.assertEqual(self.act(never, now=3, preview="崩坏", shield=False), [CANCEL])
        self.assertFalse(self.bot.count)

    def test_recheck_groups_on_preview_using_visible_portraits_and_new_hp(self):
        rule = Rule("back", groups=((Condition("shield"), Condition("members", 3, "ge")),
                                    (Condition("lowest", 40, "le"),)))
        plan = replace(SAMPLE, priority=(rule,), rotation=())
        self.assertEqual(self.act(plan, shield=True, hp=[90]), [BACK])
        self.assertEqual(self.act(plan, now=1, shield=True, hp=[90], preview="崩坏", portraits=2), [CANCEL])
        self.assertEqual(self.act(plan, now=2, hp=[40]), [BACK])
        self.assertEqual(self.act(plan, now=3, hp=[70], preview="崩坏"), [CANCEL])
        self.assertEqual(self.bot.count, 0)
        self.assertEqual(self.act(plan, now=4, hp=[30]), [BACK])
        self.assertEqual(self.act(plan, now=5, hp=[30], preview="崩坏", portraits=2), [CENTER])
        self.assertEqual(self.bot.count, 1)

    def test_incomplete_gauges_cannot_pass_a_safe_hp_check(self):
        safe = Rule("back", groups=((Condition("lowest", 60, "ge"),),))
        low = Rule("assist", groups=((Condition("lowest", 40, "le"),),))
        plan = replace(SAMPLE, priority=(safe, low), rotation=())
        self.assertEqual(self.act(plan, hp=[100, None]), [])
        self.assertEqual(self.act(plan, now=1, hp=[90, 60]), [BACK])
        self.assertEqual(self.act(plan, now=2, hp=[90, None], preview="崩坏"), [CANCEL])
        self.assertEqual(self.act(plan, now=3, hp=[None, 40], assist_cost=3), [ASSIST])

    def test_returning_to_same_plan_preserves_step_and_fight_limits(self):
        plan = replace(SAMPLE, priority=(Rule("assist", limit=1),))
        self.assertEqual(self.act(plan, assist_cost=3), [ASSIST])
        self.assertEqual(self.act(plan, now=1, assist_cost=3, preview="回复"), [CENTER])
        self.assertEqual(self.act(plan, now=2, front_cost=5, mana=5), [FRONT])
        self.assertEqual(self.act(plan, now=3, front_cost=5, mana=5, preview="刚力"), [CENTER])
        self.assertFalse(self.act(AUTO, now=4, auto=True))
        self.assertEqual(self.act(plan, now=5, assist_cost=3, mana=10), [BACK])
        self.assertEqual(self.bot.plan_state.uses, [1])
        self.assertEqual(self.bot.plan_state.cursor, 1)
        self.assertEqual(self.bot.count, 2)

    def test_cooldown_uses_game_seconds_and_limit_is_per_fight(self):
        plan = replace(SAMPLE, priority=(Rule("back", cooldown=10, limit=2),), rotation=())
        self.assertEqual(self.act(plan, clock="02:01"), [BACK])
        self.assertEqual(self.act(plan, now=1, clock="02:00", preview="崩坏"), [CENTER])
        self.assertFalse(self.act(plan, now=30, clock="02:00"))
        self.assertFalse(self.act(plan, now=31, clock="01:51"))
        self.assertEqual(self.act(plan, now=32, clock="01:50"), [BACK])
        self.assertEqual(self.act(plan, now=33, clock="01:50", preview="崩壊"), [CENTER])
        self.assertFalse(self.act(plan, now=34, clock="00:30"))
        self.bot = battle.BattleController()
        self.assertEqual(self.act(plan), [BACK])

    def test_daily_custom_rules_use_their_own_task_scope(self):
        for room in ("forces", "expedition"):
            plan = replace(SAMPLE, priority=(Rule("back", scope="intercept"), Rule("front", scope=room)),
                           rotation=())
            dev = BattleDevice(fight(auto=True), fight(front_cost=2), fight(front_cost=2, preview="【剛力】"),
                               frame(scene="ExploreResult"))
            ctx = ui.Session(dev, self.messages.append, strategy=plan)
            with patch.object(battle, "time") as clock:
                clock.monotonic.side_effect = itertools.count(0, .25)
                self.assertEqual(combat.battle(ctx, room), 1)
            self.assertEqual(dev.clicks, [SWITCH + "On", FRONT, CENTER])

    def test_intercept_lifecycle_and_counters(self):
        plan = replace(SAMPLE, priority=(Rule("front", groups=((Condition("cut", 3),),), scope="intercept"),),
                       rotation=())
        dev = BattleDevice(*(dict(fight(**kw), scene="DisasterBattle") for kw in [
            dict(auto=True), dict(front_cost=2, mana=2), dict(front_cost=2, mana=2, preview="【剛力】")]),
            frame(scene="DisasterResult"))
        view = {}
        with patch.object(battle, "time") as clock, telemetry.observe(lambda e, d: telemetry.update(view, e, d)):
            clock.monotonic.side_effect = itertools.count(0, .25)
            casts = battle.play_battle(dev, lambda: plan, result_scene="DisasterResult", log=self.messages.append)
        self.assertEqual(dev.clicks, [SWITCH + "On", FRONT, CENTER])
        self.assertEqual((casts, view["casts"], view["custom"]), (1, 1, True))
        self.assertEqual(view["battle"]["slotCasts"]["front"], 1)
        self.assertFalse(view["battle"]["active"])


class LibraryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.prefs = Preferences(self.root)
        self.engine = RunEngine(self.prefs, Mock())

    def test_crystal_catalog_and_valid_templates(self):
        self.assertEqual(len(CRYSTALS), 11)
        self.assertEqual([t["name"] for t in editor_specs()["templates"]], ["条件优先", "单招起步"])
        for crystal in CRYSTALS.values():
            self.assertTrue(crystal.matches("能量水晶【" + crystal.name + "】"))
            self.assertFalse(crystal.matches("【" + crystal.name + "改】"))
        for template in editor_specs()["templates"]:
            plan = self.engine.save_plan(template)
            self.assertEqual(Plan.parse(plan.export()), plan)
            self.assertEqual(Preferences(self.root).resolve_strategy(plan.label), plan)

    def test_bad_rules_never_replace_last_good_plan(self):
        plan = self.prefs.save_plan(editor_specs()["templates"][0])
        original = self.prefs.plan_file.read_bytes()
        raw = plan.export()
        for partial in [
                dict(id="auto"), dict(name="  "), dict(name="自动战斗"), dict(name="COLLAPSE"),
                dict(gems={**raw["gems"], "front": "void"}), dict(priority=[], rotation=[]),
                dict(rotation=[dict(slot="front", price="max")]), dict(rotation=[dict(slot="front")] * 25),
                dict(priority=[dict(slot="front", mana=True)]), dict(priority=[dict(slot="back", members=5)]),
                dict(priority=[dict(slot="front", price="cut", amount=0)]),
                dict(priority=[dict(slot="back", trigger="average", threshold=101)]),
                dict(priority=[dict(slot="assist", enabled=False)], rotation=[]),
                dict(priority=[dict(slot="assist", price="max", amount=plan.crystal("assist").cost + 1)])]:
            with self.assertRaises(ValueError, msg=partial):
                self.prefs.save_plan({**raw, **partial})
        with patch("dotabyss_agent.settings.os.replace", side_effect=PermissionError), self.assertRaises(OSError):
            self.prefs.save_plan({**raw, "name": "写入失败"})
        self.assertEqual(self.prefs.plan_file.read_bytes(), original)
        self.assertEqual(self.prefs.resolve_strategy(plan.value), plan)

    def test_v1_file_reads_without_writes_then_saves_as_groups_with_same_id(self):
        row = dict(slot="front", price="cut", amount=3, trigger="last", threshold=10)
        write_json(self.prefs.plan_file, {"version": 1, "strategies": [{**LEGACY, "priority": [row]}]})
        original = self.prefs.plan_file.read_bytes()
        prefs = Preferences(self.root)
        self.assertEqual(prefs.plan_file.read_bytes(), original)
        plan = prefs.resolve_strategy(ID)
        self.assertEqual(plan.label, LEGACY["name"])
        self.assertEqual(plan.priority[0].groups, ((Condition("last", 10, "le"), Condition("cut", 3)),))
        state = PlanState(replace(plan, rotation=()))
        self.assertIsNone(state.choose(context(10, 5, remaining=10), 0))
        self.assertIsNone(state.choose(context(10, 2, remaining=11), 0))
        self.assertEqual(state.choose(context(2, 2, remaining=10), 0).price, 2)
        prefs.save_plan(plan.export())
        self.assertEqual(json.loads(prefs.plan_file.read_bytes())["version"], 2)
        self.assertEqual(Preferences(self.root).resolve_strategy(ID), plan)

    def test_bad_condition_groups_fail_closed(self):
        for groups in [None, [1], [[]], [[{}]], [[None]], [["shield"]], [[dict(kind="always")]],
                       [[dict(kind="shield", value=1)]], [[dict(kind="before", op="le")]],
                       [[dict(kind="mana", value=True, op="le")]], [[dict(kind="lowest", value=1, op="<")]],
                       [[dict(kind="members", value=6, op="ge")]], [[dict(kind="cut", value=6)]],
                       [[dict(kind="shield")] * MAX_CONDITIONS, [dict(kind="before")]]]:
            with self.assertRaises(ValueError, msg=groups):
                Plan.parse({**LEGACY, "priority": [dict(slot="front", groups=groups)]})
        with self.assertRaises(ValueError):
            Plan.parse({**LEGACY, "priority": [dict(slot="back", trigger="shield", groups=[])]})

    def test_shared_plan_identity_survives_rename_and_active_deletion_is_refused(self):
        plan = self.engine.save_plan(editor_specs()["templates"][0])
        self.prefs.set_daily(["adventure_intercept"], plan.value)
        for key in ("refresh", "classic"):
            self.engine.set_strategy(key, plan.value)
        self.engine.save_plan(dict(plan.export(), name="轮换二"))
        restored = Preferences(self.root)
        self.assertEqual(restored.resolve_strategy(plan.value).label, "轮换二")
        self.assertEqual(restored.strategy_uses(plan.value), ["日常战斗", "刷新版深渊", "旧版深渊"])
        with self.assertRaises(ValueError):
            self.engine.delete_plan(plan.value)
        for key in ("refresh", "classic"):
            self.engine.set_strategy(key, "auto")
        self.prefs.set_daily([], "collapse")
        self.engine._run = dict(strategy=plan.value, running=True)
        with self.assertRaises(Busy):
            self.engine.save_plan(plan.export())
        with self.assertRaises(Busy):
            self.engine.delete_plan(plan.value)
        self.engine._run = {}
        self.engine.delete_plan(plan.value)
        self.assertEqual(Preferences(self.root).plans, {})

    def test_missing_and_damaged_library_fail_before_any_game_action(self):
        for broken in [None, [], {"version": 3, "strategies": []}, {"version": 1, "strategies": [{}]}]:
            write_json(self.prefs.path("daily"), {"strategy": ID})
            write_json(self.prefs.path("refresh"), {"battle_strategy": ID})
            if broken is not None:
                write_json(self.prefs.plan_file, broken)
            prefs = Preferences(self.root)
            engine = RunEngine(prefs, Mock())
            with self.assertRaises(ValueError):
                engine.start_abyss("refresh")
            with self.assertRaises(ValueError):
                engine.start_daily(["adventure_intercept"])
            engine.factory.assert_not_called()
            if broken is not None:
                before = prefs.plan_file.read_bytes()
                with self.assertRaises(ValueError):
                    engine.save_plan(editor_specs()["templates"][0])
                self.assertEqual(before, prefs.plan_file.read_bytes())


if __name__ == "__main__":
    unittest.main()

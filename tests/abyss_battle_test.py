"""战斗界面离线回放。python tests/abyss_battle_test.py，不连接游戏。"""
import itertools
import unittest
from unittest.mock import patch

from abyss_refresh_test import Replay, a, frame, map_frame, node, button
from dotabyss_agent import abyss_battle as b
from dotabyss_agent.abyss_modes import AbyssMode
from dotabyss_agent.device_bridge import BridgeError
from poc.abyss_run import parse_args

AUTO, COLLAPSE = b.BattleStrategy.AUTO, b.BattleStrategy.COLLAPSE
ROOT = "/Exploration/UICanvas/UIExplore_BottomRight_ver2/Root/"
BACK = ROOT + "ManaGemSlot/BaseManaGemSlotSet_Ver3_02/Root_Button"
FRONT = BACK.replace("_02/", "_01/")
ASSIST = BACK.replace("_02/", "_03/")
CANCEL = ROOT + "CancelButton/Button_Oblique_L"
CENTER = "/Exploration/UICanvas/UIExplore_Center/Button"
SWITCH = ROOT + "AutoSelect/BaseButton_S_Explore_Auto"
POS = {ASSIST: (938, 562), BACK: (1068, 562), FRONT: (1198, 562), CANCEL: (1140, 640),
       CENTER: (640, 360), SWITCH + "On": (967, 677), SWITCH + "Off": (967, 677)}


def control(path, *children, enabled=True):
    x, y = POS[path]
    n = button(path, *children, enabled=enabled)
    n["screen"] = [x - 55, y - 20, x + 55, y + 20]
    return n


def fight(parts=("On", "Effect+On", "On", "Off"), mana=4, cost=4, auto=False,
          preview=None, portraits=3, enabled=True, paused=False, markers=0, shield=False,
          fallen=None, assist_cost=6, assist_enabled=True, hp=None,
          front_cost=3, front_enabled=True, front_parts=("On", "Effect+On"), **kw):
    t = frame(scene="ExplorationBattle", **kw)

    def gem(slot):
        path, amount, clickable, states = {
            "01": (FRONT, front_cost, front_enabled, front_parts),
            "02": (BACK, cost, enabled, parts),
            "03": (ASSIST, assist_cost, assist_enabled, ("On", "On")),
        }[slot]
        icons = [node(f"ChainParts ({i})", *(node(key) for key in state.split("+")),
                      node("On", active=False)) for i, state in enumerate(states)]
        bg = node("Bg_On", node("Mana", node("Mana", node("TextMana", text=str(amount)))),
                  node("ChainList Variant", *icons))
        ctrl = control(path, bg, enabled=clickable)
        return node("BaseManaGemSlotSet_Ver3_" + slot, ctrl, active=preview is None)

    gauge = node("ManaGage", node("Text", text=str(mana), active=mana != 10),
                 node("GFontMax", active=mana == 10),
                 node("Mana", *(node("Mana" + str(i)) for i in range(1, 11))))
    root = node("Root", node("ManaGemSlot", gem("03"), gem("02"), gem("01")), gauge,
                node("AutoSelect", control(SWITCH + ("On" if auto else "Off"))),
                node("PauseSelect", node("BaseButton_S_Explore_Pause" + ("On" if paused else "Off"))))
    ui = node("UICanvas", node("UIExplore_BottomRight_ver2", root))
    if fallen is not None or hp is not None:
        party = []
        for i, value in enumerate(hp if hp is not None else [None] * 7, 1):
            gauge = node("Gauge") if value is None else node("Gauge", hpPercent=value)
            party.append(node("StatBase(Clone)", node("Anim", node("HpGauge", gauge),
                              node("Death", active=i in (fallen or ())))))
        line = node("StatIconLine", node("StatBase_Assist(Clone)", node("Anim", node("Death"))),
                    node("StatBase(Clone)", node("Anim", node("Death")), active=False), *party)
        ui["children"].append(node("UIExplore_BottomLeft_ver3", node("Root", node("Bottom", line))))
    if markers or shield:
        bar = node("BarBg", *(node("AssaultMarker(Clone)") for _ in range(markers)),
                   node("AssaultMarker(Clone)", active=False), node("EnemySupportMarker(Clone)"))
        hp = node("HPGroup", node("BossHpBar", node("BossBg", bar)),
                  node("AssaultMarkerRoot", node("AssaultMarker")),
                  node("AssaultHpBar", node("BarBg"), active=shield not in (False, "broken")),
                  node("AssaultInParticle", active=shield == "start"),
                  node("BgOver", active=shield in (True, "broken")))
        ui["children"].append(node("UIExplore_TopBossHp", node("Root", node("HPButton", hp))))
    if preview is not None:
        root["children"].append(node("CancelButton", control(CANCEL)))
        cut = node("CutIn", *(node(f"ForceChain_CutIn0{i}", node("ForceChain_CutIn_ManaSelect"),
                                   active=i < portraits) for i in range(5)))
        ui["children"] += [
            node("UIExplore_Center", control(CENTER, node("Circle", cut))),
            node("UIExplore_ManaGemStat", node("BG", node("ManaGemName", node("ManaGemName", text=preview))))]
    t["canvases"].append(ui)
    return t


class BattleDevice(Replay):
    def click_ui(self, x, y):
        path = next(n["button"]["path"] for n, on in a._walk_active_tree(self.steps[0])
                    if on and n.get("button", {}).get("interactable")
                    and POS.get(n["button"]["path"]) == (x, y))
        self.click_by_path(path)
        return path + "/Target"


class BattleTests(unittest.TestCase):
    def act(self, bot, tree, now=0, strategy=COLLAPSE):
        dev = BattleDevice(tree)
        bot.step(dev, tree, strategy, now, lambda *_: None)
        return dev.clicks

    def test_hp_from_living_party_only_and_older_bridge(self):
        for hp, dead, lowest, average, low in [
                ([100, 100, 0], [3], 100, 100, False),
                ([50, 100, 100], [], 50, 250 / 3, True),
                ([51, 100, 100], [], 51, 251 / 3, False),
                ([62, 78, 0], [3], 62, 70, True),
                ([62, 79], [], 62, 70.5, False),
                ([0, 0], [1, 2], None, None, False),
                ([60, 60, None], [], 60, None, False),
                ([38, None], [], 38, None, True),
                ([False, -1, 101, "0"], [], None, None, False),
                (None, [1], None, None, False)]:
            hud = b.read_battle(fight(hp=hp, fallen=dead))
            self.assertEqual((hud.fallen, hud.lowest_hp, hud.average_hp, hud.low_hp),
                             (tuple(dead), lowest, average, low), hp)

    def test_low_hp_and_new_loss_break_hold_without_lowering_requirements(self):
        for change in [dict(hp=[50, 100]), dict(hp=[70, 70]), dict(fallen=[1])]:
            bot = b.BattleController(reserve_for_shield=True)
            bot.casts = 1
            self.assertEqual(self.act(bot, fight(markers=3, hp=[100, 100])), [])
            self.assertEqual(bot.hold_until, 6)
            self.assertEqual(self.act(bot, fight(markers=2, **change), 1), [BACK])
            self.assertEqual(bot.hold_until, 0)
            self.assertEqual(self.act(bot, fight(preview="崩坏", **change), 1.3), [CENTER])
        for opts in [dict(enabled=False), dict(mana=3), dict(parts=("On", "On"))]:
            self.assertFalse(self.act(b.BattleController(), fight(hp=[10], **opts)))

    def test_healing_overrides_revive_saving_and_unsafe_preview(self):
        bot = b.BattleController(allow_revive=True)
        quiet = dict(fallen=[1], hp=[0, 100, 100])
        hurt = dict(fallen=[1], hp=[0, 35, 100])
        self.assertEqual(self.act(bot, fight(**quiet)), [])
        self.assertTrue(bot.saving_for_revive)
        self.assertEqual(self.act(bot, fight(**hurt), 1), [BACK])
        self.assertFalse(bot.saving_for_revive)
        self.assertEqual(self.act(bot, fight(preview="崩坏", **hurt), 2), [CENTER])
        self.assertEqual(self.act(bot, fight(mana=6, **quiet), 3), [ASSIST])
        self.assertEqual(self.act(bot, fight(mana=6, preview="复活", **hurt), 4), [CANCEL])
        self.assertEqual(self.act(bot, fight(mana=6, **hurt), 5), [BACK])
        self.assertTrue(bot.allow_revive)

    def test_front_only_if_explicitly_free_and_usable(self):
        for price in [3, None, "", "?", "0/3", -1]:
            self.assertFalse(self.act(b.BattleController(), fight(mana=0, front_cost=price)))
        for opts in [dict(front_parts=("Off", "Effect")), dict(front_enabled=False),
                     dict(paused=True), dict(loading=True), dict(preview="其他")]:
            self.assertFalse(self.act(b.BattleController(), fight(mana=0, front_cost=0, **opts)))
        self.assertFalse(self.act(b.BattleController(), fight(auto=True, front_cost=0), strategy=AUTO))
        self.assertEqual(self.act(b.BattleController(), fight(auto=True, front_cost=0)), [SWITCH + "On"])

    def test_free_front_is_generic_and_once_per_discount(self):
        bot = b.BattleController()
        free = fight(mana=0, front_cost=0, front_parts=("Effect+On", "Off"))
        preview = fight(mana=0, front_cost=0, preview="任意前排水晶", portraits=1)
        for i, (tree, expected) in enumerate([
                (free, [FRONT]), (preview, [CENTER]), (preview, []), (free, []),
                (fight(mana=0, front_cost=None), []), (free, []),
                (fight(mana=0, front_cost=3), []), (free, [FRONT]), (preview, [CENTER])]):
            self.assertEqual(self.act(bot, tree, i), expected, i)
        self.assertEqual((bot.casts, bot.front_casts), (0, 2))

    def test_free_front_rechecks_preview_and_strategy(self):
        for price, name, portraits, mode in [(3, "烈风", 2, COLLAPSE), (None, "烈风", 2, COLLAPSE),
                                             (0, "", 2, COLLAPSE), (0, "烈风", 0, COLLAPSE),
                                             (0, "烈风", 2, AUTO)]:
            bot = b.BattleController()
            self.assertEqual(self.act(bot, fight(front_cost=0)), [FRONT])
            preview = fight(front_cost=price, preview=name, portraits=portraits)
            self.assertEqual(self.act(bot, preview, 1, mode), [CANCEL])
            self.assertEqual((bot.casts, bot.front_casts), (0, 0))
            self.assertEqual(self.act(bot, fight(), 2), [BACK])

    def test_free_front_never_delays_urgent_back_or_available_resurrection(self):
        for tree in [fight(front_cost=0, mana=6), fight(front_cost=0, shield=True),
                     fight(front_cost=0, hp=[46]), self.timed("00:10", front_cost=0)]:
            bot = b.BattleController(reserve_for_shield=True)
            bot.casts = 1
            self.assertEqual(self.act(bot, tree), [BACK])
        bot = b.BattleController()
        self.assertFalse(self.act(bot, self.pair_frame(front_cost=0)))
        self.assertEqual(self.act(bot, self.pair_frame(front_cost=0), 2), [BACK])
        bot = b.BattleController(allow_revive=True)
        self.assertEqual(self.act(bot, fight(fallen=[3], mana=6, front_cost=0)), [ASSIST])

    def test_free_front_during_hold_preserves_mana_target_and_back_count(self):
        for boss in (True, False):
            bot = b.BattleController(reserve_for_shield=boss, allow_revive=not boss)
            bot.casts = 1
            args = dict(markers=2) if boss else dict(fallen=[1])
            self.assertEqual(self.act(bot, fight(front_cost=0, **args)), [FRONT])
            self.assertEqual(self.act(bot, fight(front_cost=0, preview="烈风", **args), .5), [CENTER])
            self.assertEqual((bot.casts, bot.front_casts), (1, 1))
            self.assertEqual(self.act(bot, fight(mana=5, **args), 1), [])
            self.assertEqual(self.act(bot, fight(mana=6, **args), 2), [BACK if boss else ASSIST])

    def test_ignore_boss_spawn_and_break_animation(self):
        self.assertFalse(b.read_battle(fight(markers=3, shield="spawn")).shield)
        self.assertTrue(b.read_battle(fight(markers=2, shield="start")).shield)
        self.assertTrue(b.read_battle(fight(markers=2, shield=True)).shield)
        self.assertFalse(b.read_battle(fight(markers=1, shield="broken")).shield)

    def test_reserve_one_cast_before_first_shield_then_spend(self):
        frames = [fight(markers=3, mana=6), fight(preview="崩坏"),
                  fight(markers=3, mana=4), fight(markers=3, mana=5),
                  fight(markers=3, mana=6), fight(preview="崩坏"),
                  fight(markers=2, mana=4), fight(markers=2, mana=4, shield=True),
                  fight(preview="崩坏", shield=True), fight(markers=1, mana=4), fight(preview="崩坏")]
        self.assertEqual(b.read_battle(frames[0]).markers, 3)
        bot = b.BattleController(reserve_for_shield=True)
        logs, taps = [], []
        for i, tree in enumerate(frames):
            dev = BattleDevice(tree)
            bot.step(dev, tree, COLLAPSE, i, logs.append)
            taps.extend((i, path) for path in dev.clicks)
        self.assertEqual(taps, [(0, BACK), (1, CENTER), (4, BACK), (5, CENTER),
                                (7, BACK), (8, CENTER), (9, BACK), (10, CENTER)])
        self.assertEqual(bot.casts, 4)
        self.assertEqual(sum("紫盾已出现" in s for s in logs), 1)

    def test_first_dot_never_raises_the_six_mana_cap(self):
        for last in [fight(markers=2, mana=4, shield=True), fight(markers=2, mana=6),
                     fight(markers=2, mana=7), fight(markers=2, mana=10),
                     fight(markers=0, mana=4), self.timed("00:10", markers=2, mana=4)]:
            bot = b.BattleController(reserve_for_shield=True)
            bot.casts = 1
            logs = []
            for t in [fight(markers=3, mana=4), fight(markers=2, mana=5)]:
                dev = BattleDevice(t)
                bot.step(dev, t, COLLAPSE, 0, logs.append)
                self.assertFalse(dev.clicks)
                self.assertEqual(bot.hold_until, 6)
            self.assertEqual(len(logs), 1)
            dev = BattleDevice(last)
            bot.step(dev, last, COLLAPSE, 1, logs.append)
            self.assertEqual(dev.clicks, [BACK])
            self.assertEqual(bot.hold_until, 0)

    def test_shield_never_bypasses_skill_conditions(self):
        bot = b.BattleController(reserve_for_shield=True)
        bot.casts = 1
        for i, kw in enumerate([dict(mana=3), dict(parts=("On", "On", "Off", "Off")),
                                dict(enabled=False), dict(paused=True)]):
            t = fight(shield=True, markers=2, **kw)
            dev = BattleDevice(t)
            bot.step(dev, t, COLLAPSE, i, lambda *_: None)
            self.assertFalse(dev.clicks)
        self.assertEqual(bot.casts, 1)

    def test_shield_reserve_fallbacks_and_auto_switch(self):
        for reserve, active, strategy, path in [
                (False, fight(markers=3), COLLAPSE, BACK),
                (True, fight(), COLLAPSE, BACK),
                (True, fight(markers=3, cost=3, mana=6), COLLAPSE, BACK),
                (True, fight(markers=2, cost=6, mana=10), COLLAPSE, BACK),
                (True, self.timed("00:08", markers=2), COLLAPSE, BACK),
                (True, fight(markers=2), AUTO, SWITCH + "Off")]:
            bot = b.BattleController(reserve_for_shield=reserve)
            bot.casts = 1
            if reserve:
                hold = fight(markers=3, mana=5, cost=3)
                dev = BattleDevice(hold)
                bot.step(dev, hold, COLLAPSE, 0, lambda *_: None)
                self.assertFalse(dev.clicks)
            dev = BattleDevice(active)
            bot.step(dev, active, strategy, 1, lambda *_: None)
            self.assertEqual(dev.clicks, [path])

    def test_shield_policy_only_for_refresh_boss(self):
        for mode in AbyssMode:
            for kind in ("boss", "elite", "battle"):
                led = mode.planner.AbyssLedger(19, 0, 0, 0)
                with patch.object(a, "resolve_battle") as run:
                    a.resolve_room(None, a.Candidate(kind, 0, 0, 20), led, None, battle_strategy=COLLAPSE)
                    self.assertEqual(run.call_args.kwargs["reserve_for_shield"],
                                     kind == "boss" and mode is AbyssMode.REFRESH)
                    self.assertEqual(run.call_args.kwargs["allow_revive"],
                                     kind == "battle" and mode is AbyssMode.REFRESH)

    @staticmethod
    def pair_frame(**kw):
        return fight(("On", "Effect+On", "Off", "Off"), mana=10, **kw)

    def test_pair_only_after_two_continuous_seconds_at_max(self):
        pair = self.pair_frame(markers=2)
        bot = b.BattleController(reserve_for_shield=True)
        logs = []
        for now, t, expected in [
                (0, pair, []), (1.99, pair, []), (2, pair, [BACK]),
                (2.2, fight(preview="崩坏", mana=10, portraits=2), [CENTER]),
                (2.3, fight(preview="崩坏", mana=10, portraits=2), []),
                (2.5, pair, []), (4.4, pair, []),
                (4.5, fight(markers=2, mana=10), [BACK])]:
            dev = BattleDevice(t)
            bot.step(dev, t, COLLAPSE, now, logs.append)
            self.assertEqual(dev.clicks, expected, now)
        self.assertEqual(bot.casts, 1)
        self.assertFalse(bot.pair_preview)
        self.assertIn("满能量双人保底", logs[0])

    def test_pair_wait_resets_and_three_can_cast_immediately(self):
        for interruption, mode in [
                (fight(("On", "On"), mana=9), COLLAPSE),
                (fight(("On",), mana=10), COLLAPSE),
                (self.pair_frame(enabled=False), COLLAPSE),
                (self.pair_frame(paused=True), COLLAPSE),
                (self.pair_frame(auto=True), AUTO),
                (fight(preview="崩坏", mana=10, portraits=2), COLLAPSE)]:
            bot = b.BattleController()
            for now, t, strategy in [(0, self.pair_frame(), COLLAPSE), (1.5, interruption, mode),
                                     (2.1, self.pair_frame(), COLLAPSE), (3.5, self.pair_frame(), COLLAPSE)]:
                dev = BattleDevice(t)
                bot.step(dev, t, strategy, now, lambda *_: None)
                self.assertFalse(dev.clicks)
            t = fight(mana=10)
            dev = BattleDevice(t)
            bot.step(dev, t, COLLAPSE, 3.6, lambda *_: None)
            self.assertEqual(dev.clicks, [BACK])
            self.assertFalse(bot.pair_preview)

    def test_pair_rechecks_preview_and_never_downgrades_normal_cast(self):
        for start, preview, portraits, mana, mode, wanted in [
                (self.pair_frame(), "崩坏", 1, 10, COLLAPSE, CANCEL),
                (self.pair_frame(), "崩坏", 2, 9, COLLAPSE, CANCEL),
                (self.pair_frame(), "其他水晶", 2, 10, COLLAPSE, CANCEL),
                (self.pair_frame(), "崩坏", 2, 10, AUTO, CANCEL),
                (self.pair_frame(), "崩壊", 3, 10, COLLAPSE, CENTER),
                (fight(mana=10), "崩坏", 2, 10, COLLAPSE, CANCEL)]:
            bot = b.BattleController()
            if b.read_battle(start).members == 2:
                bot.step(BattleDevice(start), start, COLLAPSE, 0, lambda *_: None)
            dev = BattleDevice(start)
            bot.step(dev, start, COLLAPSE, 2, lambda *_: None)
            self.assertEqual(dev.clicks, [BACK])
            t = fight(preview=preview, portraits=portraits, mana=mana)
            dev = BattleDevice(t)
            bot.step(dev, t, mode, 3, lambda *_: None)
            self.assertEqual(dev.clicks, [wanted])
            self.assertFalse(bot.pair_preview)

    def test_revive_observed_fallen_then_resume_back(self):
        bot = b.BattleController(allow_revive=True)
        logs = []
        for second, (t, expected) in enumerate([
                (fight(fallen=[7], mana=4, assist_enabled=False), []),
                (fight(fallen=[7], mana=6), [ASSIST]),
                (fight(fallen=[7], mana=6, preview="热情能量水晶【复活】", portraits=1), [CENTER]),
                (fight(fallen=[7], mana=6, enabled=False), []),
                (fight(fallen=[], mana=4), [BACK]),
                (fight(fallen=[], preview="崩坏"), [CENTER])]):
            dev = BattleDevice(t)
            bot.step(dev, t, COLLAPSE, second, logs.append)
            self.assertEqual(dev.clicks, expected)
        self.assertEqual(bot.casts, 1)
        self.assertEqual(bot.fallen, ())
        self.assertEqual(sum("已确认起身" in line for line in logs), 1)

    def test_revive_each_ally_only_after_confirmed_recovery(self):
        bot = b.BattleController(allow_revive=True)
        logs = []
        for now, dead, preview, expected in [
                (0, [3, 7], None, [ASSIST]),
                (0.3, [3, 7], "复活", [CENTER]),
                (2, [3, 7], None, []),
                (4, [3], None, [ASSIST]),
                (4.3, [3], "復活", [CENTER]),
                (8, [], None, [BACK])]:
            t = fight(mana=6, fallen=dead, preview=preview, enabled=now != 2)
            dev = BattleDevice(t)
            bot.step(dev, t, COLLAPSE, now, logs.append)
            self.assertEqual(dev.clicks, expected)
        self.assertEqual(sum("已确认起身" in line for line in logs), 2)
        self.assertEqual(bot.revive_pending, ())

    def test_new_losses_restart_the_quiet_period(self):
        bot = b.BattleController(allow_revive=True)
        for now, dead, mana, expected in [
                (0, [], 2, []), (1, [1], 2, []), (4, [1, 2], 3, []),
                (5.1, [1, 2], 6, []), (8.1, [1, 2], 6, [ASSIST])]:
            t = fight(mana=mana, fallen=dead, enabled=False)
            dev = BattleDevice(t)
            bot.step(dev, t, COLLAPSE, now, lambda *_: None)
            self.assertEqual(dev.clicks, expected)

    def test_revive_rechecks_name_and_auto_then_keeps_back_available(self):
        for name, mode, dead in [("热情能量水晶【治疗】", COLLAPSE, [4]), ("復活", AUTO, [4]),
                                 ("复活", COLLAPSE, [])]:
            bot = b.BattleController(allow_revive=True)
            logs = []
            for i, (t, strategy, expected) in enumerate([
                    (fight(fallen=[4], mana=7), COLLAPSE, ASSIST),
                    (fight(fallen=dead, mana=7, preview=name), mode, CANCEL),
                    (fight(fallen=dead, mana=7), mode, SWITCH + "Off" if mode is AUTO else BACK)]):
                dev = BattleDevice(t)
                bot.step(dev, t, strategy, i, logs.append)
                self.assertEqual(dev.clicks, [expected])
            self.assertEqual(bot.casts, 0)

    def test_revive_only_in_quiet_regular_fight(self):
        for t in (fight(mana=8), fight(mana=8, fallen=[]), fight(mana=8, fallen=[1], assist_cost=5),
                  fight(mana=8, fallen=[3], assist_enabled=False), fight(markers=3, mana=8, fallen=[7]),
                  self.timed("00:08", fallen=[3], mana=8)):
            dev = BattleDevice(t)
            b.BattleController(allow_revive=True).step(dev, t, COLLAPSE, 1)
            self.assertEqual(dev.clicks, [BACK])
        bot = b.BattleController(allow_revive=True)
        for i, t, expected in [(0, fight(mana=2, fallen=[]), []),
                               (1, fight(mana=3, fallen=[1]), []),
                               (4, fight(mana=4, fallen=[1]), [BACK]),
                               (5, fight(preview="崩坏", fallen=[1]), [CENTER]),
                               (6, fight(mana=6, fallen=[1]), [ASSIST])]:
            dev = BattleDevice(t)
            bot.step(dev, t, COLLAPSE, i, lambda *_: None)
            self.assertEqual(dev.clicks, expected)

    def test_fallen_carries_across_rooms_and_refresh_only(self):
        for mode in AbyssMode:
            led = mode.planner.AbyssLedger(8, 0, 0, 200)
            dev = BattleDevice(fight(mana=6, fallen=[7]), fight(fallen=[7], preview="崩坏"),
                               frame(button("/Button_Next"), scene="ExplorarionNetherResult"), map_frame(9))
            with patch.object(a, "time") as clock, patch.object(b, "time") as ticks:
                clock.monotonic.side_effect = itertools.count(0, .1)
                ticks.monotonic.side_effect = itertools.count(0, .1)
                a.resolve_room(dev, a.Candidate("elite", 0, 0, 9), led, None,
                               battle_strategy=COLLAPSE, log=lambda *_: None)
            self.assertEqual(dev.clicks, [BACK, CENTER, "/Button_Next"])
            if mode is AbyssMode.REFRESH:
                self.assertEqual(led.fallen, 1)
                self.assertEqual(mode.planner.pick_heal(led), "rest")
            else:
                self.assertFalse(hasattr(led, "fallen"))

    def test_back_only_count_once_per_slot(self):
        for parts, expected in [
            (["Off", "Off", "None", "None"], 0),
            (["Effect+On", "On", "Off", "None"], 2),
            (["On", "Effect+On", "On", "None"], 3),
            (["On", "On", "Effect+On", "Effect+On"], 4),
        ]:
            hud = b.read_battle(fight(parts))
            self.assertEqual(hud.members, expected)
            self.assertEqual(hud.ready, expected > 2)
            self.assertEqual(hud.crystal.path, BACK)

    def test_mana_button_and_animation(self):
        for mana in (0, 3, 4, 9, 10):
            hud = b.read_battle(fight(mana=mana))
            self.assertEqual(hud.mana, mana)
            self.assertEqual(hud.ready, mana >= 4)
        for kw in (dict(enabled=False), dict(cost=5), dict(cost=""), dict(mana="?"), dict(auto=True)):
            self.assertFalse(b.read_battle(fight(**kw)).ready)
        for t in (fight(paused=True), fight(busy=True), fight(loading=True), map_frame(),
                  frame(scene="ExplorarionNetherResult")):
            self.assertIsNone(b.read_battle(t))

    def test_cancel_unsafe_preview_or_switch(self):
        for title, count, strategy in [("热情能量水晶【崩坏】", 2, COLLAPSE),
                                       ("其他水晶", 4, COLLAPSE), ("", 4, COLLAPSE),
                                       ("热情能量水晶【崩坏】", 4, AUTO)]:
            dev = BattleDevice(fight(), fight(preview=title, portraits=count), fight())
            bot = b.BattleController()
            bot.step(dev, dev.ui_tree(), COLLAPSE, 0, lambda *_: None)
            bot.step(dev, dev.ui_tree(), strategy, 1, lambda *_: None)
            self.assertEqual(dev.clicks, [BACK, CANCEL])
            self.assertEqual(bot.casts, 0)
            if title == "其他水晶":
                bot.step(dev, dev.ui_tree(), COLLAPSE, 3, lambda *_: None)
                self.assertEqual(dev.clicks, [BACK, CANCEL])

    def test_unowned_preview_never_clicked(self):
        for strategy in (AUTO, COLLAPSE):
            dev = BattleDevice(fight(preview="热情能量水晶【崩坏】"))
            b.BattleController().step(dev, dev.ui_tree(), strategy, 0)
            self.assertFalse(dev.clicks)

    def test_no_double_tap_on_frozen_frames(self):
        ready = fight()
        live = fight(preview="熱情のマナクリスタル【崩壊】")
        dev = BattleDevice(ready, live, live)
        bot = b.BattleController()
        for i, t in enumerate((ready, ready, fight(preview="", portraits=1), live, live)):
            bot.step(dev, t, COLLAPSE, i * .1, lambda *_: None)
        self.assertEqual(dev.clicks, [BACK, CENTER])
        self.assertEqual(bot.casts, 1)
        with self.assertRaises(b.BattleError):
            bot.step(dev, live, COLLAPSE, 5)
        self.assertEqual(dev.clicks, [BACK, CENTER])

    def test_toggle_and_two_casts_before_result(self):
        finish = frame(scene="ExplorarionNetherResult")
        preview = fight(preview="热情能量水晶【崩坏】", portraits=4)
        dev = BattleDevice(fight(auto=True), fight(), preview, fight(mana=10), preview, finish)
        with patch.object(b, "time") as clock:
            clock.monotonic.side_effect = itertools.count(0, .25)
            self.assertEqual(b.play_battle(dev, COLLAPSE, log=lambda *_: None), 2)
        self.assertEqual(dev.clicks, [SWITCH + "On", BACK, CENTER, BACK, CENTER])
        self.assertIs(dev.ui_tree(), finish)

        dev = BattleDevice(fight(), finish)
        with patch.object(b, "time") as clock:
            clock.monotonic.side_effect = itertools.count(0, .1)
            self.assertEqual(b.play_battle(dev, AUTO, log=lambda *_: None), 0)
        self.assertEqual(dev.clicks, [SWITCH + "Off"])

    def test_intercept_uses_disaster_hud_and_stops_at_its_own_result(self):
        def disaster(**kw):
            return dict(fight(**kw), scene="DisasterBattle")

        done = frame(scene="DisasterResult")
        for strategy, frames, expected in (
            (COLLAPSE, [disaster(auto=True), disaster(), disaster(preview="崩坏")],
             [SWITCH + "On", BACK, CENTER]),
            (AUTO, [disaster()], [SWITCH + "Off"]),
        ):
            dev = BattleDevice(*frames, done)
            with patch.object(b, "time") as clock:
                clock.monotonic.side_effect = itertools.count(0, .25)
                casts = b.play_battle(dev, strategy, result_scene="DisasterResult", log=lambda *_: None)
            self.assertEqual(casts, int(strategy is COLLAPSE))
            self.assertEqual(dev.clicks, expected)
            self.assertIs(dev.ui_tree(), done)

    def test_abyss_and_intercept_never_control_each_others_battle(self):
        for scene, result in (("ExplorationBattle", "DisasterResult"),
                              ("DisasterBattle", "ExplorarionNetherResult")):
            dev = BattleDevice(dict(fight(auto=True), scene=scene))
            with patch.object(b, "time") as clock, self.assertRaises(b.BattleError):
                clock.monotonic.side_effect = itertools.count(0, .25)
                b.play_battle(dev, COLLAPSE, result_scene=result, timeout=1)
            self.assertEqual(dev.clicks, [])

    def test_no_blind_toggle_or_empty_release(self):
        dev = BattleDevice(fight(), fight())
        bot = b.BattleController()
        for i in range(4):
            bot.step(dev, dev.ui_tree(), AUTO, i * .2, lambda *_: None)
        self.assertEqual(dev.clicks, [SWITCH + "Off"])
        for t in (fight(auto=True), fight(mana=3), fight(["On", "On", "Off", "None"]),
                  fight(enabled=False)):
            bot.step(dev, t, AUTO if b.read_battle(t).auto else COLLAPSE, 3)
        self.assertEqual(dev.clicks, [SWITCH + "Off"])

    def test_bad_hit_never_triggers_a_second_click(self):
        dev = BattleDevice(fight())
        with patch.object(dev, "click_ui", return_value="/SomethingElse/Target") as click:
            with self.assertRaises(b.BattleError):
                b.BattleController().step(dev, dev.ui_tree(), COLLAPSE, 0)
            click.assert_called_once_with(*POS[BACK])

    def test_both_modes_regular_and_event_battle(self):
        for mode in AbyssMode:
            for kind in ("battle", "elite", "boss", "event"):
                led = mode.planner.AbyssLedger(8, 10, 0, 50)
                dev = BattleDevice(fight(), fight(preview="热情能量水晶【崩坏】"),
                                   frame(button("/Button_Next"), scene="ExplorarionNetherResult"),
                                   map_frame(9))
                options = dict(log=lambda *_: None, battle_strategy=lambda: COLLAPSE)
                with patch.object(a, "time") as clock, patch.object(b, "time") as ticks:
                    clock.monotonic.side_effect = itertools.count(0, .1)
                    ticks.monotonic.side_effect = itertools.count(0, .1)
                    if kind == "event":
                        a._event_result(dev, frame(), led, None, **options)
                    else:
                        a.resolve_room(dev, a.Candidate(kind, 0, 0, 9), led, None, **options)
                self.assertEqual(dev.clicks, [BACK, CENTER, "/Button_Next"])

    @staticmethod
    def timed(value, *, finished=False, **kw):
        t = fight(**kw)
        t["canvases"][-1]["children"] += [
            node("UIExplore_TopRight_ver2", node("TimeBase", node("Text Count", text=value))),
            node("UIQuest_CutIn", node("Result_DisasterFinish(Clone)", active=finished))]
        return t

    def test_zero_clock_and_finish_effect_block_taps(self):
        for t in [self.timed("00:00"), self.timed("0:00"), self.timed("02:21", finished=True)]:
            self.assertIsNone(b.read_battle(t))
        self.assertTrue(b.read_battle(self.timed("05:28")).ready)

    def test_finish_owned_preview_across_zero_clock(self):
        preview = self.timed("00:00", preview="热情能量水晶【崩坏】")
        self.assertIsNone(b.read_battle(self.timed("00:00", preview="崩坏", finished=True)))
        for strategy, action in ((COLLAPSE, CENTER), (AUTO, CANCEL)):
            dev = BattleDevice(self.timed("00:01"), preview, preview)
            bot = b.BattleController()
            bot.step(dev, dev.ui_tree(), COLLAPSE, 0)
            bot.step(dev, dev.ui_tree(), strategy, 0.3)
            bot.step(dev, dev.ui_tree(), strategy, 0.5)
            self.assertEqual(dev.clicks, [BACK, action])
            self.assertEqual(bot.casts, int(action == CENTER))

    def test_finish_while_clicking(self):
        class Finished(BattleDevice):
            def ui_tree(self, **kwargs):
                return self.steps.pop(0)

            def click_ui(self, x, y):
                self.clicks.append((x, y))
                raise RuntimeError("无 UI 命中")

        dev = Finished(fight(), self.timed("00:00", finished=True), frame(scene="ExploreResult"))
        with patch.object(b, "time") as clock:
            clock.monotonic.side_effect = itertools.count(0, .1)
            self.assertEqual(b.play_battle(dev, COLLAPSE, result_scene="ExploreResult"), 0)
        self.assertEqual(dev.clicks, [POS[BACK]])

        preview = self.timed("00:00", preview="崩坏")
        dev = Finished(fight(), preview, preview, preview, frame(scene="ExploreResult"))
        with patch.object(dev, "click_ui", side_effect=[BACK + "/Target", RuntimeError("无 UI 命中")]) as tap, \
                patch.object(b, "time") as clock:
            clock.monotonic.side_effect = itertools.count(0, .1)
            self.assertEqual(b.play_battle(dev, COLLAPSE, result_scene="ExploreResult"), 0)
            self.assertEqual(tap.call_count, 2)

    def test_delayed_clear_after_third_cast_continues_abyss_once(self):
        # 17F 最后一击时水晶先失去射线，倒计时还没归零，也还没有 Result_ 特效。
        with patch.dict(POS, {BACK: (1078, 567)}):
            ready = self.timed("05:30", mana=6)
        preview = self.timed("05:30", mana=6, preview="崩坏")
        frames = iter([ready, preview] * 3 + [
            ready, ready, self.timed("05:30", enabled=False), frame(scene="ExplorationBattle"),
            self.timed("05:30", finished=True), frame(scene="", busy=True)])
        result = frame(button("/Button_Next"), scene="ExplorarionNetherResult")
        dev = BattleDevice(result, map_frame(17))
        led = AbyssMode.REFRESH.planner.AbyssLedger(16, 110, 0, 377)
        messages = []
        hits = [BACK, CENTER] * 3 + [BridgeError("(1078,567) 无 UI 命中")]
        with patch.object(dev, "ui_tree", side_effect=lambda **kw: next(frames, dev.steps[0])), \
                patch.object(dev, "click_ui", side_effect=hits) as tap, \
                patch.object(a, "time") as clock, patch.object(b, "time") as ticks:
            clock.monotonic.side_effect = itertools.count(0, .1)
            ticks.monotonic.side_effect = itertools.count(0, .1)
            a.resolve_room(dev, a.Candidate("battle", 645, 494, 17), led, None,
                           log=messages.append, battle_strategy=COLLAPSE)
        self.assertEqual(tap.call_count, 7)
        tap.assert_called_with(1078, 567)
        self.assertTrue(any("确认连锁 3 次" in msg for msg in messages))
        self.assertEqual((dev.clicks, led.floor), (["/Button_Next"], 17))

    def test_missed_toggle_can_reach_own_result_without_a_finish_effect(self):
        for battle, result, error in (
            ("ExplorationBattle", "ExploreResult", "命中 RaycastMask，但无 PointerClick 处理器"),
            ("DisasterBattle", "DisasterResult", "无 UI 命中"),
        ):
            ready = dict(fight(), scene=battle)
            frames = [ready, ready, frame(scene=battle, busy=True)]
            frames += [frame(scene="", loading=True)] * 40 + [frame(scene=result)]
            dev = BattleDevice()
            with patch.object(dev, "ui_tree", side_effect=frames), patch.object(b, "time") as clock, \
                    patch.object(dev, "click_ui", side_effect=BridgeError(error)) as tap:
                clock.monotonic.side_effect = itertools.count(0, .5)
                self.assertEqual(b.play_battle(dev, AUTO, result_scene=result, log=lambda *_: None), 0)
                tap.assert_called_once_with(*POS[SWITCH + "Off"])

    def test_frozen_preview_at_clear_waits_without_a_second_confirmation(self):
        preview = self.timed("00:01", preview="崩坏")
        frames = [fight(), preview, preview, self.timed("00:01", finished=True),
                  frame(scene="ExplorarionNetherResult")]
        dev = BattleDevice()
        with patch.object(dev, "ui_tree", side_effect=frames), patch.object(b, "time") as clock, \
                patch.object(dev, "click_ui", side_effect=[BACK, CENTER]) as tap:
            clock.monotonic.side_effect = itertools.count(0, 2)
            self.assertEqual(b.play_battle(dev, COLLAPSE, log=lambda *_: None), 1)
            self.assertEqual(tap.call_count, 2)

    def test_miss_wait_is_bounded_and_never_accepts_an_unrelated_result(self):
        for last, timeout, limit in (
            (fight(), 300, b.RESULT_GRACE),
            (frame(scene="ExploreResult"), 300, b.RESULT_GRACE),
            (frame(scene="", loading=True), 300, b.RESULT_LOAD_TIMEOUT),
            (self.timed("00:00"), 4, 4),
        ):
            frames = itertools.chain([fight()], itertools.repeat(last))
            dev = BattleDevice()
            with patch.object(dev, "ui_tree", side_effect=frames), patch.object(b, "time") as clock, \
                    patch.object(dev, "click_ui", side_effect=BridgeError("无 UI 命中")) as tap:
                clock.monotonic.side_effect = itertools.count(0, .25)
                with self.assertRaisesRegex(b.BattleError, "无 UI 命中.*未等到结算"):
                    b.play_battle(dev, COLLAPSE, timeout=timeout, log=lambda *_: None)
                self.assertLessEqual(clock.monotonic(), limit + 2)
                tap.assert_called_once_with(*POS[BACK])

    def test_miss_wait_observes_stop_even_after_finish_effect(self):
        dev = BattleDevice()

        def strategy():
            if read.call_count == 2:
                raise InterruptedError("停止")
            return COLLAPSE

        with patch.object(dev, "ui_tree", side_effect=[fight(), self.timed("00:00")]) as read, \
                patch.object(b, "time") as clock, \
                patch.object(dev, "click_ui", side_effect=BridgeError("无 UI 命中")) as tap:
            clock.monotonic.side_effect = itertools.count(0, .1)
            with self.assertRaises(InterruptedError):
                b.play_battle(dev, strategy, log=lambda *_: None)
            tap.assert_called_once_with(*POS[BACK])

    def test_wrong_hit_and_unknown_dispatch_still_stop_immediately(self):
        for hit, reason in (("/Other/Button", "命中异常"), (BridgeError("桥连接失败"), "桥连接失败")):
            dev = BattleDevice()
            with patch.object(dev, "click_ui", side_effect=[hit]) as tap, \
                    patch.object(dev, "ui_tree", side_effect=[fight(), frame(scene="ExplorarionNetherResult")]) as read:
                with self.assertRaisesRegex(b.BattleError, reason):
                    b.play_battle(dev, COLLAPSE)
                tap.assert_called_once_with(*POS[BACK])
                self.assertEqual(read.call_count, 1)

    def test_watchdog_requires_real_countdown_progress(self):
        # 以短超时模拟持续推进的长战斗。倒计时卡住则即使 UI 还在变化也要停。
        class Timed(BattleDevice):
            def ui_tree(self, **kwargs):
                return self.steps.pop(0) if len(self.steps) > 1 else self.steps[0]

        frames = [self.timed("01:54", loading=True)]
        frames.extend(self.timed(f"05:{i:02d}", mana=2) for i in range(28, 10, -1))
        for reaching_result in (True, False):
            dev = Timed(*frames)
            if reaching_result:
                dev.steps.append(frame(scene="ExplorarionNetherResult"))
            with patch.object(b, "time") as clock:
                clock.monotonic.side_effect = itertools.count(0, .1)
                if reaching_result:
                    self.assertEqual(b.play_battle(dev, COLLAPSE, timeout=1), 0)
                else:
                    with self.assertRaisesRegex(b.BattleError, "无进展"):
                        b.play_battle(dev, COLLAPSE, timeout=1)
            self.assertFalse(dev.clicks)

    def test_cli(self):
        self.assertEqual(parse_args([]).battle_strategy, "auto")
        for mode in AbyssMode:
            args = parse_args(["--mode", mode.value, "--battle-strategy", "collapse"])
            self.assertEqual(args.battle_strategy, "collapse")


if __name__ == "__main__":
    unittest.main()

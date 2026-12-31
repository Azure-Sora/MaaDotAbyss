"""双入口的离线界面回放与策略隔离。python tests/abyss_modes_test.py"""
import contextlib
import io
import itertools
import unittest
from unittest.mock import patch

from abyss_refresh_test import Replay, a, button, frame, map_frame, node
from poc.abyss_run import parse_args
from dotabyss_agent.abyss_modes import AbyssMode

CLASSIC, REFRESH = AbyssMode.CLASSIC, AbyssMode.REFRESH
CHECKPOINT = "/PartyNether/Box/Layout_Checkpoint/"


def home(mode, switch=True):
    paths = [button("/" + mode.top + a._START_SUFFIX)]
    if switch:
        paths.append(button("/" + mode.top + a._OTHER_SUFFIX))
    other = CLASSIC if mode is REFRESH else REFRESH
    paths.append(node("Hidden", button("/" + other.top + a._START_SUFFIX), active=False))
    return frame(*paths, scene="NetherTop")


def checkpoint(selected=None, caption=10):
    def card(kind, *children):
        return node(kind, button(CHECKPOINT + kind + "/Button",
                    node("RootUI", node("Selected", active=selected == kind), *children)))

    return frame(node("Layout_Checkpoint", card("Start"),
                      card("CheckPoint", node("Text", text=f"{caption}Fからゲームを<br>開始する"),
                           node("ScrollerV", screen=[733, 223, 953, 438]))),
                 button(a._DIFFICULTY, enabled=selected is not None), scene="PartyNether")


def classic_map(floor, unlocked=True):
    t = map_frame(floor, unlocked=unlocked)
    for n, on in a._walk_active_tree(t):
        if n["name"] == "TextTitle":
            n["text"] = "深渊"
    return t


def gate(floor):
    t = classic_map(floor, unlocked=False)
    t["canvases"][1]["children"].append(node("Popup_Comfirm_ExploreContinue(Clone)",
        button("/PopupService/Popup_Comfirm_ExploreContinue(Clone)/Button"),
        node("Text", text=f"次のフロア {floor + 1}"),
        node("Text", text="続行する", screen=[750, 542, 930, 600]),
        node("Text", text="帰還する", screen=[540, 542, 740, 600])))
    return t


class Device(Replay):
    def click_ui(self, x, y):
        self.click_by_path((x, y))
        return "/Front/MapFloor_Single_Battle(Clone)/Button"


class DualTests(unittest.TestCase):
    def setUp(self):
        timer = patch.object(a, "time")
        clock = timer.start()
        self.addCleanup(timer.stop)
        clock.monotonic.side_effect = itertools.count(0, 0.1)
        clock.time.side_effect = itertools.count(0, 0.1)
        self.log = lambda *args: None

    def test_switch_once_and_wait_for_correct_home(self):
        for source, target in [(CLASSIC, REFRESH), (REFRESH, CLASSIC)]:
            dev = Device(home(source), home(target))
            for _ in range(2):
                self.assertIs(a._entry_mode(a.select_entry(dev, target, self.log)), target)
            self.assertEqual(dev.clicks, ["/" + source.top + a._OTHER_SUFFIX])
            dev = Device(home(source), home(source))
            with self.assertRaises(a.AbyssStop):
                a.enter_run(dev, log=self.log, mode=target)
            self.assertEqual(dev.clicks, ["/" + source.top + a._OTHER_SUFFIX])
            dev = Device(home(source, switch=False))
            with self.assertRaises(a.AbyssStop):
                a.enter_run(dev, log=self.log, mode=target)
            self.assertFalse(dev.clicks)

    def test_unselected_default_checkpoint_is_not_a_confirmation(self):
        self.assertFalse(a._checkpoint_picked(checkpoint(), 10))
        self.assertFalse(a._checkpoint_picked(checkpoint("CheckPoint", 110), 10))
        self.assertFalse(a._checkpoint_picked(checkpoint("Start"), 10))
        for floor, kind in [(1, "Start"), (10, "CheckPoint")]:
            dev = Device(home(REFRESH), home(CLASSIC), checkpoint(), checkpoint(kind),
                         frame(button(a._DEPLOY)), frame(button(a._SKIP)),
                         frame(button(a._USE), node("Text", text="1倍")),
                         frame(button(a._PARTY), node("Text", text="1倍")), classic_map(floor))
            led = a.prepare_run(dev, CLASSIC, floor, 150, {"rush": 23}, 47, self.log)
            self.assertEqual(dev.clicks, ["/" + REFRESH.top + a._OTHER_SUFFIX,
                "/" + CLASSIC.top + a._START_SUFFIX, CHECKPOINT + kind + "/Button",
                a._DIFFICULTY, a._DEPLOY, a._SKIP, a._USE, a._PARTY])
            self.assertEqual((led.floor, led.target_floor, led.carry_cap), (floor, 150, 47))
            self.assertIs(AbyssMode.for_ledger(led), CLASSIC)

    def test_active_map_cannot_change_modes(self):
        for t, mode in [(map_frame(10), REFRESH), (classic_map(10), CLASSIC),
                        (classic_map(150), CLASSIC), (gate(30), CLASSIC)]:
            dev = Device(t)
            self.assertIs(a.enter_run(dev, mode=mode, log=self.log), t)
            other = REFRESH if mode is CLASSIC else CLASSIC
            with self.assertRaisesRegex(a.AbyssStop, "当前进度"):
                a.enter_run(dev, mode=other, log=self.log)
            self.assertFalse(dev.clicks)

    def test_reject_invalid_origin_or_target_before_click(self):
        for mode, start, target in [(CLASSIC, 15, 100), (CLASSIC, 90, 20), (REFRESH, 1, 150)]:
            dev = Device(home(mode))
            with self.assertRaises(a.AbyssStop):
                a.prepare_run(dev, mode, start, target, {}, log=self.log)
            self.assertFalse(dev.clicks)

    def test_classic_stops_at_first_gate_past_target(self):
        led = CLASSIC.planner.AbyssLedger(25, 0, 0, 0, target_floor=25)
        self.assertEqual(CLASSIC.return_floor(25), 30)
        self.assertEqual(CLASSIC.return_floor(150), 150)
        for floor in (30, 31):
            dev = Device(classic_map(floor))
            result = a.run_to_floor(dev, led, log=self.log)
            self.assertEqual((result["status"], result["rooms"]), ("target_reached", 0))
            self.assertFalse(dev.clicks)
        dev = Device(home(CLASSIC))
        with self.assertRaises(a.AbyssStop):
            a.prepare_run(dev, CLASSIC, 20, 20, {}, log=self.log)
        self.assertFalse(dev.clicks)

    def test_strategy_isolation(self):
        old = CLASSIC.planner.AbyssLedger(10, 75, 0, 300, quota={"safe": 6})
        new = REFRESH.planner.AbyssLedger(10, 75, 0, 300, quota={"safe": 6})
        rooms = [a.Candidate(kind, 500, 490, 11) for kind in ("elite", "shop", "battle")]
        events = [{"hp_cost": 20, "code_gain": True}, {"erosion_cost": 30, "code_gain": True}]
        for led, room, event in [(old, "elite", 0), (new, "shop", 1)]:
            planner = AbyssMode.for_ledger(led).planner
            self.assertEqual(planner.pick_room(rooms, led).type, room)
            self.assertEqual(planner.event_order(events, led)[0], event)
            for _ in range(4):
                led.grant("同一代码", "safe")
        self.assertEqual((old.total_codes(), old.buffs["safe"]), (4, 4))
        self.assertEqual((new.total_codes(), new.combo("safe")), (1, 3))

    def test_classic_purchases_without_gold_bag_reserve(self):
        code = dict(name="代码", code=True, price=50, color="rush", gold_bag=False)
        confirm = frame(node("Popup_Confirm_NetherShop(Clone)", node("AbyssCode"),
            node("Text", text=code["name"]), node("ValueBefore", text="130"),
            node("ValueAfter", text="80")))
        for mode in CLASSIC, REFRESH:
            led = mode.planner.AbyssLedger(10, 0, 0, 130, quota={"rush": 3})
            self.assertEqual(a._verify_purchase(confirm, code, led.coins, mode), mode is CLASSIC)
            self.assertEqual(mode.planner.pick_shop_code([code], led) == code, mode is CLASSIC)

    def test_classic_30_is_not_final_and_150_can_settle(self):
        led = CLASSIC.planner.AbyssLedger(30, 0, 0, 0, target_floor=150)
        dev = Device(gate(30), frame(button(a._USE), node("Text", text="1倍")), classic_map(30))
        a.boss_floor_continue(dev, led, settle=False, log=self.log)
        self.assertEqual(dev.clicks, [(840, 571), a._USE])
        dev = Device(gate(150))
        result = a.run_to_floor(dev, led, settle_mode="takeover", log=self.log)
        self.assertEqual(result, dict(status="takeover", floor=150, rooms=0))
        self.assertFalse(dev.clicks)
        result_page = node("Scene_NetherResult", node("ScoreList", node("FloorScore",
            node("Base", node("Value", text="150")))),
            node("RushCode", node("H5", node("Value", text="12"))))
        dev = Device(gate(150), frame(result_page, scene="NetherTop"))
        result = a.run_to_floor(dev, led, log=self.log)
        self.assertEqual(result, dict(status="settled", floor=150, rooms=0))
        self.assertEqual(dev.clicks, [(640, 571)])
        self.assertEqual(a.read_code_counts(dev.ui_tree()), {"rush": 12})
        self.assertEqual(led.total_codes(), 0)

    def test_result_animation_and_reward_bonuses_do_not_change_held_codes(self):
        led = CLASSIC.planner.AbyssLedger(20, 20, 0, 255, buffs={"rush": 4, "safe": 5}, carry_cap=47)

        def result(*counts):
            return frame(node("Scene_NetherResult", *[
                node(name, node("H5", node("Value", text=str(count))))
                for name, count in zip(("ImpactCode", "RushCode", "ReduceCode", "IncreaseCode"), counts)
            ]), scene="NetherTop")

        first = result(0, 0, 0, 0)
        first["canvases"][1]["children"].append(button("/Scene_NetherResult/ButtonGroup/Skip/Button_Skip"))
        self.assertFalse(a.read_code_counts(first))
        a._reconcile_classic_counts(result(0, 6, 7, 0), led, self.log)
        self.assertEqual((led.total_codes(), led.buffs), (9, {"rush": 4, "safe": 5}))
        led.buffs, led.held_extra = {"safe": 5}, 4
        a._reconcile_classic_counts(result(0, 4, 5, 0), led, self.log)
        self.assertEqual((led.total_codes(), led.buffs["rush"], led.held_extra), (9, 4, 0))

    def test_locked_classic_treasure_only(self):
        path = "/Stage/Back/MapFloor_Single_Treasure(Clone)/Anim/Button"
        for t, expected in [(classic_map(27, False), path), (classic_map(27), None),
                            (map_frame(27, unlocked=False), None)]:
            t["canvases"][-1]["children"].append(button(path))
            self.assertEqual(a._locked_treasure(t), expected)
            t["canvases"][-1]["children"].append(button("/Stage/Back/MapFloor_Single_Battle(Clone)/Button"))
            self.assertIsNone(a._locked_treasure(t))

    def test_cli(self):
        args = parse_args([])
        self.assertEqual(args.difficulty, 1)
        self.assertEqual(parse_args(["--difficulty", "2"]).difficulty, 2)
        self.assertEqual(parse_args(["--route", "精英优先"]).route, "精英优先")
        self.assertEqual((args.mode, args.start_floor, args.target), (REFRESH, 1, 20))
        args = parse_args("--mode classic --target 150 --start-floor 90 --max-rooms 99".split())
        self.assertEqual((args.mode, args.start_floor, args.target, args.max_rooms), (CLASSIC, 90, 150, 99))
        args = parse_args(["continue", "--mode", "classic", "--title", "事件选项"], event_probe=True)
        self.assertEqual((args.action, args.mode, args.max_rooms), ("continue", CLASSIC, 12))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            parse_args(["continue"], event_probe=True)
        for cmd in ["--difficulty 3", "--mode classic --difficulty 2", "--mode classic --route elite",
                    "--target 150", "--mode refresh --start-floor 10",
                    "--mode classic --target 40 --start-floor 90", "--mode classic --start-floor 15"]:
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                parse_args(cmd.split())


if __name__ == "__main__":
    unittest.main()

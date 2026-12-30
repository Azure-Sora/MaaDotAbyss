"""信息面板使用的桥读数、路线、奖励与战斗回放。不连接真实游戏。"""
import itertools
import json
import sys
import unittest
from contextlib import ExitStack
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from abyss_battle_test import BACK, CENTER, COLLAPSE, FRONT, BattleDevice, fight
from abyss_refresh_test import AbyssLedger, Replay, frame, map_frame, node
from abyss_send_test import BoxDevice, box
from dotabyss_agent import abyss, abyss_battle, abyss_ui, desktop, device_bridge, telemetry


class OverviewTests(unittest.TestCase):
    def test_translated_floor(self):
        with patch.object(device_bridge, "bridge_post") as request:
            info = dict(port=8888, plugin="0.4.0")
            for label in ("20フロア目", "第 20 层", "20F", "<b>20</b>层"):
                request.return_value = dict(scene="Nether", title="深渊-禁踏领域-", floor=label)
                self.assertEqual(device_bridge.read_overview(info),
                                 dict(scene="Nether", version="refresh", floor=20))
            request.return_value["floor"] = "下一层（第21层）"
            self.assertNotIn("floor", device_bridge.read_overview(info))

    def test_old_plugin_and_header(self):
        with patch.object(device_bridge, "bridge_post") as request:
            for version in ("0.3.0", "", "unknown"):
                self.assertEqual(device_bridge.read_overview({"plugin": version}), {})
            request.assert_not_called()
            request.return_value = dict(scene="Home", level="75", name="unused", gold="6,055,382",
                                        stamina="<color=#FFFFFF>67</color>/480", gems="1,190")
            info = dict(plugin="0.4.0", port=1234)
            self.assertEqual(device_bridge.read_overview(info),
                             dict(scene="Home", level=75, gold=6055382, stamina=67, maxStamina=480, gems=1190))
            request.assert_called_once_with("overview", port=1234, timeout=1.5)
            request.return_value = dict(scene="NetherTop", title="深淵-禁踏領域-", tickets="×302")
            self.assertEqual(device_bridge.read_overview(info),
                             dict(scene="NetherTop", version="refresh", tickets=302))
            request.return_value = dict(scene="Nether", title="深渊", floor="20フロア目", power="1,200",
                                        keys="0", coins="322", erosion="未知", stamina="...")
            self.assertEqual(device_bridge.read_overview(info),
                             dict(scene="Nether", version="classic", floor=20, power=1200, keys=0, coins=322))

    def test_idle_map_cached_only_for_the_same_process_version_and_floor(self):
        hud = dict(scene="Nether", version="refresh", floor=10)
        info = dict(port=8888, pid=13)
        with patch.object(desktop, "read_overview", return_value=hud) as check, \
                patch.object(desktop, "bridge_post", return_value=map_frame(10)) as read:
            chart = desktop.current_map(info, hud, None)
            self.assertEqual(chart["nodes"][0]["floor"], 11)
            self.assertIs(desktop.current_map(info, hud, chart), chart)
            read.assert_called_once()
            check.return_value = dict(hud, floor=11)
            self.assertIsNone(desktop.current_map(dict(info, pid=14), hud, chart))
            self.assertIsNone(desktop.current_map(info, dict(hud, version="classic"), chart))
            self.assertIsNone(desktop.current_map(info, dict(hud, floor=12), chart))
            self.assertEqual(read.call_count, 4)

    def test_week_rollover_counts_distinct_successes(self):
        def run(key, start, *results):
            return dict(id=key, owner="daily", started=start, duration=44,
                        results=[dict(task=t, status=s) for t, s in results])
        reward = ("claim_gifts", "done")
        rows = [run("new", "2026-01-01 05:30:01", reward, ("expedition", "blocked")),
                run("old", "2026-01-01 05:30:00", reward, ("tavern", "done")),
                run("y", "2025-12-31 21:45:50", ("claim_gifts", "incomplete")),
                run("long-ago", "2025-12-25 22:01:40", reward),
                dict(run("other", "2026-01-01 10:20:10", reward), owner="classic")]
        week = desktop.daily_week(rows, date(2026, 1, 1))
        self.assertEqual(len(week), 7)
        self.assertEqual(week[-1], dict(day=1, month=1, weekday="四", ids=["claim_gifts", "tavern"],
                                       sessions=2, duration=88, last="new"))
        self.assertEqual((week[-2]["sessions"], week[-2]["ids"]), (1, []))
        self.assertFalse(any(day["sessions"] for day in week[:-2]))


class ViewTests(unittest.TestCase):
    def setUp(self):
        self.view = {}
        self.events = []
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(telemetry.observe(self.record))

    def record(self, kind, data):
        telemetry.update(self.view, kind, data)
        if kind == "battle":
            self.events.append(dict(self.view["battle"]))

    def test_map_rounding_segments_and_stable_node_ids(self):
        dev = Replay(map_frame(10))
        led = AbyssLedger(10, 50, 1, 321)
        cands = abyss_ui.read_candidates(dev, led.floor, log=Mock())
        room = abyss._choose_room(dev, cands, led, log=Mock())
        chart = self.view["charts"][0]
        self.assertEqual((chart["start"], chart["plan"][0]), (11, room.node_id))
        self.assertEqual(chart["nodes"][0]["links"], [122])
        self.assertNotIn("btn_path", json.dumps(self.view))
        telemetry.publish("entered", id=room.node_id, floor=11, kind=room.type)
        telemetry.publish("purchase", floor=10, name="装备袋", price=100)
        self.assertEqual(self.view["loot"][0]["floor"], 11)
        self.assertEqual(chart["visited"], [112])
        self.assertNotIn(112, chart["plan"])
        abyss_ui.read_candidates(Replay(map_frame(20)), 20, log=Mock())
        self.assertEqual([c["start"] for c in self.view["charts"]], [11, 21])
        self.assertTrue(chart["visited"])
        self.assertFalse(dev.clicks)

    def test_path_matches_actual_edges_and_suffix(self):
        nodes = [dict(id=1, kind="battle", links=[2, 3]), dict(id=2, kind="shop", links=[4]),
                 dict(id=3, kind="shop", links=[5]), dict(id=4, kind="elite", links=[]),
                 dict(id=5, kind="boss", links=[])]
        self.assertEqual(telemetry.projected(nodes, 1, ("battle", "shop", "boss")), [1, 3, 5])
        self.assertEqual(telemetry.projected(nodes, 1, ("battle", "boss")), [1])

    def test_no_duplicate_drops_or_shop_stock_and_separate_settlement(self):
        def item(kind, *parts, active=True):
            return node("Thumbnail_ContentAll", node("RootUI", node("Fade", node(kind, *parts))), active=active)
        root = node("UICanvas", node("RightContents", node("Scroll", node("Item",
                    item("EquipmentNether"), item("Item", active=False), item("AbyssCode")))))
        for _ in range(2):
            telemetry.publish("grid", source="battle", floor=17, tree={"canvases": [root, root]})
        telemetry.publish("grid", source="reward", floor=17,
                          tree=frame(node("Popup_NetherShop(Clone)", item("Item"))))
        self.assertEqual(self.view["loot"], [dict(source="battle", floor=17, name="装备", count=1)])
        root = node("UICanvas", node("Scene_NetherResult", node("Contents",
                    node("ScoreList", node("TotalScore", node("Value", text="1,213"))),
                    node("Contents2", node("ItemList", item("Equipment", node("Sprite_RankFrame_L")))))))
        telemetry.publish("grid", source="returned", floor=20, tree={"canvases": [root]})
        self.assertEqual(self.view["score"], 1213)
        self.assertEqual(self.view["returned"], {"装备 · L": 1})
        self.assertEqual(len(self.view["loot"]), 1)

    def test_send_only_after_box_closes(self):
        with patch.object(abyss, "time") as clock:
            clock.monotonic.side_effect = itertools.count(0, 0.1)
            abyss._send_items(BoxDevice(box(1), box(1, selected=(0,)), map_frame(10)), Mock())
            self.assertEqual(self.view["sent"], 1)
            abyss._send_items(BoxDevice(box(0, empty=True), map_frame(10)), Mock())
            self.assertEqual(self.view["sent"], 1)

    def test_battle_hud_separates_free_front_and_healing_back(self):
        dev = BattleDevice(fight(mana=4, front_cost=0, hp=[100, 100]),
                           fight(mana=4, front_cost=0, preview="烈风", portraits=2),
                           fight(mana=4, markers=2, hp=[45, 100]),
                           fight(mana=4, preview="崩坏", portraits=4),
                           frame(scene="ExplorarionNetherResult"))
        with patch.object(abyss_battle, "time") as clock:
            clock.monotonic.side_effect = itertools.count(0, .1)
            self.assertEqual(abyss_battle.play_battle(dev, COLLAPSE, log=Mock(), reserve_for_shield=True), 1)
        self.assertEqual(dev.clicks, [FRONT, CENTER, BACK, CENTER])
        self.assertTrue(self.events[1]["freeFront"])
        self.assertEqual(self.events[1]["casts"], 0)
        self.assertNotEqual(self.events[1]["members"], 2)
        self.assertTrue(self.events[2]["lowHp"])
        self.assertEqual(self.events[2]["lowestHp"], 45)
        self.assertEqual(self.view["battle"]["frontCasts"], 1)
        self.assertEqual(self.view["casts"], 1)

    def test_battle_hud_updates_and_end_without_new_inputs(self):
        result = frame(scene="ExplorarionNetherResult")
        for _ in range(2):
            dev = BattleDevice(fight(mana=8, markers=2, shield=True, fallen=[1]),
                               fight(preview="崩坏", portraits=4), result)
            with patch.object(abyss_battle, "time") as clock:
                clock.monotonic.side_effect = itertools.count(0, .1)
                self.assertEqual(abyss_battle.play_battle(dev, COLLAPSE, log=Mock()), 1)
            self.assertEqual(dev.clicks, [BACK, CENTER])
        self.assertTrue(self.events[0]["shield"])
        self.assertEqual(self.events[0]["mana"], 8)
        self.assertEqual(self.events[0]["fallen"], 1)
        self.assertEqual(self.events[1]["members"], 4)
        self.assertFalse(self.view["battle"]["active"])
        self.assertEqual((self.view["casts"], self.view["fights"]), (2, 2))


if __name__ == "__main__":
    unittest.main()

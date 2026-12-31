"""选路、收获、跨局统计的离线回放。"""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from itertools import count

from abyss_refresh_test import Replay, a, button, frame, map_frame, node

import numpy as np

from dotabyss_agent import abyss_plan as p, harvest, telemetry
from dotabyss_agent.earnings import Earnings
from dotabyss_agent.routes import RouteBook, PRESETS
from dotabyss_agent.engine import RunEngine
from dotabyss_agent.settings import Preferences


def room(*route):
    return p.Candidate(route[0], 100, 50, 8, routes=(route[1:],))


def bag(tier="紫", mark="f0", name="谜之袋", count=1, sent=False):
    return dict(tier=tier, mark=mark, name=name, count=count, sent=sent, bag=True)


class Planning(unittest.TestCase):
    def setUp(self):
        self.led = p.AbyssLedger(7, 0, 0, 0)
        self.plans = deepcopy(PRESETS)
        self.a = room("elite", "event", "boss")
        self.b = room("battle", "battle", "boss")

    def test_scores_and_orders(self):
        led = self.led
        for plan, winner in zip(self.plans, (self.b, self.b, self.a)):
            led.route_plan = plan
            self.assertIs(p.pick_room([self.a, self.b], led), winner)
        led.route_plan = self.plans[1]
        led.route_plan["weights"]["elite"] = 15
        self.assertIs(p.pick_room([self.b, self.a], led), self.a)
        self.assertEqual([x["score"] for x in p.decisions([self.b, self.a], led)["rows"]], [16, 12])

    def test_protections_and_required_elite(self):
        led = self.led
        led.route_plan = self.plans[2]
        led.fallen = 1
        self.assertIs(p.pick_room([self.a, self.b], led), self.b)
        heal = room("heal", "event", "boss")
        self.assertIs(p.pick_room([self.a, self.b, heal], led), heal)
        led.fallen = 0
        led.elite_floors.add(7)
        led.route_plan["consecutive"] = True
        self.assertIs(p.pick_room([self.a, self.b], led), self.b)
        self.assertIs(p.pick_room([self.a], led), self.a)
        led.route_plan.update(consecutive=False, limit=1)
        self.assertIs(p.pick_room([self.a, self.b], led), self.b)
        led.floor = 17
        self.assertIs(p.pick_room([self.a, self.b], led), self.a)

    def test_resource_switches(self):
        led = self.led
        led.keys, led.coins = 1, 300
        led.route_plan = self.plans[1]
        best = room("treasure", "shop", "boss")
        self.assertIs(p.pick_room([best, self.b], led), best)
        led.route_plan.update(keys=False, coins=False)
        self.assertIs(p.pick_room([best, self.b], led), self.b)

    def test_shop_key_and_fallback(self):
        led = self.led
        led.floor, led.target_floor, led.coins = 16, 20, 300
        exits = (("elite", "shop", "treasure", "boss"), ("battle", "battle", "battle", "boss"))
        self.assertTrue(p.spend_down(led, 16, exits))
        led.floor -= 1
        self.assertFalse(p._can_use_event_key(led, exits))
        led.route_plan = self.plans[2]
        self.assertTrue(p._can_use_event_key(led, exits))
        self.assertFalse(p.spend_down(led, 16, exits))
        elite, ordinary = room("elite"), room("battle")
        self.assertIs(p.pick_room([ordinary, elite], led), elite)

    def test_profiles_and_live_override(self):
        with tempfile.TemporaryDirectory() as d:
            pref = Preferences(Path(d))
            book = pref.routes
            key = book.change("save", dict(self.plans[2], id="", name="配置甲"))
            schedule = deepcopy(book.schedule)
            schedule["2"].update(split=True, ids=[key, "elite", "balanced"])
            book.change("schedule", schedule)
            self.assertEqual([p["id"] for p in RouteBook(Path(d)).snapshot(2)], schedule["2"]["ids"])
            self.assertEqual(book.snapshot(1)[0]["id"], "safe")
            with self.assertRaises(ValueError):
                book.change("delete", {"id":key})
            with self.assertRaises(ValueError):
                book.change("save", dict(book.find(key), limit=-1))
            engine = RunEngine(pref)
            engine._run = dict(owner="refresh", running=True)
            engine.change_route("live", {"id":"safe"})
            self.assertEqual(engine._route_override["id"], "safe")
            engine.change_route("live", {"id":""})
            self.assertIsNone(engine._route_override)
            self.assertEqual(book.snapshot(2)[0]["id"], key)

    def test_hidden_segment_cannot_block_deletion(self):
        with tempfile.TemporaryDirectory() as d:
            book = RouteBook(Path(d))
            key = book.change("save", dict(self.plans[2], id="", name="隐藏分段"))
            schedule = deepcopy(book.schedule)
            schedule["2"].update(split=False, ids=["safe", key, "balanced"])
            book.change("schedule", schedule)
            book.change("delete", {"id": key})
            restored = RouteBook(Path(d))
            self.assertFalse(restored.error)
            self.assertEqual(restored.schedule["2"]["ids"], ["safe", "safe", "balanced"])

    def test_bad_file_retained(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"routes.json"
            path.write_text("broken", encoding="utf8")
            book = RouteBook(Path(d))
            with self.assertRaises(ValueError):
                book.change("schedule", book.schedule)
            self.assertEqual(path.read_text(), "broken")


class Harvest(unittest.TestCase):
    def test_qualities(self):
        for color, want in [((180, 145, 90), "普通"), ((220, 30, 190), "紫"),
                            ((30, 180, 240), "金"), ((0, 0, 255), "红"), ((0,0,0), "未知")]:
            self.assertEqual(harvest.quality(np.full((50,50,3),color,np.uint8)), want)

    def test_rose_bag_with_blue_question_mark(self):
        # 与日文红袋参考图的像素占比相近。蓝白问号不能覆盖下方的玫红袋身。
        tile = np.zeros((50, 50, 3), np.uint8)
        tile[10:19, 19:31] = (180, 145, 90)
        tile[26:33, 16:31] = (93, 47, 141)
        self.assertEqual(harvest.quality(tile), "红")
        tile[26:33, 16:31] = (0, 0, 0)
        tile[-4:] = (93, 47, 141)
        self.assertEqual(harvest.quality(tile), "普通")

    def test_single_award_with_empty_equipment_shell(self):
        def n(name,*children):
            return dict(name=name, children=children, screen=[10,10,110,110])
        leaf = n("Fade", n("Item", n("Button")), n("EquipmentNether", n("Waiting")))
        tile = n("Thumbnail_ContentAll", n("RootUI",leaf))
        tree = dict(canvases=[n("UICanvas",n("RightContents",n("Scroll",n("Item",tile))))])
        self.assertEqual(len(list(harvest.slots(tree, "battle"))),1)
        self.assertEqual(telemetry.reward_grid(tree,"battle")[0],{"道具":1})

    @staticmethod
    def page(*kinds, popup=None, reward=False, covered=False):
        root = "/Front/Popup_NetherRewards(Clone)" if reward else "/UICanvas/RightContents/Scroll/Item/List"
        path = root + "/Thumbnail_ContentAll/RootUI/Fade/"
        tiles = []
        for i, kind in enumerate(kinds):
            rect = [20+i*60, 20, 64+i*60, 64]
            btn = button(path + kind + "/Waiting/Button", node("Value", text="×2" if kind == "Item" else "×1"))
            btn["screen"] = rect
            item = node(kind, node("Waiting", btn), screen=rect)
            tiles.append(node("Thumbnail_ContentAll", node("RootUI", node("Fade", item))))
        extra = [popup] if popup else []
        if covered:
            extra.append(node("Popup_Confirm_Insurance(Clone)"))
        if reward:
            return frame(node("Popup_NetherEvent(Clone)"),
                         node("Popup_NetherRewards(Clone)", *tiles, button(root+"/FullScreenCloseButton")), *extra)
        page = frame(*extra, scene="ExplorarionNetherResult")
        area = node("List", *tiles, node("Recycled Cells", *tiles), screen=[0, 0, 200, 120])
        page["canvases"].append(node("UICanvas", button("/Result/Button_Next"),
                                      node("RightContents", node("Scroll", node("Item", area)))))
        return page

    @staticmethod
    def detail(name, is_bag=True):
        key = harvest.DETAIL if is_bag else "Popup_ItemDetail(Clone)"
        return node(key, button("/"+key+"/Box/Popup_Close"), node("ItemDetailInfo" if is_bag else "Info",
                    node("Name", node("Text", text=name)), node("Amount", node("Value", text="100"))))

    def inspect(self, *pages, reward=False, bad_hit=False, screenshot=None):
        dev = self.device = Replay(*pages)
        view = self.view = {}
        source = "reward" if reward else "battle"
        telemetry.update(view, "entered", dict(floor=11, id=None, kind="event" if reward else "elite"))

        def hit(x, y):
            targets = [harvest.target(n, p) for n, p, _ in harvest.slots(dev.steps[0], source)]
            dev.click_by_path((x, y))
            return "/Wrong/Button" if bad_hit else next(k[2] for k in targets if k[:2] == (y, x)) + "/Ray"

        dev.click_ui = hit
        dev.screenshot = screenshot or (lambda: np.full((150, 200, 3), (93, 47, 141), np.uint8))
        with patch.object(a, "time") as timer, telemetry.observe(lambda event, d: telemetry.update(view, event, d)):
            timer.monotonic.side_effect = count(0, .1)
            a._result_step(dev, p.AbyssLedger(10, 0, 1, 300), None, log=lambda *_: None, tree=pages[0])

    def test_result_details_precede_next_and_ignore_account_amount(self):
        kinds = ("EquipmentNether", "Item")
        page = self.page(*kinds)
        self.inspect(page, self.page(*kinds, popup=self.detail("谜之袋(杖)")), page,
                     self.page(*kinds, popup=self.detail("跳跃券", False)), page, map_frame(11))
        self.assertEqual(self.device.clicks, [(42, 42), "/" + harvest.DETAIL + "/Box/Popup_Close",
                                             (102, 42), "/Popup_ItemDetail(Clone)/Box/Popup_Close",
                                             "/Result/Button_Next"])
        self.assertEqual([(i["name"], i["tier"], i["count"], i["source"], i["floor"]) for i in self.view["items"]],
                         [("谜之袋(杖)", "红", 1, "elite", 11), ("跳跃券", "", 2, "elite", 11)])

    def test_detail_can_resolve_blue_thumbnail_as_red_or_missing_image(self):
        page = self.page("EquipmentNether")
        popup = self.detail("谜之袋(杖)")
        popup["children"][1]["children"].append(node("Thumbnail_Item", node("Waiting",
            node("Button", screen=[25, 25, 125, 125]))))
        detail = self.page("EquipmentNether", popup=popup)
        frames = iter([np.full((150, 200, 3), c, np.uint8) for c in [(180, 145, 90), (93, 47, 141)]])
        self.inspect(page, detail, page, map_frame(11), screenshot=lambda: next(frames))
        self.assertEqual(self.view["items"][0]["tier"], "红")

        def no_image():
            raise OSError("场景截图不可用")

        self.inspect(page, detail, page, map_frame(11), screenshot=no_image)
        self.assertEqual(self.view["items"][0]["tier"], "未知")
        self.assertEqual(self.view["items"][0]["name"], "谜之袋(杖)")

    def test_two_bags_with_identical_button_paths(self):
        kinds = ("EquipmentNether", "EquipmentNether")
        page = self.page(*kinds)
        self.inspect(page, self.page(*kinds, popup=self.detail("谜之袋(弓)")), page,
                     self.page(*kinds, popup=self.detail("ナゾの袋(片手剣)")), page, map_frame(11))
        self.assertEqual([i["name"] for i in self.view["items"]], ["谜之袋(弓)", "ナゾの袋(片手剣)"])
        self.assertEqual([k for k in self.device.clicks if type(k) is tuple], [(42, 42), (102, 42)])

    def test_reward_over_event_records_without_clicking_thumbnail(self):
        page = self.page("Item", "EquipmentNether", reward=True)
        popup = a._front_popups(page)[-1]
        popup["children"].append(node("Block", screen=[0, 0, 200, 100]))
        self.inspect(page, frame(node("Popup_NetherEvent(Clone)")), reward=True)
        self.assertEqual(self.device.clicks, ["/Front/Popup_NetherRewards(Clone)/FullScreenCloseButton"])
        self.assertEqual([(i["name"], i["tier"], i["count"]) for i in self.view["items"]],
                         [("道具", "", 2), ("谜之袋", "红", 1)])

    def test_treasure_reward_without_screenshot_still_advances_once(self):
        page = self.page("EquipmentNether", reward=True)
        a._front_popups(page)[0]["name"] = a._TREASURE
        dev = Replay(page, map_frame(11))
        view = {}
        with patch.object(a, "time") as timer, telemetry.observe(lambda event, d: telemetry.update(view, event, d)):
            timer.monotonic.side_effect = count(0, .1)
            a._result_step(dev, p.AbyssLedger(11, 0, 1, 300), None, log=lambda *_: None, tree=page)
        self.assertEqual(dev.clicks, ["/Front/Popup_NetherRewards(Clone)/FullScreenCloseButton"])
        self.assertEqual(view["items"], [dict(bag("未知", mark=""), floor=11, source="treasure")])

    def test_confirm_does_not_pass_through_a_new_popup(self):
        page = self.page("EquipmentNether", reward=True)
        covered = self.page("EquipmentNether", reward=True, covered=True)

        def change_page():
            self.device.steps[0] = covered
            return None

        with self.assertRaises(a.AbyssStop):
            self.inspect(page, map_frame(11), reward=True, screenshot=change_page)
        self.assertEqual(self.device.clicks, [])

    def test_resume_blocked_reward_at_floor_28(self):
        # 28F 回收贵重物品。缩略图 Button 可交互，但中心 (640,360) 被顶层 Block 遮住。
        root = "/Front/Popup_NetherRewards(Clone)/Box"
        close = root + "/Parent/FullScreenCloseButton"
        rect = [582, 302, 698, 418]
        icon = "Thumbnail_ContentAll_Nether/RootUI/Fade/EquipmentNether"
        hit = root + "/Contents/ContentsMiddle/" + icon + "/Thumbnail_Equipment_Nether/Waiting/Button"
        btn = button(hit, node("Ray", screen=rect), node("SpriteJob", screen=[576, 388, 613, 425]))
        btn["screen"] = rect
        gear = node("EquipmentNether", node("Thumbnail_Equipment_Nether", node("Waiting", btn)), screen=rect)
        tile = node("Thumbnail_ContentAll_Nether", node("RootUI", node("Fade", gear)))
        popup = node("Popup_NetherRewards(Clone)", node("Box", node("Parent", button(close)),
                     node("Contents", node("ContentsMiddle", tile), node("Block", screen=[240, 293, 1040, 426]))))
        page = map_frame(28, 100, unlocked=False)
        page["canvases"][1]["children"].extend([node("Popup_NetherEvent(Clone)"), popup])
        self.assertEqual(harvest.target(*next(harvest.slots(page, "reward"))[:2]), (360, 640, hit))
        old_mark = "9fe783601d80980860860818818804807403"
        new_mark = "fef783e00d00c8086082081080c804c03403"
        previous = dict(owner="refresh", status="failed", view=dict(
            room=dict(floor=28, kind="event"),
            items=[dict(bag("普通", old_mark, "谜之袋(弓)"), source="boss", floor=10)]))
        dev = Replay(page, map_frame(28, 100))
        dev.screenshot = lambda: np.full((720, 1280, 3), (180, 145, 90), np.uint8)
        dev.click_ui = lambda x, y: self.fail("不应点击奖励浮层中的图标")
        with tempfile.TemporaryDirectory() as directory:
            engine = RunEngine(Preferences(Path(directory)))
            engine._run = {"view": {}}
            engine._history = [previous]
            with patch.object(a, "time") as timer, patch.object(harvest, "signature", return_value=new_mark), \
                    telemetry.observe(engine._observe):
                timer.monotonic.side_effect = count(0, .1)
                led = a.prepare_run(dev, a.AbyssMode.REFRESH, 1, 30, {}, log=lambda *_: None, difficulty=2)
            self.assertEqual(led.floor, 28)
            self.assertEqual(dev.clicks, [close])
            self.assertEqual(engine._run["view"]["items"],
                             [dict(bag("普通", new_mark, "谜之袋(弓)"), source="event", floor=28)])
            self.assertEqual(len(previous["view"]["items"]), 1)

    def test_reward_marks_require_confident_names(self):
        samples = {"f"*36: "谜之袋(杖)", "0"*36: "谜之袋(弓)"}
        entries = [bag(mark="000"+"f"*33), bag(mark="f"*18+"0"*18), bag(mark="")]
        harvest.name_bags(entries, samples)
        self.assertEqual([e["name"] for e in entries], ["谜之袋(杖)", "谜之袋", "谜之袋"])
        harvest.name_bags(entries, {"f"*18+"0"*18: "谜之袋(弓)", "e"+"f"*17+"0"*18: "谜之袋(杖)"})
        self.assertEqual(entries[1]["name"], "谜之袋")
        previous = dict(owner="refresh", status="failed", view=dict(
            room=dict(floor=24, kind="event"), items=[dict(bag(mark="f"*36, name="谜之袋(杖)"), source="elite")]))
        pending = dict(entries=[bag(mark="f"*36)], floor=28, origin="event")
        harvest.resume_names(previous, pending)
        self.assertEqual(pending["entries"][0]["name"], "谜之袋")

    def test_battle_block_before_dispatch_requires_same_result(self):
        page = self.page("EquipmentNether")
        for changed, error in [(False, a.BridgeError("(42,42) 命中 Block，但无 PointerClick 处理器")),
                               (True, a.BridgeError("(42,42) 命中 Block，但无 PointerClick 处理器")),
                               (False, a.BridgeError("桥连接失败: TimeoutError"))]:
            dev = Replay(page, self.page("EquipmentNether", covered=True) if changed else page, map_frame(11))

            def click(x, y):
                dev.click_by_path((x, y))
                raise error

            dev.click_ui = click
            with patch.object(a, "time") as timer, telemetry.observe(lambda *_: None):
                timer.monotonic.side_effect = count(0, .1)
                if changed or "Timeout" in str(error):
                    with self.assertRaises(a.AbyssStop if changed else a.BridgeError):
                        a._result_step(dev, p.AbyssLedger(10, 0, 1, 300), None, log=lambda *_: None, tree=page)
                    self.assertEqual(dev.clicks, [(42, 42)])
                else:
                    a._result_step(dev, p.AbyssLedger(10, 0, 1, 300), None, log=lambda *_: None, tree=page)
                    self.assertEqual(dev.clicks, [(42, 42), "/Result/Button_Next"])

    def test_invalid_hit_or_changed_page_cannot_advance(self):
        page = self.page("EquipmentNether")
        detail = self.detail("谜之袋(弓)")
        with self.assertRaises(a.AbyssStop):
            self.inspect(page, page, bad_hit=True)
        self.assertEqual(self.device.clicks, [(42, 42)])
        with self.assertRaises(a.AbyssStop):
            self.inspect(page, self.page("EquipmentNether", popup=detail, covered=True))
        self.assertEqual(self.device.clicks, [(42, 42)])
        with self.assertRaises(a.AbyssStop):
            self.inspect(page, self.page("EquipmentNether", popup=detail), self.page("Item"))
        self.assertEqual(self.device.clicks, [(42, 42), "/" + harvest.DETAIL + "/Box/Popup_Close"])

    def test_no_detail_and_offscreen(self):
        page = self.page(*(["EquipmentNether"] * 4))
        self.assertEqual(len(list(harvest.slots(page, "battle"))), 3)
        page = self.page("EquipmentNether")
        self.inspect(page, page, map_frame(11))
        self.assertEqual(self.device.clicks, [(42, 42), "/Result/Button_Next"])
        self.assertEqual(self.view["items"][0]["name"], "谜之袋")

    def test_stack_and_send(self):
        view = {}
        for floor in (1, 8):
            telemetry.update(view, "entered", dict(floor=floor, id=None, kind="battle"))
            for _ in range(2):
                telemetry.update(view, "items", dict(floor=floor-1, source="battle",
                                 entries=[bag(name="谜之袋(单手剑)")]))
        telemetry.update(view, "sent", dict(count=1, entries=[bag(mark="ff")]))
        self.assertEqual(view["sent"], 1)
        self.assertFalse(view["pendingSend"])
        self.assertEqual([x["floor"] for x in view["items"]], [1, 8])
        self.assertTrue(all(x["sent"] for x in view["items"]))
        self.assertEqual(harvest.totals(view["items"]), {"紫": 2})

    def test_ambiguous_or_missing_marks_leave_only_slot_count(self):
        view = dict(items=[bag(name="谜之袋(杖)"), bag(name="谜之袋(弓)", mark="f1"), bag("红", name="谜之袋(弓)")])
        telemetry.update(view, "sent", dict(count=2, entries=[bag(mark="ff"), bag("红", mark="")]))
        self.assertTrue(view["pendingSend"])
        self.assertEqual(view["sent"], 2)
        self.assertFalse(any(row["sent"] for row in view["items"]))
        telemetry.update(view, "sent", dict(count=1, entries=[bag("红")]))
        self.assertTrue(view["pendingSend"])
        self.assertEqual([row["sent"] for row in view["items"]], [False, False, True])

    def test_second_send_merges_same_weapon_across_segments(self):
        view = {}
        staff = bag(name="谜之袋(杖)")
        for floor in (7, 18):
            telemetry.update(view, "entered", dict(floor=floor, id=None, kind="elite"))
            telemetry.update(view, "items", dict(floor=floor-1, source="battle", entries=[staff]))
            if floor == 7:
                telemetry.update(view, "sent", dict(count=1, entries=[bag()]))
        self.assertEqual([x["sent"] for x in view["items"]], [True, False])
        telemetry.update(view, "sent", dict(count=1, entries=[bag()]))
        self.assertEqual([x["floor"] for x in view["items"]], [7, 18])
        self.assertTrue(all(x["sent"] for x in view["items"]))
        self.assertEqual(harvest.totals(view["items"]), {"紫": 2})

    def test_currency_shared_reward_icon_and_multi_step(self):
        view = {}
        coin = dict(name="道具", bag=False, tier="", count=60, sent=False, mark="")
        telemetry.update(view,"entered",dict(floor=17,id=None,kind="event",keys=0,coins=629))
        telemetry.update(view,"event_choice",dict(coins=60,keys=0))
        telemetry.update(view,"items",dict(source="reward",floor=16,entries=[coin]))
        self.assertFalse(view["items"])
        telemetry.update(view,"event_choice",dict(coins=0,keys=0))
        telemetry.update(view,"items",dict(source="reward",floor=16,entries=[bag()]))
        telemetry.update(view,"balance",dict(floor=17,coins=689,keys=0))
        self.assertEqual(view["rooms"][0]["coinDelta"],60)
        self.assertEqual(harvest.totals(view["items"]),{"紫":1})
        telemetry.update(view,"entered",dict(floor=18,id=None,kind="treasure",keys=1,coins=689))
        telemetry.update(view,"items",dict(source="reward",floor=17,entries=[dict(coin,count=150)]))
        telemetry.update(view,"balance",dict(floor=18,coins=839,keys=0))
        self.assertEqual(harvest.totals(view["items"]),{"紫":1})

    def test_shop_and_sources(self):
        view = {}
        telemetry.update(view, "purchase", dict(floor=4, price=300, name="鉴定透镜", bag=False))
        telemetry.update(view, "purchase", dict(floor=4, price=300, name="谜之袋(弓)", bag=True))
        telemetry.update(view, "purchase", dict(floor=4, price=50, name="代码", code=True))
        for floor,kind in [(5,"treasure"),(6,"event"),(7,"elite"),(8,"boss")]:
            telemetry.update(view,"entered",dict(floor=floor,id=None,kind=kind))
            telemetry.update(view,"items",dict(source="reward",floor=floor-1,entries=[bag()]))
        self.assertEqual([x["source"] for x in view["items"]],["shop","shop","treasure","event","elite","boss"])
        self.assertEqual(harvest.totals(view["items"]),{"金":1,"紫":4,"道具":1})

    def test_shop_uses_visible_quality_without_guessing_red_price(self):
        entry = dict(floor=12, name="谜之袋(单手剑)", bag=True, price=300)
        self.assertEqual(harvest.purchase(dict(entry, tier="红", mark="fc"))["tier"], "红")
        self.assertEqual(harvest.purchase(dict(entry, price=999))["tier"], "未知")

    def test_incomplete_archive_is_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            archive = Path(d) / "abyss_earnings.json"
            damaged = '[{"day":"2026-12-31","route":"a","target":30}]'
            archive.write_text(damaged)
            book = Earnings(Path(d))
            self.assertTrue(book.report(0, 0, 0, "")["error"])
            self.assertEqual(archive.read_text(), damaged)

    def test_income_excludes_incomplete_and_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            book = Earnings(Path(d))
            view = dict(rooms=[dict(kind="elite",route="精英优先",seconds=31)],
                        items=[dict(bag(),source="elite"), dict(bag("金"),source="unknown"),
                               dict(bag("红"), source="elite")])
            run = dict(view=view, owner="refresh", target=30, difficulty=2, startFloor=0,
                       started="2026-12-30 11:55:00", duration=360, id="1", status="settled")
            book.append(run)
            book.append(dict(run,id="2",status="defeated"))
            book.append(dict(run,id="3",startFloor=10))
            result = Earnings(Path(d)).report(0,2,30,"精英优先")
            self.assertEqual((result["rate"],result["whole"],result["partial"]), (50,2,1))
            self.assertEqual((result["hourly"],result["red"],result["purple"],result["gold"]), (20,1,1,0))
            self.assertEqual(result["comparisons"][0]["red"], 1)
            self.assertEqual(result["sources"][1]["items"]["红"], 3)
            self.assertEqual(result["sources"][1]["seconds"],31)
            self.assertEqual(result["sources"][1]["visits"],3)
            self.assertIsNone(book.report(0,1,0,"")["rate"])


if __name__ == "__main__":
    unittest.main()

"""刷新版连通路线、末店预算和连续购买。python tests/abyss_route_test.py，不连游戏。"""
import itertools
import unittest
from unittest.mock import patch

from abyss_refresh_test import Replay, a, button, frame, hud, map_frame, node
from dotabyss_agent import abyss_plan as p, abyss_ui as ui
from dotabyss_agent.abyss_modes import AbyssMode


def room(kind, *future, x=500, visible=True):
    return p.Candidate(kind, x, 400, 0, visible=visible, routes=(future,) if future else ())


def ledger(floor=16, coins=140, target=20):
    return p.AbyssLedger(floor, 0, 1, coins, target_floor=target, quota={"rush": 5})


class RouteTests(unittest.TestCase):
    def test_recover_fallen_before_fighting_again(self):
        led = ledger(floor=17)
        battle = room("battle", "shop", "boss")
        heal = room("heal", "battle", "boss")
        self.assertIs(p.pick_room([heal, battle], led), battle)
        led.fallen = 2
        self.assertIs(p.pick_room([battle, heal], led), heal)
        self.assertIs(p.pick_room([room("heal", "elite", "boss"), battle], led), battle)
        self.assertEqual(p.pick_heal(led), "rest")

        class RoomDevice(Replay):
            def click_ui(self, x, y):
                self.click_by_path((x, y))
                return "/ui/selected"

        select = frame(node("Text", text="浄化", screen=[200, 350, 350, 460]),
                       node("Text", text="休憩", screen=[500, 350, 780, 460]))
        confirm = frame(button("/Button_Confirm"), node("Text", text="確定", screen=[600, 600, 680, 700]))
        dev = RoomDevice(select, confirm, map_frame(18))
        with patch.object(a, "time") as clock:
            clock.monotonic.side_effect = itertools.count(0, .1)
            a.resolve_room(dev, heal, led, None, log=lambda *_: None)
        self.assertEqual(dev.clicks, [(640, 405), (640, 650)])
        self.assertEqual((led.fallen, led.floor), (0, 18))
        self.assertEqual(p.pick_heal(led), "purify")

    def test_battle_beats_event_and_elite(self):
        battle, event, elite = map(room, ["battle", "event", "elite"])
        self.assertIs(p.pick_room([event, elite, battle], ledger()), battle)
        self.assertIs(p.pick_room([elite, event], ledger()), event)
        self.assertIs(p.pick_room([elite], ledger()), elite)
        battle.exits = ("elite",)
        self.assertIs(p.pick_room([battle, event], ledger()), event)

    def test_elite_two_turns_away_overrides_gold_and_key(self):
        safe = room("battle", "event", "battle", "boss")
        detour = room("shop", "treasure", "elite", "boss")
        self.assertIs(p.pick_room([detour, safe], ledger(coins=650)), safe)
        # 即使都要打精英，也比较次数。
        two = room("shop", "elite", "elite", "boss")
        self.assertIs(p.pick_room([two, detour], ledger(coins=650)), detour)

    def test_plan_only_counts_keys_in_hand(self):
        led = ledger(floor=17)
        two = room("treasure", "treasure", "boss")
        one = room("treasure", "event", "boss")
        neither = room("battle", "battle", "boss")
        self.assertIs(p.pick_room([two, one], led), one)
        self.assertIs(p.pick_room([two, one, neither], led), neither)
        led.keys = 2
        self.assertIs(p.pick_room([two, one, neither], led), two)
        self.assertEqual(led.keys, 2)
        led.keys = 0
        self.assertIs(p.pick_room([room("elite", "battle", "boss"), two], led), two)
        self.assertIs(p.pick_room([room("event", "battle", "boss"), neither], led), neither)

    def test_last_stop_tracks_all_return_floors(self):
        shop, battle = room("shop", "boss"), room("battle", "boss")
        for target in (10, 20, 30):
            led = ledger(target - 2, 100, target)
            self.assertIs(p.pick_room([battle, shop], led), shop)
            led.coins = 0
            self.assertIs(p.pick_room([battle, shop], led), battle)
        self.assertIs(p.pick_room([battle, shop], ledger(8, 250, 20)), battle)
        self.assertIs(p.pick_room([battle, shop], ledger(8, 300, 20)), shop)
        self.assertIs(p.pick_room([battle, shop], ledger(18, 100, 20)), shop)

    def test_plan_for_last_store_but_do_not_chase_events(self):
        early = room("shop", "battle", "battle", "boss")
        late = room("battle", "battle", "shop", "boss")
        none = room("battle", "battle", "battle", "boss")
        self.assertIs(p.pick_room([early, none, late], ledger()), late)
        self.assertIs(p.pick_room([early, none], ledger()), early)
        risky = room("event", "event", "shop", "boss")
        self.assertIs(p.pick_room([early, risky], ledger()), early)
        self.assertIs(p.pick_room([risky, none], ledger()), none)
        self.assertEqual(p.pick_room([room("event", "battle", "shop", "boss"), none],
                                  ledger()).type, "event")
        self.assertEqual(p.pick_room([room("treasure"), room("battle")], ledger()).type, "treasure")

    def test_spend_depends_on_future_reachable_shops(self):
        led = ledger()
        safe = ("battle", "battle", "battle", "boss")
        later = ("battle", "battle", "shop", "boss")
        risky = ("battle", "elite", "shop", "boss")
        self.assertFalse(p.spend_down(led, 16, (safe, later)))
        self.assertTrue(p.spend_down(led, 16, (safe, risky)))
        self.assertFalse(p.spend_down(led, 16, (risky,)))  # 唯一通路都要打精英
        self.assertFalse(p.spend_down(ledger(target=30), 16, (safe,)))
        self.assertFalse(p.spend_down(led, 16, (("battle",),)))  # 断路
        self.assertTrue(p.spend_down(led, 19, ()))
        self.assertFalse(p.spend_down(led, 17, (("shop",),)))

    def test_triple_event_outer_diagonals_avoid_an_elite(self):
        # 实测 17F 三列事件房，18F 左边普通、中间精英、右边事件。
        # 两条外斜路的三块路砖都比标准位置向外偏 17。
        def floor(kind, x, y, width=408):
            return dict(type=kind, pos=[x, y], size=[width, 408])

        event = floor("event", 0, -2520, 1500)
        rooms = [floor("battle", -1068, -2880), floor("elite", 0, -2880),
                 floor("event", 1068, -2880)]
        straight = [[0, -2631], [0, -2721]]
        left = [[-719, -2610], [-818, -2670], [-917, -2730]]
        right = [[-x, y] for x, y in left]

        def exits(tiles, start=event):
            data = dict(rooms=rooms, roads=[dict(pos=xy) for xy in tiles])
            return set(ui._linked_indices(start, data))

        self.assertEqual(exits(straight + left + right), {0, 1, 2})
        self.assertEqual(exits(straight + left[:-1] + right[1:]), {1})
        self.assertEqual(exits([left[0], [-801, -2670], left[2]]), set())
        self.assertEqual(exits(left, floor("battle", -534, -2520)), set())
        # 单列的普通斜路仍然有效。
        self.assertEqual(exits([[-702, -2610], [-801, -2670], [-899, -2730]],
                               floor("battle", -534, -2520)), {0})
        # 三列房的中心也可能在左侧，右斜路从第 0 列连至 534。
        rooms[2]["pos"][0] = 534
        self.assertEqual(exits([[x - 534, y] for x, y in right],
                               floor("event", -534, -2520, 1500)), {2})

    def test_hidden_treasure_does_not_open_a_shortcut(self):
        # 16F 的三条路都存在，17F 中间隐藏的宝箱却不能点。
        def next_rooms(hide, effect, enabled=False):
            start = node("MapFloor_Single_Battle(Clone)", pos=[-534, -2160], size=[408, 408])
            paths = [node("MapRoad_Earth(Clone)", pos=xy) for xy in [
                [-702, -2250], [-801, -2310], [-899, -2370],
                [-534, -2271], [-534, -2361], [-366, -2250], [-267, -2310], [-168, -2370]]]
            left = node("MapFloor_Single_Treasure(Clone)", pos=[-1068, -2520], size=[408, 408])
            center = node("MapFloor_Single_Treasure(Clone)", node("Anim",
                          button("/Center/Button", enabled=enabled),
                          node("Hide", active=hide), node("HideOpenEffect", active=effect)),
                          pos=[-534, -2520], size=[408, 408])
            right = node("MapFloor_Single_Battle(Clone)", pos=[0, -2520], size=[408, 408])
            canvas = node("MapCanvas", node("Front", start, *paths, left, center, right))
            data = ui.read_map(dict(canvases=[canvas]))
            return set(ui._linked_indices(data["rooms"][0], data))

        self.assertEqual(next_rooms(True, True), {1, 3})
        self.assertEqual(next_rooms(True, False), {1, 2, 3})   # 普通的远层迷雾
        self.assertEqual(next_rooms(False, True), {1, 2, 3})
        self.assertEqual(next_rooms(True, True, enabled=True), {1, 2, 3})

    def test_identical_future_rooms_do_not_merge_disconnected_branches(self):
        def floor(kind, x, i, width="Single", enabled=False):
            name = f"MapFloor_{width}_{kind}(Clone)"
            return node(name, button("/Front/" + name + "/Button", enabled=enabled),
                        pos=[x, -360 * i], size=[408 if width == "Single" else 942, 408],
                        screen=[100, 200, 300, 400])

        def roads(lane, i):
            return [node("MapRoad_Fire(Clone)", pos=[lane, -360 * i - dy]) for dy in (111, 201)]

        current = floor("Shop", -267, 6, "Double", True)
        front = node("Front", current, *roads(-534, 6), *roads(0, 6),
                     floor("Battle", -534, 7), floor("Battle", 0, 7),
                     *roads(-534, 7), *roads(0, 7),
                     floor("BattleMiniBoss", -534, 8), floor("Battle", 0, 8),
                     *roads(-534, 8), *roads(0, 8),
                     floor("Shop", -534, 9), floor("Event", 0, 9),
                     *roads(-534, 9), *roads(0, 9), floor("BattleBoss", -267, 10, "Double"))
        canvas = node("MapCanvas", front)
        t = dict(canvases=[canvas])
        c, = ui.read_candidates(Replay(t), 15, lambda *_: None)
        self.assertEqual(c.exits, ("battle",))
        self.assertEqual(set(c.routes), {("battle", "elite", "shop", "boss"),
                                         ("battle", "battle", "event", "boss")})
        # 进入商店后，当前房和道路移入 Back，邻列的另一家店不可用。
        first, front["children"] = front["children"][:5], front["children"][5:]
        canvas["children"] += [node("Back", *first, floor("Shop", 534, 6)),
                               node("MapChara", pos=[-267, -2130])]
        self.assertEqual(ui.shop_routes(t), c.routes)
        self.assertTrue(p.spend_down(ledger(), 16, ui.shop_routes(t)))
        canvas["children"][-1]["pos"] = [1068, -2130]
        self.assertEqual(ui.shop_routes(t), ())

    def test_insurance_stops_before_any_click(self):
        t = map_frame(10, unlocked=False)
        popup = "/PopupService/Popup_Confirm_Insurance(Clone)/Box/Contents/Popup_ButtonSet2/"
        t["canvases"][1]["children"].append(node("Popup_Confirm_Insurance(Clone)",
            button(popup + "Button_Cancel"), button(popup + "Button_Confirm")))
        dev = Replay(t)
        led = ledger(9, 29, 10)
        with patch.object(a, "time") as clock:
            clock.monotonic.side_effect = itertools.count(0, .1)
            result = a.run_to_floor(dev, led, log=lambda *_: None)
        self.assertEqual(result, {"status": "insurance", "floor": 10, "rooms": 0})
        self.assertFalse(dev.clicks)

    def test_game_over_on_target_is_not_success(self):
        t = map_frame(10, unlocked=False)
        t["canvases"][1]["children"].append(node("Popup_NetherGameOver(Clone)",
            node("Text", text="確認して次へ"),
            button("/PopupService/Popup_NetherGameOver(Clone)/Box/Parent/FullScreenCloseButton")))
        dev = Replay(t)
        with patch.object(a, "time") as clock:
            clock.monotonic.side_effect = itertools.count(0, .1)
            result = a.run_to_floor(dev, ledger(10, 29, 10), log=lambda *_: None)
        self.assertEqual(result["status"], "defeated")
        self.assertFalse(dev.clicks)

    def test_pan_instead_of_selecting_visible_elite(self):
        elite, safe = room("elite"), room("battle", x=1430, visible=False)
        visible = room("battle", x=950)
        dev = Replay(map_frame(16))
        actions = []
        dev.swipe = lambda *args, **kw: actions.append(args)
        with patch.object(a, "_press_recenter"), patch.object(a, "_ready_tree"), \
                patch.object(a, "read_candidates", side_effect=[[elite, safe], [elite, visible]]):
            self.assertIs(a._choose_room(dev, [elite, safe], ledger(), lambda *_: None), visible)
        self.assertEqual(len(actions), 1)
        self.assertLess(actions[0][2], actions[0][0])


def offer(name, price, kind, **kw):
    return {"name": name, "price": price, kind: True, **kw}


def confirm(name, before, after, kind):
    return frame(node("Popup_Confirm_NetherShop(Clone)", node(kind), node("Text", text=name),
                      node("ValueBefore", text=str(before)), node("ValueAfter", text=str(after)),
                      button("/Popup_Confirm_NetherShop(Clone)/Box/Contents/Popup_ButtonSet2/Button_Confirm")))


class ShopTests(unittest.TestCase):
    def test_bags_then_other_goods(self):
        small = offer("双手剑袋", 30, "bag")
        large = offer("装备袋", 100, "bag")
        gold = offer("金袋", 300, "bag", gold_bag=True)
        item = offer("鉴定透镜", 300, "item")
        stock = [small, large, item, gold]
        for budget, choice in [(450, gold), (300, gold), (130, large), (90, small), (28, None)]:
            self.assertIs(p.pick_last_purchase(stock, ledger(coins=budget)), choice)
        self.assertIs(p.pick_last_purchase([item, dict(gold, sold=True)], ledger(coins=300)), item)
        self.assertIsNone(p.pick_last_purchase([dict(small, buyable=False), dict(large, price=0),
                                               offer("未知", 40, "unknown")], ledger()))

    def test_minimize_change_and_check_slots(self):
        target = offer("冲锋", 150, "code", color="rush")
        key = offer("钥匙", 100, "item")
        lens = offer("道具", 100, "item")
        led = ledger(coins=200)
        self.assertIs(p.pick_last_purchase([target, key, lens], led), key)
        led.slots = led.carry_cap
        self.assertIsNone(p.pick_last_purchase([target], led))
        led.levels[target["name"]] = 2
        self.assertIs(p.pick_last_purchase([target], led), target)
        led.grant(target["name"], "rush")
        self.assertIsNone(p.pick_last_purchase([target, dict(target, color=None)], led))

    def test_dont_displace_lens_for_a_key_just_before_return(self):
        key = offer("ナゾの鍵", 100, "item")
        lens = offer("鉴定透镜「装备」", 300, "item")
        other = [offer("马赫激流・改", 100, "code", color="impact"),
                 offer("恶魔化身・真", 150, "code", color="risk")]
        stock = [key, lens, *other]
        led = ledger(18, 371)
        self.assertIs(p.pick_last_purchase(stock, led, floor=19), lens)
        self.assertIs(p.pick_last_purchase([key], led, floor=19), key)
        self.assertIs(p.pick_last_purchase(stock, led, floor=18), key)
        led.coins = 400
        self.assertIs(p.pick_last_purchase(stock, led, floor=19), lens)

    def test_leave_space_for_forced_debuff_without_blocking_upgrades(self):
        led = ledger(floor=19, coins=600)
        led.erosion, led.slots = 295, 9
        new = offer("暗影之力", 50, "code", color="rush")
        upgrade = offer("电光狙击・改", 100, "code", color="rush")
        bag = offer("装备袋", 100, "bag")
        led.levels[upgrade["name"]] = 1
        self.assertEqual(led.optional_slots(), 0)
        self.assertEqual(p.pick_code([new], led, 2), ("skip", None))
        self.assertEqual(p.pick_code([new, upgrade], led, 2), ("take", 1))
        self.assertIsNone(p.pick_shop_code([new], led))
        self.assertIsNone(p.pick_last_purchase([new], led))
        self.assertIs(p.pick_last_purchase([new, upgrade], led), upgrade)
        self.assertIs(p.pick_last_purchase([new, upgrade, bag], led), bag)
        led.erosion = 294
        self.assertEqual(led.optional_slots(), 1)
        self.assertIs(p.pick_last_purchase([new], led), new)
        led.erosion = 300
        self.assertEqual(led.optional_slots(), 1)

    def test_mismatched_confirmations_still_stop(self):
        bag = offer("装备袋", 100, "bag")
        item = offer("钥匙", 100, "item")
        good = confirm("装备袋", 129, 29, "EquipmentNether")
        self.assertTrue(a._verify_purchase(good, bag, 129, final_shop=True))
        self.assertFalse(a._verify_purchase(good, bag, 129))
        self.assertFalse(a._verify_purchase(good, bag, 129, AbyssMode.CLASSIC, final_shop=True))
        self.assertFalse(a._verify_purchase(good, item, 129, final_shop=True))
        for wrong in [confirm("钥匙", 129, 29, "EquipmentNether"),
                      confirm("钥匙", 129, 28, "Thumbnail_Item_Value"),
                      confirm("钥匙", 130, 30, "Thumbnail_Item_Value"),
                      confirm("鉴定透镜", 129, 29, "Thumbnail_Item_Value")]:
            self.assertFalse(a._verify_purchase(wrong, item, 129, final_shop=True))

    def test_buy_several_without_gold_and_stop_before_next_boss(self):
        # 两只同名不同价的袋，不能把之前售罄的格子当成本次成功。
        stock = [("谜之袋(弓)", 30, "EquipmentNether"), ("谜之袋(弓)", 100, "EquipmentNether"),
                 ("ナゾの鍵", 100, "Thumbnail_Item_Value")]

        def shop(coins, sold=()):
            items = []
            for i, (name, price, kind) in enumerate(stock):
                items.append(node("List_NetherShop", node("TextName", text=name),
                                  node(kind), node("Text", text=str(price)), node("SoldOut", active=i in sold),
                                  node("Button_Price", screen=[100*i, 100, 100*i+90, 300],
                                       button=dict(interactable=True, path="/List/Button_Price"))))
            t = frame(node("Popup_NetherShop(Clone)",
                           node("NetherCoinHeader", node("Coin", node("Value", text=str(coins)))),
                           *items, button("/Popup_NetherShop(Clone)/Button_Close")))
            t["canvases"].append(hud(19))
            return t

        reward = frame(node("Popup_NetherRewards(Clone)", node("Text", text="報酬獲得"),
                            button("/Popup_NetherRewards(Clone)/FullScreenCloseButton")))
        steps, paid, coins = [shop(245)], [], 245
        for i in (1, 0, 2):
            name, price, kind = stock[i]
            paid.append(i)
            steps += [confirm(name, coins, coins - price, kind), reward, shop(coins - price, paid)]
            coins -= price
        dev = Replay(*steps, map_frame(19))
        dev.click_ui = lambda x, y: dev.click_by_path((x, y))
        led = ledger(18, 245)
        with patch.object(a, "time") as clock:
            clock.monotonic.side_effect = itertools.count(0, .1)
            a.resolve_room(dev, room("shop", "boss"), led, None, log=lambda *_: None)
            self.assertEqual((led.floor, led.coins), (19, 15))
            self.assertEqual(dev.clicks[:-1:3], [(145, 270), (45, 270), (245, 270)])
            self.assertTrue(dev.clicks[-1].endswith("/Button_Close"))
            # 同样的第 19 层货架，目标是 30 时仍应为下一段保留预算。
            dev = Replay(shop(245), map_frame(19))
            a._resolve_shop(dev, ledger(19, 245, 30), None, log=lambda *_: None)
            self.assertEqual(len(dev.clicks), 1)


if __name__ == "__main__":
    unittest.main()

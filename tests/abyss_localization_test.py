"""按实机按钮层次重建的中日文混合界面，只回放助手的选择，不连接游戏。"""
import itertools
import unittest
from unittest.mock import patch

from abyss_refresh_test import AbyssLedger, Replay, a, button, frame, map_frame, node
from dotabyss_agent.abyss_plan import parse_event_desc, pick_debuff
from dotabyss_agent.abyss_ui import read_map


class RayDevice(Replay):
    def click_ui(self, x, y):
        popup = a._front_popups(self.ui_tree())[-1]
        hits = [n["button"]["path"] for n, on in a._walk_active(popup)
                if on and n.get("button", {}).get("interactable") and n.get("screen")
                and n["screen"][0] < x < n["screen"][2] and n["screen"][1] < y < n["screen"][3]]
        if len(hits) != 1:
            raise AssertionError(hits)
        self.click_by_path(hits[0])
        return hits[0] + "/Ray"


def option(path, label, x, *children, enabled=True):
    region = [x, 350, x + 110, 415]
    b = button(path, node("Text", text=label, screen=region), *children, enabled=enabled)
    b["screen"] = region
    return b


HEAL = "/PopupService/Popup_NetherRecover(Clone)/Anim/"
GATE = "/PopupService/Popup_Comfirm_ExploreContinue_New(Clone)/Box/Contents/ContentsMiddle/Popup_ButtonSet2/"
RETURN = "/Popup_Confirm_Button2(Clone)/Box/Contents/Popup_ButtonSet2/Button_Confirm"


def heal(selected=None):
    cards = [option(HEAL + f"Contnet/{kind}/Button", label, x,
                    node("Selected", active=selected == kind))
             for kind, label, x in (("Cleanse", "净化", 190), ("Rest", "休息", 550), ("Change", "转换", 914))]
    return frame(node("Popup_NetherRecover(Clone)", *cards,
                      node("Text", text="深渊代码转换", screen=[850, 433, 1120, 522]),
                      option(HEAL + "ButtonSet/Button_Confirm", "确定", 740, enabled=bool(selected))))


def gate(advance="继续", enabled=True):
    tree = map_frame(10, unlocked=False)
    tree["canvases"][1]["children"].append(node("Popup_Comfirm_ExploreContinue_New(Clone)",
        node("Text", text="下一层（第11层）"),
        node("Text", text="继续", screen=[20, 230, 80, 270]),
        option(GATE + "Button_Break", "中断", 310),
        option(GATE + "Button_Cancel", "返回", 535),
        option(GATE + "Button_Confirm", advance, 760, enabled=enabled)))
    return tree


class LocalizationTests(unittest.TestCase):
    def setUp(self):
        timer = patch.object(a, "time")
        timer.start().monotonic.side_effect = itertools.count(0, .2)
        self.addCleanup(timer.stop)
        self.log = lambda *_: None
        self.led = AbyssLedger(10, 60, 1, 300, target_floor=20)

    def test_recovery_requires_the_selected_card(self):
        for fallen, expected in ((0, "Cleanse"), (1, "Rest")):
            self.led.fallen = fallen
            d = RayDevice(heal(), heal(expected), map_frame(11))
            a._resolve_heal(d, self.led, self.log)
            self.assertEqual(d.clicks, [HEAL + f"Contnet/{expected}/Button", HEAL + "ButtonSet/Button_Confirm"])
        d = RayDevice(heal(), heal("Change"))
        with self.assertRaises(a.AbyssStop):
            a._resolve_heal(d, self.led, self.log)
        self.assertEqual(d.clicks, [HEAL + "Contnet/Cleanse/Button"])

    def test_continue_and_return_verify_distinct_buttons(self):
        d = RayDevice(gate(), frame(button(a._USE), node("Text", text="1倍")), map_frame(10))
        a.boss_floor_continue(d, self.led, False, self.log)
        self.assertEqual(d.clicks, [GATE + "Button_Confirm", a._USE])
        self.led.target_floor = 10
        confirm = frame(node("Popup_Confirm_Button2(Clone)", node("Text", text="确定要返回吗？\n返回后可获得探索奖励。"),
                             button(RETURN, node("Text", text="返回"))))
        result = frame(node("Scene_NetherResult", node("ScoreList", node("FloorScore",
                       node("Base", node("Value", text="10"))))), scene="NetherTop")
        d = RayDevice(gate(), confirm, result)
        a.boss_floor_continue(d, self.led, True, self.log)
        self.assertEqual(d.clicks, [GATE + "Button_Cancel", RETURN])

    def test_ambiguous_or_paid_gate_cannot_continue(self):
        for t in (gate("返回"), gate(enabled=False),
                  frame(node("Text", text="返回"), node("Text", text="继续"))):
            d = RayDevice(t)
            with self.assertRaises(a.AbyssStop):
                a.boss_floor_continue(d, self.led, False, self.log)
            self.assertFalse(d.clicks)
        for message in ("要消耗宝石继续吗？", "返回", "确定要返回吗？消耗 100 宝石"):
            confirm = frame(node("Popup_Confirm_Button2(Clone)", node("Text", text=message), button(RETURN)))
            d = RayDevice(gate(), confirm)
            with self.assertRaises(a.AbyssStop):
                a.boss_floor_continue(d, self.led, True, self.log)
            self.assertEqual(d.clicks, [GATE + "Button_Cancel"])

    def test_classic_floor_and_checkpoint_boundaries(self):
        t = gate()
        for n, on in a._walk_active_tree(t):
            if n.get("text") == "10フロア目":
                n["text"] = "第11层"
            elif n.get("text") == "深淵-禁踏領域-":
                n["text"] = "深渊"
        self.assertEqual(a._gate_floor(t, a.AbyssMode.CLASSIC), 10)
        for text in ("从 110F<br>开始游戏", "110Fからゲームを<br>開始する"):
            page = frame(node("Text", text=text))
            self.assertTrue(a._checkpoint_caption(page, 110))
            self.assertFalse(a._checkpoint_caption(page, 10))

    def test_translated_code_receipt_upgrade_and_full_inventory(self):
        for suffix in ("Received", "LvUp"):
            name = f"Popup_FullScreen_AbyssCode{suffix}(Clone)"
            path = f"/PopupService/{name}/Box/Parent/FullScreenCloseButton"
            t = frame(node(name, node("Text", text="确认后继续"), button(path),
                           node("AbyssCodeName", node("Text", text="护盾")),
                           node("Text2", text="安全代码系的恩惠量表提升了1点。")))
            d = Replay(t, map_frame(10))
            with patch.dict(a.CODE_COLORS):
                self.assertTrue(a._result_step(d, self.led, None, self.log))
            self.assertEqual(d.clicks, [path])
            self.assertEqual(self.led.buffs["safe"], 1)
        blocked = frame(node("Popup_NetherAbyssCodeList(Clone)",
                             node("Text", text="请选择要替换的\n深渊代码。\n"), button(a._CODE_LIST + "Button_Close")))
        d = Replay(blocked)
        with self.assertRaisesRegex(a.AbyssStop, "持码已满"):
            a.restore_held_codes(d, self.led, self.log)
        self.assertFalse(d.clicks)

    def test_treasure_result_cannot_select_another_card(self):
        name = "Popup_NetherTreasure(Clone)"
        path = f"/PopupService/{name}/FullScreenButton"
        for enabled in (False, True):
            card = frame(node(name, button(f"/PopupService/{name}/Anim/ButtonSet/Button_Confirm"),
                              node("Text", text="确认后继续"), button(path, enabled=enabled)))
            self.assertFalse(a._overlay_present(card))
        reward = frame(node(name, button(path), node("Text", text="确认后继续")))
        d = Replay(reward, reward, map_frame(10))
        for _ in range(2):
            self.assertTrue(a._result_step(d, self.led, None, self.log))
        self.assertEqual(d.clicks, [path, path])

    def test_mileage_receipt_never_approves_disassembly_on_entry(self):
        close = "/Popup_MileageResult(Clone)/Box/Popup_Close"
        result = node("Popup_MileageResult(Clone)", button(close), node("Text", text="分解了201件装备，获得以下奖励。"),
                      node("TextNote", text="装备持有数量已达上限，已自动分解。"))
        self.assertEqual(a._entry_equipment_notice(frame(result)), (close, "201"))
        with self.assertRaises(a.AbyssStop):
            a._entry_equipment_notice(frame(result, node("Popup_Confirm_Button2(Clone)", node("Text", text="分解"))))

    def test_room_title_fallback_and_event_amounts(self):
        for label, kind in (("战斗", "battle"), ("强敌", "elite"), ("治疗", "heal"), ("活动", "event")):
            room = node("MapFloor_Single_Unknown(Clone)", node("StageTitle", text=label))
            t = dict(canvases=[node("MapCanvas", node("Front", room))])
            self.assertEqual(read_map(t)["rooms"][0]["type"], kind)
        for first, second in (("浸食率10増加", "侵蚀率增加10"), ("HP30%減少", "生命值减少30%"),
                              ("アビスコイン60獲得", "获得60深渊币"), ("アビスコイン30個消費", "消耗30枚深渊币"),
                              ("ナゾの鍵1個消費", "消耗1把神秘钥匙")):
            self.assertEqual(parse_event_desc(first), parse_event_desc(second))
        self.assertTrue(a._is_locked_text("未满足条件，\n无法选择。"))
        mixed = parse_event_desc("深渊币60獲得，侵食率10上昇")
        self.assertEqual((mixed["coin_gain"], mixed["erosion_cost"]), (60, 10))
        costs = parse_event_desc("获得60深渊币消耗1把神秘钥匙")
        self.assertEqual((costs["coin_gain"], costs["coin_cost"], costs["key_cost"]), (60, 0, 1))
        self.assertEqual(costs, parse_event_desc("アビスコイン60獲得\r\nナゾの鍵1個消費"))
        self.assertEqual(pick_debuff([{"desc": "友方生命值减少30%"}, {"desc": "友方攻击力减少10%"}]), 1)


if __name__ == "__main__":
    unittest.main()

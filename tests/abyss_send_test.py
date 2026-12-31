"""安全箱按画面顺序选择，等待装填确认。只使用离线界面。"""
import itertools
import unittest
from unittest.mock import patch

from abyss_refresh_test import Replay, a, button, frame, map_frame, node
from dotabyss_agent import telemetry

PREFIX = "/Engine/View/Canvas/Front/PopupService/NormalRoot/" + a._SEND_POPUP + "/Anim/Contnet/"
SEND = PREFIX + "ItemList/Popup_ButtonSet2/Button_Confirm"
SKIP = PREFIX + "ItemList/Popup_ButtonSet2/Button_Cancel"


def item_path(i):
    return PREFIX + "ItemList/List/ScrollerV/Container/CellView(Clone)/" + (
        f"Thumbnail_ContentAll_Nether ({i})/RootUI/Fade/EquipmentNether/Waiting/Button")


def box(count=5, selected=(), slots=3, empty=False, stale=False, covered=False, **kw):
    items = []
    for i in reversed(range(count)):  # 克隆顺序不等于画面顺序
        x, y = 254 + i % 3 * 132, 340 + i // 3 * 132
        b = button(item_path(i))
        b["screen"] = [x, y, x + 100, y + 100]
        items.append(node(f"Thumbnail_ContentAll_Nether ({i})", b, node("Select", active=i in selected)))
    selection = node("SelectItem", *[
        node(f"Item{i+1}", node("Empty"),  # 物品会盖在仍激活的空格底图上
             node("Item", active=i < len(selected) and not stale)) for i in range(slots)])
    scroll = node("ScrollerV", node("Container", node("CellView(Clone)", *items)),
                  node("Recycled Cells", node("CellView(Clone)", *items)), screen=[221, 303, 1058, 602])
    listing = node("ItemList", node("List", node("Empty", active=empty), scroll),
                   button(SKIP), button(SEND, enabled=bool(selected)))
    return frame(node(a._SEND_POPUP, node("Anim", node("Contnet", selection, listing))),
                 node("Popup_Confirm_Insurance(Clone)", active=covered), **kw)


class BoxDevice(Replay):
    def click_ui(self, x, y):
        self.click_by_path((x, y))
        return item_path((x - 304) // 132 + 3 * ((y - 390) // 132)) + "/Target"


class SendTests(unittest.TestCase):
    def setUp(self):
        timer = patch.object(a, "time")
        timer.start().monotonic.side_effect = itertools.count(0, 0.1)
        self.addCleanup(timer.stop)

    def test_full_in_display_order(self):
        dev = BoxDevice(box(), box(selected=(0,)), box(selected=(0, 1)), box(selected=(0, 1, 2)), map_frame(10))
        choices = a._read_send_box(dev.steps[0]).choices
        cells = [(key, {"mark": i}) for i, key in enumerate(choices)]
        events = []
        with patch.object(a.harvest, "read_cells", return_value=cells), telemetry.observe(
                lambda kind, data: events.append((kind, data))):
            a._send_items(dev, lambda *_: None)
        self.assertEqual(events, [("sent", dict(count=3, entries=[{"mark": i} for i in range(3)]))])
        self.assertEqual(dev.clicks, [(304, 390), (436, 390), (568, 390), SEND])

    def test_partial_and_empty(self):
        dev = BoxDevice(box(1), box(1, selected=(0,)), map_frame(10))
        a._send_items(dev, lambda *_: None)
        self.assertEqual(dev.clicks, [(304, 390), SEND])
        dev = BoxDevice(box(0, empty=True), map_frame(10))
        a._send_items(dev, lambda *_: None)
        self.assertEqual(dev.clicks, [SKIP])
        self.assertIsNone(a._read_send_box(box(0)))

    def test_existing_selection_slot_count_and_next_row(self):
        dev = BoxDevice(box(slots=4, selected=(1, 2)), box(slots=4, selected=(0, 1, 2)),
                        box(slots=4, selected=(0, 1, 2, 3)), map_frame(10))
        a._send_items(dev, lambda *_: None)
        self.assertEqual(dev.clicks, [(304, 390), (304, 522), SEND])

    def test_resume_after_ticket_and_restore_from_unlocked_map(self):
        def partial():
            tree = map_frame(10, unlocked=False)
            tree["canvases"][1]["children"] += box(selected=(0,))["canvases"][1]["children"]
            return tree

        first = partial()
        ready = map_frame(10)
        dev = BoxDevice(first, box(selected=(0, 1)), box(selected=(0, 1, 2)), ready)
        with patch.object(a, "restore_held_codes") as restore:
            led = a.prepare_run(dev, a.AbyssMode.REFRESH, 1, 20, {}, log=lambda *_: None)
            restore.assert_called_once()
        self.assertEqual(led.floor, 10)
        self.assertIs(dev.ui_tree(), ready)
        self.assertEqual(dev.clicks, [(436, 390), (568, 390), SEND])

        dev = BoxDevice(partial())
        with self.assertRaises(a.AbyssStop):
            a.enter_run(dev, mode=a.AbyssMode.CLASSIC)
        self.assertFalse(dev.clicks)

    def test_stale_frame_wrong_hit_and_overlay(self):
        self.assertIsNone(a._read_send_box(box(selected=(0,), stale=True)))
        self.assertIsNone(a._read_send_box(box(covered=True)))
        for state in [box(), box(covered=True), box(selected=(0, 1)), box(selected=(0,), loading=True)]:
            dev = BoxDevice(box(), state)
            with self.assertRaises(a.AbyssStop):
                a._send_items(dev, lambda *_: None)
            self.assertEqual(dev.clicks, [(304, 390)])
        dev = BoxDevice(box())
        with patch.object(dev, "click_ui", return_value="/wrong") as tap:
            with self.assertRaises(a.AbyssStop):
                a._send_items(dev, lambda *_: None)
        tap.assert_called_once()
        self.assertFalse(dev.clicks)


if __name__ == "__main__":
    unittest.main()

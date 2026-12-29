"""Maa 原生识别、Qt PNG 编解码和游戏中的 BGR 通道约定。"""
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PySide6.QtGui import QImage

from dotabyss_agent.abyss_vision import CodeVision, code_templates, received_region
from dotabyss_agent.control import save_frame
from dotabyss_agent.images import decode_png, encode_png


class VisionTest(unittest.TestCase):
    def setUp(self):
        self.vision = CodeVision()

    def test_crop_padding_and_real_png_channel_order(self):
        data = np.arange(12 * 32 * 3, dtype=np.uint8).reshape(12, 32, 3)
        with tempfile.TemporaryDirectory() as tmp:
            for width in (1, 7, 10, 13, 16):
                view = data[::2, :width * 2:2]
                encoded = encode_png(view)
                np.testing.assert_array_equal(decode_png(encoded), view)
                path = Path(tmp) / "截图.png"
                save_frame(view, path)
                image = QImage(str(path))
                self.assertEqual(image.pixelColor(width - 1, 0).getRgb()[:3],
                                 tuple(view[0, -1, ::-1]))
        self.assertIsNone(decode_png(b"not a screenshot"))
        with self.assertRaises(ValueError):
            encode_png(np.empty((0, 3, 3), np.uint8))

    def test_hsv_bands_and_wrong_color_on_right(self):
        frame = np.zeros((20, 40, 3), dtype=np.uint8)
        frame[:, 20:] = (0, 0, 255)
        for color, bgr in (("rush", (0, 0, 255)), ("safe", (255, 0, 0)),
                           ("risk", (255, 0, 255)), ("impact", (0, 255, 255)),
                           (None, (128, 128, 128)), (None, (0, 0, 85))):
            frame[:, :20] = bgr
            self.assertEqual(self.vision.icon_color(frame, (0, 0, 40, 20)), color)
        frame[:, :10] = (0, 0, 255)
        frame[:, 10:20] = (80, 0, 255)
        # 红色两个区间各占一半，单独任一区间都不到 70%。
        self.assertEqual(self.vision.icon_color(frame, (0, 0, 40, 20)), "rush")
        self.assertIsNone(self.vision.icon_color(frame, (-1, 0, 39, 20)))
        frame[:, 10:20] = (255, 0, 0)
        self.assertIsNone(self.vision.icon_color(frame, (0, 0, 40, 20)))
        frame[:] = 0
        frame[0, :20] = (0, 0, 255)
        self.assertIsNone(self.vision.icon_color(frame, (0, 0, 40, 20)))

    def test_all_templates_and_scale_fallback(self):
        for color, original in code_templates().items():
            for size in (1, 2):
                tile = original.repeat(size, axis=0).repeat(size, axis=1)
                frame = np.pad(tile, ((8, 12), (10, 20), (0, 0)))
                match = self.vision.match_code_color(frame, (0, 0, frame.shape[1], frame.shape[0]))
                self.assertIsNotNone(match, (color, size))
                self.assertEqual(color, match[0])
        empty = np.zeros((150, 220, 3), dtype=np.uint8)
        for box in ((0, 0, 180, 140), (0, 0, 4, 6)):
            self.assertIsNone(self.vision.match_code_color(empty, box))

    def test_received_page_uses_card_position_or_center(self):
        rect = (531, 168, 748, 385)
        nodes = [{"name": "AbyssCode", "screen": rect}]
        self.assertEqual(received_region(nodes, 1280, 720), rect)
        x0, y0, x1, y1 = received_region([], 1280, 720)
        self.assertTrue(x0 <= rect[0] < rect[2] <= x1 and y0 <= rect[1] < rect[3] <= y1)
        self.assertLess((x1 - x0) * (y1 - y0), 1280 * 720 * .1)


if __name__ == "__main__":
    unittest.main()

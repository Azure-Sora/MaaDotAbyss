"""深渊代码的本机识别。直接向 Maa 提交已有帧，复用其 OpenCV 运行库。"""
from functools import cached_property, lru_cache

import numpy as np
from maa.buffer import ImageBuffer
from maa.pipeline import JColorMatch, JRecognitionType, JTemplateMatch

from .config import ASSETS
from .images import decode_png
from .maa_runtime import MaaRuntime

# OpenCV COLOR_BGR2HSV 和 TM_CCOEFF_NORMED 在 Maa 任务协议中的枚举值。
BGR_TO_HSV = 40
CCOEFF_NORMED = 5
CODE_MATCH_THRESHOLD = .75
HUES = {
    "rush": [(0, 9), (165, 179)],
    "impact": [(17, 37)],
    "safe": [(90, 125)],
    "risk": [(130, 164)],
}


@lru_cache(maxsize=1)
def code_templates():
    templates = {}
    for color in HUES:
        image = decode_png((ASSETS / "code_icons" / f"{color}.png").read_bytes())
        if image is None:
            raise RuntimeError(f"代码模板解码失败 · {color}")
        templates[color] = image
    return templates


def gray_bgr(image):
    # 保留灰度相关匹配，Maa 的 Python 图像输入固定为三通道 BGR。
    gray = np.rint(image @ np.array([.114, .587, .299], dtype=np.float32)).astype(np.uint8)
    return np.repeat(gray[:, :, None], 3, axis=2)


def received_region(nodes, width, height):
    """获得页只在单张卡片内找图标。动画中的空页没有节点，按居中卡位留出边距。"""
    for node in nodes:
        if node["name"] == "AbyssCode" and node.get("screen"):
            x0, y0, x1, y1 = node["screen"]
            if 0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height:
                return x0, y0, x1, y1
    # 1280×720 下卡片为 (531, 168) 到 (748, 385)。
    return width * .4, height * .2, width * .6, height * .57


class CodeVision:
    def __init__(self):
        self.runtime = MaaRuntime()

    def recognize(self, image, method, params):
        result = self.runtime.tasker.post_recognition(method, params, image).wait().get()
        if not result or not result.nodes or not result.nodes[0].recognition:
            raise RuntimeError(f"MaaFramework 未返回识别结果 · {method}")
        return result.nodes[0].recognition

    def count_hues(self, image, ranges):
        params = JColorMatch(lower=[[low, 96, 86] for low, _ in ranges],
                             upper=[[high, 255, 255] for _, high in ranges],
                             method=BGR_TO_HSV, connected=False)
        result = self.recognize(image, JRecognitionType.ColorMatch, params)
        # 红色分布在色环两端。Maa 按区间各给一个结果。
        return sum(item.count for item in result.filtered_results)

    def icon_color(self, frame, rect):
        """刷新版只采图标左半的高饱和像素，避开右下角菱形。"""
        x0, y0, x1, y1 = rect
        if x0 < 0 or y0 < 0 or x1 > frame.shape[1] or y1 > frame.shape[0]:
            return None
        crop = frame[y0:y1, x0:(x0 + x1) // 2]
        if not crop.size:
            return None
        total = self.count_hues(crop, [(0, 179)])
        if total < .06 * crop.shape[0] * crop.shape[1]:
            return None
        for color, ranges in HUES.items():
            if self.count_hues(crop, ranges) * 10 >= 7 * total:
                return color
        return None

    @cached_property
    def scales(self):
        """旧版和无色系文字的获得页才用模板。四组各 14 档，三张卡共享。"""
        groups = {}
        for color, template in code_templates().items():
            gray = gray_bgr(template)
            group = groups[color] = []
            for scale in range(8, 22):
                w, h = gray.shape[1] * scale // 10, gray.shape[0] * scale // 10
                name = f"{color}-{scale}.png"
                image = ImageBuffer()
                if not (image.set(gray) and image.resize(w, h)
                        and self.runtime.resource.override_image(name, image.get())):
                    raise RuntimeError(f"代码模板加载失败 · {name}")
                group.append((name, w, h, scale))
        return groups

    def match_code_color(self, frame, region):
        x0, y0, x1, y1 = map(int, region)
        crop = frame[max(0, y0):y1, max(0, x0):x1]
        h, w = crop.shape[:2]
        if min(h, w) < 30:
            return None
        image = gray_bgr(crop)
        best = None
        # 旧版选码界面常见 1.0 和 1.2 倍。仅在唯一高分命中时提前结束，
        # 低分或多色冲突时补齐余下尺度，仍取全局最高分。
        for common in (True, False):
            hits = 0
            for color, group in self.scales.items():
                names = [name for name, tw, th, scale in group
                         if tw < w and th < h and (scale in (10, 12)) == common]
                if not names:
                    continue
                params = JTemplateMatch(names, threshold=[CODE_MATCH_THRESHOLD] * len(names),
                                        method=CCOEFF_NORMED, order_by="Score")
                hit = self.recognize(image, JRecognitionType.TemplateMatch, params).best_result
                if hit:
                    hits += 1
                    if best is None or hit.score > best[1]:
                        best = color, hit.score
            if hits == 1 and best[1] >= .85:
                break
        return best

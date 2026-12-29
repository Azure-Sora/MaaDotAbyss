"""日常任务和深渊识别各自使用独立的本机 MaaFramework 实例。"""
import numpy as np
from maa.controller import CustomController
from maa.define import LoggingLevelEnum
from maa.resource import Resource
from maa.tasker import Tasker


class LocalController(CustomController):
    """不接管窗口和输入。深渊直接提交图像，日常用取帧回调划分 UI 树的识别轮次。"""

    def __init__(self):
        self.sequence = 0
        self.pixel = np.zeros((1, 1, 3), dtype=np.uint8)
        super().__init__()

    def connect(self):
        return True

    def request_uuid(self):
        return "dotabyss-ui"

    def get_features(self):
        return 0

    def screencap(self):
        # Pipeline 每轮要求非空 BGR 缓冲区。这里不让游戏额外编码、传输 PNG。
        self.sequence += 1
        return self.pixel

    def reject(self, *args):
        return False

    start_app = stop_app = click = swipe = touch_down = touch_move = touch_up = reject
    click_key = input_text = key_down = key_up = reject


class MaaRuntime:
    def __init__(self):
        Tasker.set_stdout_level(LoggingLevelEnum.Off)
        Tasker.set_save_on_error(False)
        self.controller = LocalController()
        self.resource = Resource()
        self.tasker = Tasker()
        if not (self.controller.set_screenshot_use_raw_size(True)
                and self.controller.post_connection().wait().succeeded
                and self.resource.use_cpu()
                and self.tasker.bind(self.resource, self.controller) and self.tasker.inited):
            raise RuntimeError("MaaFramework 本机控制器初始化失败")

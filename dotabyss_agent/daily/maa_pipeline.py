"""MaaFramework 用 UI 树执行日常节点。原生回调不直接发送坐标或键盘输入。"""
from pathlib import Path
from threading import Event
from time import monotonic

from maa.custom_action import CustomAction
from maa.custom_recognition import CustomRecognition

from ..maa_runtime import MaaRuntime
from .ui import DailyError, path

BUNDLE = Path(__file__).with_name("resource")


def signature(name, screen, step):
    target = screen.btn(step.target) if isinstance(step.target, str) and step.target else step.target
    return name, screen.scene, screen.modal, step, path(target) if target else ""


class BridgeUI(CustomRecognition):
    """一个取帧周期共享一棵树。DirectHit 不读桥，纯 UI 节点不请求游戏截图。"""

    def __init__(self, flow, controller):
        super().__init__()
        self.flow = flow
        self.controller = controller
        self.sequence = -1
        self.frame = self.hit = self.previous = self.error = None
        self.failed = Event()
        self.last_node = ""

    def fail(self, exc):
        # 异常不能越过 ctypes 回调边界，否则桥异常会被吞掉并继续轮询。
        self.error = exc
        self.failed.set()

    def analyze(self, context, argv):
        name = argv.node_name
        if self.error:
            return None
        try:
            if self.sequence != self.controller.sequence:
                self.sequence = self.controller.sequence
                self.previous, self.hit = self.hit, None
                self.frame = self.flow.ctx.read()
            if self.frame.busy:
                return None
            step = self.flow.match(name, self.frame)
            if step is None:
                return None
            # 候选节点必须在连续多帧保持相同。转场、被覆盖或库存变化都重新计时。
            key = signature(name, self.frame, step)
            now = monotonic()
            since = self.previous[1] if self.previous and self.previous[0] == key else now
            self.hit = key, since
            if now - since >= step.stable:
                return (0, 0, 1, 1)
        except Exception as exc:
            self.fail(exc)
        return None


class DailyAction(CustomAction):
    def __init__(self, view):
        super().__init__()
        self.view = view

    def run(self, context, argv):
        c, name = self.view, argv.node_name
        if c.error:
            return False
        try:
            # 识别和动作是两个原生回调。点击前重读，不能复用旧帧的授权。
            s = c.flow.ctx.read()
            step = None if s.busy else c.flow.match(name, s)
            if not step or not c.hit or c.hit[0] != signature(name, s, step):
                raise DailyError(f"执行 {name} 前界面已变化，已停下 · {s.describe()}")
            c.last_node = name
            c.hit = None
            c.flow.apply(name, s, step)
            return True
        except Exception as exc:
            c.fail(exc)
            return False


def execute(flow, entry):
    """每次执行独立持有原生句柄、回调和进度，停止时等到所有回调退出。"""
    ctx = flow.ctx
    ctx.check()
    runtime = MaaRuntime()
    view = BridgeUI(flow, runtime.controller)
    resource, tasker = runtime.resource, runtime.tasker
    if not (resource.register_custom_recognition("BridgeUI", view)
            and resource.register_custom_action("DailyAction", DailyAction(view))
            and resource.post_bundle(BUNDLE).wait().succeeded):
        raise DailyError("MaaFramework 日常资源加载失败")
    ctx.log(f"MaaFramework · {entry}")
    job = tasker.post_task(entry)
    if not job.job_id:
        raise DailyError(f"MaaFramework 无法启动 {entry}")
    try:
        while not job.done:
            if view.failed.wait(.04) or (ctx.stop_event and ctx.stop_event.is_set()):
                break
    finally:
        if not job.done:
            tasker.post_stop().wait()
        job.wait()
    ctx.check()
    if view.error:
        raise view.error
    if not job.succeeded:
        state = view.frame.describe() if view.frame else "无可用界面"
        raise DailyError(f"MaaFramework 等待 {view.last_node or entry} 的后续界面失败 · {state}")
    return view.last_node

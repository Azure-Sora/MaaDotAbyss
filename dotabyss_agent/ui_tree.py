"""桥返回的 UI 树。日常和深渊共享可见性与加载判断。"""
import math
import time

FORBIDDEN_BTN = ("PullOut", "Retreat")


def walk(node, anc_active=True):
    """深度遍历，yield (node, eff_active)——eff_active = 祖先链 activeSelf 全真。

    占位/隐藏节点的 button.interactable 不可信（势力任务未开放卡的
    ButtonChallenge 仍报 True），"是否真的在界面上"只能看 eff_active。
    """
    a = anc_active and bool(node.get("active", True))
    yield node, a
    for c in node.get("children", []):
        yield from walk(c, a)


def collect_buttons(tree, suffix=None, canvas=None):
    """收集 eff-active 的按钮 → [{"path","text","interactable"}]。

    text 取按钮子树里最短的可见 TMP 文本（按钮名语义在子节点，如 Button_Confirm
    下的 <出撃>）。suffix: 只保留 path 以之结尾的；canvas: 只遍历同名画布。
    """
    out = []
    for cv in tree.get("canvases", []):
        if canvas and cv.get("name") != canvas:
            continue
        for n, a in walk(cv):
            b = n.get("button")
            if not b or not a:
                continue
            p = str(b.get("path", ""))
            if suffix and not p.endswith(suffix):
                continue
            if any(k in p for k in FORBIDDEN_BTN):
                continue
            texts = []
            for m, ma in walk(n):
                if not ma:
                    continue
                t = m.get("text")
                if t and len(str(t)) < 30:
                    texts.append(str(t))
            out.append({
                "path": p,
                "interactable": bool(b.get("interactable")),
                "text": min(texts, key=len) if texts else "",
            })
    return out


def observe_buttons(device, max_rows: int = 40) -> tuple[str, list[str], int]:
    """卡房时仅发送当前可见的按钮路径和短文本。"""
    tree = device.ui_tree(max_nodes=30000)
    buttons = collect_buttons(tree)
    rows = [f"{'✓' if b['interactable'] else '✗'} {b['path']}｜{b['text']}"
            for b in buttons[:max_rows]]
    return str(tree.get("scene", "")), rows, len(buttons)


def loading(tree) -> bool:
    """转场空闲时通常只有两个节点。场景名可能在前景遮罩消失前变化。"""
    for c in tree.get("canvases", ()):
        if c.get("name") == "Transition" and sum(visible for _, visible in walk(c)) > 5:
            return True
        if c.get("name") == "Front" and any(visible and n.get("name") == "Loading(Clone)"
                                            for n, visible in walk(c)):
            return True
    return False


def wait_transition_done(device, timeout: float = 15.0, poll: float = 0.25,
                         initial: float = 1.5, quiet: float = 0.5) -> bool:
    """观察一次可能延迟启动的转场，直到连续空闲后才放行下一次点击。

    旧版只在固定睡 0.5s 后查一次：Transition 若在 0.5s 之后才激活，就会被当成
    “没有转场”立即放行。这里即使暂时未看到 busy，也会覆盖完整启动宽限期；一旦
    看到 busy，则必须再取得连续 ``quiet`` 秒空闲。按轮询次数实现，假设备把 sleep
    替换为空操作时测试也不会忙等真实时钟。
    """
    poll = max(0.05, float(poll))
    max_polls = max(1, math.ceil(max(0.0, float(timeout)) / poll))
    grace_polls = max(0, math.ceil(max(0.0, float(initial)) / poll))
    quiet_polls = max(1, math.ceil(max(0.0, float(quiet)) / poll))
    busy_seen = False
    idle_streak = 0
    for sample in range(1, max_polls + 1):
        if loading(device.ui_tree(canvas="Transition", max_nodes=300)):
            busy_seen = True
            idle_streak = 0
        else:
            idle_streak += 1
            grace_done = busy_seen or sample >= grace_polls
            if grace_done and idle_streak >= quiet_polls:
                return True
        if sample < max_polls:
            time.sleep(poll)
    return False

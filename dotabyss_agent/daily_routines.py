"""领取类日常的无模型快路径。

固定且可验证的点击不进入 agent 循环；只有入口不对、桥不可用或出现未知页面时，
runner 才降级给 LLM。
"""
import re
import time

import cv2

from .config import TASKS_DIR
from .flow import anchor_visible
from .macros import (
    TransitionTimeout, FOOTER_CHEST, HEADER_BACK, MISSION_OPEN, PRESENT_OPEN,
    back_home, click_path, collect_buttons,
    collect_texts, close_front_popup, find_btn, front_popup_buttons,
    popup_cancel_consume, scene, settle_step, transition_busy,
    wait_transition_done,
)

HOME_ANCHOR = TASKS_DIR / "flows" / "anchors" / "common" / "home_btn.png"
HOME_ANCHOR_IMAGE = cv2.imread(str(HOME_ANCHOR), cv2.IMREAD_COLOR)
IDLE_CHEST = (1140, 645)
NETWORK_ERROR_RE = re.compile(r"403|通信エラー|ネットワークエラー", re.I)


def _home_visible(frame) -> bool:
    return HOME_ANCHOR_IMAGE is not None and anchor_visible(frame, HOME_ANCHOR_IMAGE, 0.85)


def _emit(frame_cb, frame) -> None:
    if frame_cb is not None:
        try:
            frame_cb(frame)
        except Exception:
            pass


def claim_idle_reward(device, log=print, stop_event=None, frame_cb=None,
                      timeout: float = 30.0) -> dict:
    """主页点宝箱 → 跳探索报酬 → 可选自动分解两弹窗 → 回主页。"""
    t0 = time.time()
    actions = 0
    try:
        frame = device.screenshot()
        _emit(frame_cb, frame)
        current_scene = scene(device) if hasattr(device, "ui_tree") else "Home"
        if current_scene != "Home" or not _home_visible(frame):
            return {"status": "wrong_scene", "actions": actions,
                    "detail": f"不在 Home 主页面（scene={current_scene or '?'}），请先返回主页"}

        pre = frame
        # 实测路径直触 onClick（2026-09-06）；固定坐标仅兜底
        if not click_path(device, FOOTER_CHEST) and not device.tap(*IDLE_CHEST):
            return {"status": "partial", "actions": actions,
                    "detail": "挂机宝箱点击未命中"}
        actions += 1
        if not wait_transition_done(device):
            return {"status": "blocked", "actions": actions,
                    "detail": "点击挂机宝箱后 Transition 未结束"}
        frame = device.wait_settled(pre, max_wait=5.0)
        _emit(frame_cb, frame)

        # 没有可领内容时点击可能不换页；固定动作已经完成，不再重复点宝箱。
        if _home_visible(frame) and device.diff_ratio(pre, frame) < 0.02:
            return {"status": "done", "actions": actions,
                    "detail": "宝箱无新结算画面（无需领取或刚领过）"}

        skips = 0
        while time.time() - t0 < timeout:
            if stop_event is not None and stop_event.is_set():
                return {"status": "partial", "actions": actions, "detail": "用户停止"}
            if transition_busy(device) and not wait_transition_done(device, initial=0.0):
                return {"status": "blocked", "actions": actions,
                        "detail": "领取过程中 Transition 持续未结束"}

            if hasattr(device, "ui_tree"):
                front = device.ui_tree(canvas="Front", max_nodes=2000)
                blob = "\n".join(text for _, text in collect_texts(front, canvas="Front"))
                if NETWORK_ERROR_RE.search(blob):
                    return {"status": "blocked", "actions": actions,
                            "detail": "领取过程中出现网络/403错误"}
                cancel = popup_cancel_consume(front)
                if cancel:
                    click_path(device, cancel)
                    actions += 1
                    return {"status": "partial", "actions": actions,
                            "detail": "出现消费确认，已拒绝并停止快跑"}
                act = settle_step(front)
                if act:  # 装备满：分解する；随后分解报酬 Popup_Close
                    click_path(device, act)
                    actions += 1
                    log(f"[idle-fast] 清理结算弹窗: {act.split('/')[-1]}")
                    continue

            frame = device.screenshot()
            _emit(frame_cb, frame)
            current_scene = scene(device) if hasattr(device, "ui_tree") else "Home"
            if current_scene == "Home" and _home_visible(frame):
                return {"status": "done", "actions": actions,
                        "detail": f"已领取并回到主页（跳页 {skips} 次）"}

            if skips >= 3:
                return {"status": "partial", "actions": actions,
                        "detail": "连续 3 次跳页仍未回主页"}
            pre = frame
            try:
                device.skip_page()
            except Exception as exc:
                return {"status": "partial", "actions": actions,
                        "detail": f"探索报酬跳页失败: {exc.__class__.__name__}: {exc}"}
            skips += 1
            actions += 1
            if not wait_transition_done(device):
                return {"status": "blocked", "actions": actions,
                        "detail": "探索报酬跳页后 Transition 未结束"}
            device.wait_settled(pre, max_wait=4.0)

        return {"status": "partial", "actions": actions, "detail": "领取快跑总超时"}
    except TransitionTimeout as exc:
        return {"status": "blocked", "actions": actions, "detail": str(exc)}
    except Exception as exc:
        return {"status": "partial", "actions": actions,
                "detail": f"{exc.__class__.__name__}: {exc}"}


def _ensure_home(device, actions: int) -> dict | None:
    """领取类任务入口：不在主页先程序化回去；回不去才 wrong_scene。"""
    if scene(device) != "Home" and not back_home(device):
        return {"status": "wrong_scene", "actions": actions,
                "detail": "无法导航回主页（当前场景未知），请 LLM 接管"}
    return None


def claim_gifts(device, log=print, stop_event=None, frame_cb=None,
                timeout: float = 90.0) -> dict:
    """主页礼物盒：一键领取 → 确认 OK → 关弹窗回主页。

    主页 Button_PresentBox 的按钮文本就是未领数（无红点时无数字）。
    """
    t0 = time.time()
    actions = 0
    try:
        gate = _ensure_home(device, actions)
        if gate:
            return gate
        frame = device.screenshot()
        _emit(frame_cb, frame)
        if not _home_visible(frame):
            return {"status": "wrong_scene", "actions": actions,
                    "detail": "不在 Home 主页面，请先返回主页"}

        tree = device.ui_tree(max_nodes=30000)
        present = next((b for b in collect_buttons(tree)
                        if b["path"] == PRESENT_OPEN), None)
        if present is None:
            return {"status": "partial", "actions": actions,
                    "detail": "主页找不到礼物按钮"}
        if not re.search(r"\d+", present["text"] or ""):
            return {"status": "done", "actions": actions,
                    "detail": "礼物按钮无红点数字（无可领礼物）"}

        if not click_path(device, PRESENT_OPEN):
            return {"status": "partial", "actions": actions,
                    "detail": "点礼物按钮未命中"}
        actions += 1
        claims = 0
        while time.time() - t0 < timeout:
            if stop_event is not None and stop_event.is_set():
                return {"status": "partial", "actions": actions, "detail": "用户停止"}
            tree = device.ui_tree(max_nodes=30000)
            blob = "\n".join(t for _, t in collect_texts(tree, canvas="Front"))
            if NETWORK_ERROR_RE.search(blob):
                return {"status": "blocked", "actions": actions,
                        "detail": "领取礼物时出现网络/403错误"}
            cancel = popup_cancel_consume(tree)
            if cancel:
                click_path(device, cancel)
                actions += 1
                return {"status": "partial", "actions": actions,
                        "detail": "礼物领取出现消费确认，已拒绝并停止"}
            btns = front_popup_buttons(device)
            bulk = find_btn(btns, name_suffix="Popup_PresentBox(Clone)/"
                                             "Box/Contents/Popup_ButtonSet2/Button_Confirm")
            if bulk and bulk["interactable"]:
                if not click_path(device, bulk["path"]):
                    return {"status": "partial", "actions": actions,
                            "detail": "点一括受け取り未命中"}
                actions += 1
                claims += 1
                time.sleep(1.0)
                continue
            # 领取后弹 Popup_Confirm_Received（OK）→ 灰掉的一括按钮 → 关盒
            if close_front_popup(device):
                actions += 1
                time.sleep(1.0)
                if scene(device) == "Home":
                    break
                continue
            if bulk is not None:   # 还在但灰了 → 领取完毕
                break
            return {"status": "partial", "actions": actions,
                    "detail": "礼物盒弹窗状态未知（无按钮可点）"}
        else:
            return {"status": "partial", "actions": actions, "detail": "领礼物总超时"}
        return {"status": "done", "actions": actions,
                "detail": f"礼物一键领取完成（{claims} 轮），已回主页"}
    except TransitionTimeout as exc:
        return {"status": "blocked", "actions": actions, "detail": str(exc)}
    except Exception as exc:
        return {"status": "partial", "actions": actions,
                "detail": f"{exc.__class__.__name__}: {exc}"}


def claim_missions(device, log=print, stop_event=None, frame_cb=None,
                   timeout: float = 120.0) -> dict:
    """任务页：反复 一括受け取り→确认弹窗（含升级浮层）→ 按钮灰掉为止。

    升级浮层是 PlayerLvUp*(Clone)/Box/Parent/FullScreenCloseButton 型，
    走 close_front_popup 的 FullScreenCloseButton 分支即可（2026-09-06 实测）。
    """
    t0 = time.time()
    actions = 0
    try:
        gate = _ensure_home(device, actions)
        if gate:
            return gate
        frame = device.screenshot()
        _emit(frame_cb, frame)
        if not _home_visible(frame):
            return {"status": "wrong_scene", "actions": actions,
                    "detail": "不在 Home 主页面，请先返回主页"}
        if not click_path(device, MISSION_OPEN):
            return {"status": "partial", "actions": actions,
                    "detail": "点任务按钮未命中"}
        actions += 1
        claims = 0
        while time.time() - t0 < timeout:
            if stop_event is not None and stop_event.is_set():
                return {"status": "partial", "actions": actions, "detail": "用户停止"}
            tree = device.ui_tree(max_nodes=30000)
            blob = "\n".join(t for _, t in collect_texts(tree, canvas="Front"))
            if NETWORK_ERROR_RE.search(blob):
                return {"status": "blocked", "actions": actions,
                        "detail": "领任务奖励时出现网络/403错误"}
            cancel = popup_cancel_consume(tree)
            if cancel:
                click_path(device, cancel)
                actions += 1
                return {"status": "partial", "actions": actions,
                        "detail": "任务领取出现消费确认，已拒绝并停止"}
            # 结果/升级浮层优先（盖住列表时 BulkReceive 仍 interactable 会穿透）
            if close_front_popup(device, timeout=2.0):
                actions += 1
                time.sleep(1.0)
                continue
            bulk = find_btn(collect_buttons(tree, canvas="UICanvas"),
                            name_suffix="Mission/Right/Anim/Button_BulkReceive")
            if bulk is None:
                return {"status": "partial", "actions": actions,
                        "detail": "任务浮层里找不到一键领取按钮"}
            if not bulk["interactable"]:
                break   # 灰掉 = 全部领完
            if not click_path(device, bulk["path"]):
                return {"status": "partial", "actions": actions,
                        "detail": "点一括受け取り未命中"}
            actions += 1
            claims += 1
            time.sleep(1.5)
        else:
            return {"status": "partial", "actions": actions, "detail": "领任务奖励总超时"}
        # 收尾：关任务浮层回主页（Button_Back；失败再试 Footer 主页）
        if not click_path(device, HEADER_BACK) :
            back_home(device)
        actions += 1
        if scene(device) != "Home" or front_popup_buttons(device):
            back_home(device)
        frame = device.screenshot()
        _emit(frame_cb, frame)
        if not _home_visible(frame):
            return {"status": "partial", "actions": actions,
                    "detail": f"领取完成（{claims} 轮）但未确认回到主页"}
        return {"status": "done", "actions": actions, "claims": claims,
                "detail": f"任务奖励一键领取完成（{claims} 轮），已回主页"}
    except TransitionTimeout as exc:
        return {"status": "blocked", "actions": actions, "detail": str(exc)}
    except Exception as exc:
        return {"status": "partial", "actions": actions,
                "detail": f"{exc.__class__.__name__}: {exc}"}

"""清日常的固定清单和执行入口。GUI、CLI 和本机控制接口共用。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .abyss_battle import BattleError, BattleStrategy
from .daily import expedition, forces, intercept, navigation, rewards, shop, tavern
from .daily.ui import DailyError, Session, Stopped
from .device_bridge import BridgeDevice, BridgeError
from .execution import safe_callback


@dataclass(frozen=True)
class Task:
    id: str
    name: str
    note: str
    run: Callable[[Session], str]


TASKS = (
    Task("claim_idle_reward", "挂机奖励", "查看并收取挂机宝箱", rewards.idle),
    Task("claim_gifts", "礼物箱", "领取有期限和无期限礼物", rewards.gifts),
    Task("adventure_forces", "势力任务", "推进新关，战败或全通后扫荡", forces.run),
    Task("adventure_intercept", "迎击战", "普通委托实战一场，其余优先扫荡", intercept.run),
    Task("expedition", "探索队", "浏览全部任务，三份奖励优先，可跳过就跳过", expedition.run),
    Task("daily_pack", "每日免费礼包", "核对商品名与 DMM 0 点后领取", shop.run),
    Task("tavern", "酒馆营业", "只打免费一局，全体 5% 牌优先，凑九间 Great", tavern.run),
    Task("claim_missions", "任务奖励", "最后一键领取，直到没有可领奖励", rewards.missions),
)
ALIASES = {"claim_gifts_new": "claim_gifts"}
RESERVED = frozenset(t.id for t in TASKS) | ALIASES.keys()


def load_tasks():
    return [{"id": t.id, "name": t.name, "note": t.note} for t in TASKS]


def select(task_ids):
    """拒绝未知任务，统一旧礼物 ID、去重，并始终按清单顺序执行。"""
    if not task_ids or isinstance(task_ids, str) or not all(isinstance(i, str) for i in task_ids):
        raise ValueError("请选择日常任务")
    unknown = set(task_ids) - RESERVED
    if unknown:
        raise ValueError("未知日常任务 " + "、".join(sorted(unknown)))
    ids = {ALIASES.get(key, key) for key in task_ids}
    return [t for t in TASKS if t.id in ids]


def run_selected(task_ids, *, strategy=BattleStrategy.COLLAPSE, log=print, stop_event=None,
                 event_cb=None, frame_cb=None, _device=None):
    tasks = select(task_ids)
    ctx = Session(_device, log, stop_event, BattleStrategy(strategy))
    results = []
    for i, task in enumerate(tasks):
        before = ctx.steps
        log(f"[{i+1}/{len(tasks)}] {task.name}")
        safe_callback(event_cb, {"type": "start", "task": task.id}, log=log, label="日常进度")
        try:
            ctx.check()
            if ctx.device is None:
                ctx.device = BridgeDevice()
            detail = task.run(ctx)
            ctx.check()
            # 势力与迎击共用冒险入口，可直接返回上一级，省去两次场景加载。
            if not (task.id == "adventure_forces" and i + 1 < len(tasks)
                    and tasks[i + 1].id == "adventure_intercept"):
                navigation.home(ctx)
            status = "done"
        except Stopped as exc:
            status, detail = "incomplete", str(exc)
        except (BridgeError, DailyError, BattleError) as exc:
            status, detail = "blocked", str(exc)
        except Exception as exc:
            status, detail = "error", f"{type(exc).__name__} · {exc}"
        result = dict(task=task.id, status=status, steps=ctx.steps-before, detail=detail)
        results.append(result)
        log(f"[{task.name}] {detail}")
        safe_callback(event_cb, {"type": "result", **result}, log=log, label="日常结果")
        if frame_cb and ctx.device is not None and status == "done":
            try:
                frame_cb(ctx.device.screenshot())
            except Exception as exc:
                log(f"预览不可用 · {exc}")
        if status != "done":
            break
    return results

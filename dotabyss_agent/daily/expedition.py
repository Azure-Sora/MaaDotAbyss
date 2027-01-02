"""探索任务。横向虚拟列表只加载视口附近的卡片，所有卡共享当天的免费次数。"""
from __future__ import annotations

from dataclasses import dataclass
import re

from ..device_bridge import BridgeError
from .ui import DailyError, Screen, Session, center, children, count, enabled, find, text, texts

LIST = "RootUI/UIGroup/EncounterQuest"
DETAIL = "Popup_QuestDetail_Exploration"


@dataclass(frozen=True)
class Quest:
    title: str
    amount: int
    skip: bool
    left: int
    offset: int  # 内容坐标。列表中同名、同奖励的任务也可能是不同卡片。

    def priority(self):
        # 同档先解锁首次通关，其余维持游戏的到期顺序。
        return -self.amount, self.skip, self.offset


def read_quest(cell, origin):
    root = find(cell, "EncounterQuestList")
    title = text(find(root, "QuestName/TextTitle"))
    start = find(root, "Button_Challenge")
    parts = find(start, "RootUI/Parts")
    left = count("".join(texts(find(parts, "Label"))))
    # 只认右上角通关奖励，下面的三件装备是掉落预览。
    amount = [int(m[1]) for v in texts(find(root, "Rewards"))
              if (m := re.fullmatch(r"[×xX]\s*(\d+)", v))]
    if not title or left is None or not start.get("screen") or len(amount) != 1:
        raise DailyError("探索任务卡片信息不全，未出击")
    if amount[0] not in (2, 3):
        raise DailyError(f"未知的探索奖励数量 {amount[0]}")
    return Quest(title, amount[0], bool(find(parts, "SkipBadge")), left,
                 center(start)[0] - origin), start


def list_open(s):
    return s.scene == "IdleExploration" and not s.popup and bool(find(s.ui, LIST))


def container(s):
    return find(s.ui, LIST + "/Box/ScrollerH/Container")


def bounds(s):
    outer = find(s.ui, LIST + "/Box/ScrollerH")["screen"]
    inner = container(s)["screen"]
    return outer[0] - inner[0], inner[2] - outer[2]


def cards(s):
    box = container(s)
    return [read_quest(cell, box["screen"][0]) for cell in children(box)
            if cell["name"] == "CellView(Clone)"]


def slide(ctx, s, dx):
    # 从卡片的插图开始拖动，避开出击按钮和道具图标。
    x = 1060 if dx > 0 else 220
    before = bounds(s)[0]
    for attempt in range(4):
        try:
            ctx.drag((x, 294), (x - dx, 294), "浏览探索任务")
            break
        except BridgeError as exc:
            # 列表入场动画期间挡板仍可拦住拖拽。仅重试桥明确未派发的手势。
            if "RaycastMask" not in str(exc) or "无拖拽处理器" not in str(exc) or attempt == 3:
                raise
            ctx.wait(lambda v: list_open(v) and container(v).get("screen")
                     and bounds(v)[0] == before, "列表解除遮挡", stable=.25)
    return ctx.wait(lambda t: list_open(t) and container(t).get("screen")
                    and abs(bounds(t)[0] - before) >= min(abs(dx) // 2, 100),
                    "列表滚动", timeout=7, stable=.18)


def scan(ctx: Session, s: Screen, expected=None):
    """从最左端扫到最右端，按列表内的位置合并重叠页，重读目标卡后再点击。"""
    seen = []
    for _ in range(32):
        left, right = bounds(s)
        if not seen and left > 4:
            s = slide(ctx, s, -min(left, 820))
            continue
        page = cards(s)
        if not page:
            raise DailyError("未读到探索任务卡片")
        for q, _ in page:
            same = next((old for old in seen if abs(q.offset - old.offset) < 100), None)
            if same is None:
                seen.append(q)
            elif (same.title, same.amount, same.skip) != (q.title, q.amount, q.skip):
                raise DailyError("浏览期间探索列表发生变化，请重新运行")
        if right <= 4:
            break
        s = slide(ctx, s, min(right, 820))
    else:
        raise DailyError("未能浏览到探索列表边界")
    if expected is not None and len(seen) != expected:
        raise DailyError(f"探索任务共 {expected} 项，只读到 {len(seen)} 项，未出击")
    if len({q.left for q in seen}) != 1:
        raise DailyError("免费次数不一致，未出击")
    target = min(seen, key=Quest.priority)
    ctx.log(f"扫描 {len(seen)} 项，三份奖励 {sum(q.amount == 3 for q in seen)} 项，"
            f"需出击 {sum(not q.skip for q in seen)} 项，免费次数 {target.left}")
    return s, target


def open_quest(ctx, s, target):
    for _ in range(32):
        left, right = bounds(s)
        # 可回收单元格在滑动后有少量位置偏差，使用当前位置重新定位。
        for q, start in cards(s):
            if abs(q.offset - target.offset) >= 100:
                continue
            if (q.title, q.amount, q.skip, q.left) != (
                    target.title, target.amount, target.skip, target.left):
                raise DailyError("探索任务已刷新，未出击")
            x = center(start)[0]
            if 100 <= x <= 1180:
                if not enabled(start) or q.left <= 0:
                    raise DailyError("当前探索任务不可挑战")
                ctx.click(s, start, f"选择 {q.title} ×{q.amount}", ray=True)
                detail = ctx.wait(lambda t: t.popup and (t.modal != DETAIL or
                                  t.btn("Popup_ButtonSet3/Button_Confirm")), "探索任务详情", stable=.3)
                if detail.modal != DETAIL:
                    raise DailyError(f"探索详情异常，未确认 {detail.describe()}")
                title = text(find(detail.popup, "Box/Contents/L/StageInfo/TitleArea/TextTitle"))
                if title != q.title:
                    raise DailyError(f"任务名称已变化，预期 {q.title}，实际 {title}")
                if q.skip and not detail.btn("Popup_ButtonSet3/Button_Skip"):
                    raise DailyError("卡片提示可跳过，但详情未显示扫荡按钮，已停止")
                return detail
        dx = max(-min(820, left), min(target.offset - left - 640, right, 820))
        if abs(dx) < 5:
            break
        s = slide(ctx, s, dx)
    raise DailyError("无法重新定位探索任务，未出击")

ENTRY = "Top/Right/Button_EncountQuest"


def ready(s):
    return (s.scene == "IdleExploration" and not s.popup and
            (list_open(s) or s.btn(ENTRY) or find(s.ui, "RootUI/UIGroup/" + ENTRY + "/RootUI/Parts/Off")))


def _open_list(ctx, s):
    if not list_open(s):
        ctx.click(s, ENTRY, "打开探索任务")
    return ctx.wait(lambda t: list_open(t) and container(t).get("screen"),
                    "探索任务列表", stable=.5)


def run(ctx: Session):
    from .combat import QUEST_SKIP, SKIP_REWARDS, close_skip_reward, collect_skip, fight, pending_skip
    from .navigation import EXPEDITION, home

    s = ctx.task_screen()
    previous = None
    if s.scene != "IdleExploration":
        ctx.click(home(ctx), EXPEDITION, "进入探索队")
    if s.scene == "IdleExploration" and s.modal == SKIP_REWARDS:
        confirm = pending_skip(s, DETAIL, QUEST_SKIP)
        previous = count("".join(texts(find(confirm, "Box/Contents/Charenge"))))
        if not previous:
            raise DailyError("无法核对上次探索扫荡的免费次数，已停下")
        ctx.log("接续已扫荡的探索任务")
        s = close_skip_reward(ctx, "IdleExploration", ready)
    else:
        s = ctx.wait(ready, "探索队", stable=.25)
    skipped = fought = advanced = 0
    for _ in range(16):
        entry = find(s.ui, "RootUI/UIGroup/" + ENTRY)
        total = text(find(entry, "RootUI/Parts/On/Value"))
        expected = int(total) if total.isdecimal() else None
        if expected == 0 or find(entry, "RootUI/Parts/Off"):
            break
        s = _open_list(ctx, s)
        if not cards(s):
            raise DailyError("探索列表没有加载出卡片，未确认完成")
        left = cards(s)[0][0].left
        if previous is not None and left != previous - 1:
            raise DailyError(f"探索免费次数未按预期减少 {previous} → {left}")
        if left == 0:
            break
        s, chosen = scan(ctx, s, expected)
        detail = open_quest(ctx, s, chosen)
        reward = texts(find(detail.popup, "Box/Contents/R/QuestReward/Rewards"))
        if f"×{chosen.amount}" not in reward or chosen.left != left:
            raise DailyError("探索奖励或免费次数已变化，未出击")
        if detail.btn("Popup_ButtonSet3/Button_Skip"):
            ctx.click(detail, "Popup_ButtonSet3/Button_Skip", "跳过已通关任务")
            confirm = ctx.wait(lambda t: t.modal and t.modal != DETAIL, "扫荡确认")
            s = collect_skip(ctx, confirm, left)
            skipped += 1
        else:
            ctx.click(detail, "Popup_ButtonSet3/Button_Confirm", "未开放扫荡，首次出击")
            if not fight(ctx, "expedition"):
                raise DailyError("探索挑战失败，停止重复出击")
            fought += 1
            s = ctx.wait(ready, "返回探索队", stable=.25)
        previous = left
        advanced += int(chosen.amount == 3)
    else:
        raise DailyError("探索次数异常")
    return f"探索出击 {fought} 次，扫荡 {skipped} 次，完成高级任务 {advanced} 项"

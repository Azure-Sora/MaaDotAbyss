"""两个深渊入口共用桥和执行器。版本由入口决定，整局不会按楼层猜测或切换。"""
from enum import Enum

from . import abyss_classic_plan, abyss_plan

Ledger = abyss_plan.AbyssLedger | abyss_classic_plan.AbyssLedger


class AbyssMode(str, Enum):
    REFRESH = "refresh"
    CLASSIC = "classic"

    @property
    def label(self):
        return "旧版深渊" if self is self.CLASSIC else "刷新版深渊"

    @property
    def task_id(self):
        return "abyss_classic" if self is self.CLASSIC else "abyss"

    @property
    def top(self):
        return "Scene_NetherTop" if self is self.CLASSIC else "Scene_NetherTop2"

    @property
    def planner(self):
        return abyss_classic_plan if self is self.CLASSIC else abyss_plan

    @property
    def max_floor(self):
        return abyss_classic_plan.MAX_TARGET if self is self.CLASSIC else abyss_plan.FINAL_FLOOR

    def validate(self, start_floor: int, target: int) -> None:
        """在任何游戏操作前校验同一组参数。"""
        if self is self.REFRESH:
            if start_floor != 1 or target not in (10, 20, 30):
                raise ValueError("刷新版从 1 层开始，目标可选 10、20、30 层")
        elif start_floor not in self.planner.CHECKPOINTS or not start_floor <= target <= self.max_floor:
            raise ValueError("旧版请选择起点或 10 至 100 层的整十检查点，目标不能低于起始层或高于 200 层")

    def return_floor(self, target: int) -> int:
        """旧版可填非整十目标，归还点位于下一次续行。"""
        return min(self.max_floor, ((target + 9) // 10) * 10 if self is self.CLASSIC else target)

    @classmethod
    def for_ledger(cls, led: Ledger):
        if isinstance(led, abyss_classic_plan.AbyssLedger):
            return cls.CLASSIC
        if isinstance(led, abyss_plan.AbyssLedger):
            return cls.REFRESH
        raise TypeError("未知的深渊账本")

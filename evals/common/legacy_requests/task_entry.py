"""`PlanEntry`：episode 计划表的一行——一个拆出来的目标与它在本局内的状态。

**目标只派一次**：失败后不重开，要重做就重拆（新条目、新 `goal_id`）。`goal_id` 由
harness 转为执行标识，与 TaskOutput 和 TaskMemory 对齐。多一列 `round`：第几版拆解，
让 decomposer 看得出"第 1 版剩下的条目是因为哪个失败被弃的"。

**表为准**：`status` 是最终定案（含人审推翻），TaskMemory 的章保留机器判定。
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from pokemon_agent.brain.interface import Goal
from pokemon_agent.schemas.harness.domain.entry_status import EntryStatus


class PlanEntry(BaseModel):
    """计划表的一行。"""

    goal: Goal = Field(description="目标本体（`goal_id` 由 harness 编：`{goal_id}-t{n}`）")
    status: EntryStatus = Field(
        default=EntryStatus.PENDING,
        description="本局内的状态。**至多一条 `RUNNING`**（episode.act 盖、review_and_judge 定案）",
    )
    note: str = Field(default="", description="放弃或人审推翻的理由")
    overturned: bool = Field(
        default=False, description="这条定案是人审推翻来的（与 TaskMemory 里的机器判定相反）"
    )
    round: int = Field(ge=1, description="第几版拆解产出的（从 1 起）")


__all__ = ["PlanEntry"]

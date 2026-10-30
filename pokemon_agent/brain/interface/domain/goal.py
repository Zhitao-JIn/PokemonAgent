"""大脑使用的唯一目标契约。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class Goal(BaseModel):
    """描述一个目标、其成功判据与所在层建议预算。"""

    goal_id: str = Field(default="", description="目标标识")
    goal: str = Field(min_length=1, description="想达成什么，一句话")
    success_criteria: str = Field(
        min_length=1, description="画面上出现什么才算达成。**要能只看一帧就判断**"
    )
    max_steps: int = Field(
        default=0,
        description=(
            "建议预算，单位随所在层：episode 目标是 task 数，task 目标是键数；0 表示未指定"
        ),
    )

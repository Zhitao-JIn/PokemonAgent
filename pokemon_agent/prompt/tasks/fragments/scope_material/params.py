"""判定与总结共用的本层材料；层与素材一次给齐四块正文。"""

from typing import Literal

from pydantic import BaseModel, Field

from ....records import (
    ActRecord,
    BackgroundRecord,
    EpisodeRecord,
    GoalDefinition,
    TaskRecord,
)


class ScopeMaterialParams(BaseModel):
    """层决定历史读哪一份记忆；目标、知识、三层背景按实际素材渲染。"""

    layer: Literal["task", "episode", "run"]
    goal: GoalDefinition
    knowledge: str = ""
    act_memories: list[ActRecord] = Field(default_factory=list)
    task_memories: list[TaskRecord] = Field(default_factory=list)
    episode_memories: list[EpisodeRecord] = Field(default_factory=list)
    task_background: list[BackgroundRecord] = Field(default_factory=list)
    episode_background: list[BackgroundRecord] = Field(default_factory=list)
    run_background: list[BackgroundRecord] = Field(default_factory=list)

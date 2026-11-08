"""`FromHarnessToBrainToolJudgeReq`：harness → `BrainTool` 的判定请求。

**只装素材**（目标、历史、截图）——`BrainTool` 自己拼 prompt（`prompts.judge_success`
的 `build_prompt()`）、自己渲染 `history` 文本，再交给大脑。harness 不碰 prompt
（0913 定案："拼 prompt"与"问模型"都在 tool 一处的入口上，不分散两个地方）。
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, Field, SerializerFunctionWrapHandler, model_serializer

from pokemon_agent.brain.interface import Decomposition, Goal, RunPlan
from pokemon_agent.schemas.harness.domain.plan_entry import PlanEntry
from pokemon_agent.schemas.harness.domain.ram_observation import RamObservation
from pokemon_agent.schemas.memory import (
    ActMemory,
    EpisodeMemory,
    MemoryTreeNode,
    TaskMemory,
)
from pokemon_agent.world import FrameObservation


class FromHarnessToBrainToolJudgeReq(BaseModel):
    """harness 侧组装、交给 `BrainTool` 的判定请求。

    layer：判定发生在哪一层（`task` / `episode` / `run`）。**由发起的节点写死，不从素材
        推断**——prompt 的规则块与材料顺序按层固定（同一层的 summarize 用同一个值拼
        共享前缀），猜错这一位就等于让两条链路的前缀错位。
    goal：要判的目标。
    history：本 task 全部动作记忆（prompt 渲 `$history` 时与决策记忆同一渲染
        滤掉——判定看"发生了什么"，不看决策者的主张）。**要带的截图也由
        `BrainTool.judge()` 从这同一批 history 取**（`dedup_snapshots()`，
        0915 130 收权）——信封不另开 images 通道。
    goal_table：judge 不以此表作为验收判据，也不将其渲染进提示词。
    task_memories：episode 层判定的素材（本局已跑 task 的记忆）；task 层留空。
    task_table：judge 不以此表作为验收判据，也不将其渲染进提示词。
    episode_memories：L0 详情，本 run 全部局，与 plan·L1 的 episode_memories 共用；下两层留空。
    run_background：L0 背景，过往 run 的部分展开树，不含本 run。
    task_background：本 episode 内更早 task 的部分展开树，不含本 task，只有 task 层填写。
    episode_background：本 run 内更早 episode 的部分展开树，不含本局。
    observation：episode / run 层当前画面；task 层留空。
    ram_observations：仅 run 层填写，同执行线最近至多五次已落盘 RAM 读数；不补造历史。
    knowledge：三层各自检索到的领域知识。
    allow_interrupt：只有 task 层置真——prompt 多一段「是不是被打断了」的判法，
        判定员多回答一个 `interrupted`。另两层不问，结果里 `interrupted` 恒为假。


    **`prompt` 不是本模型的字段**（0913 删）：它是 `BrainTool.judge()` 入口处
    调 `build_prompt(req)` 的产物，只活在那一次调用的局部——shell 与"问模型"
    共享同一个 req 这个中间态不再外露。
    **`images` 同样不是本模型的字段**（0915 130 删）：拼图与拼 prompt 同在
    tool 入口，harness 只装素材。
    """

    layer: Literal["task", "episode", "run"]
    goal_table: Sequence[PlanEntry] = ()
    latest_planning: RunPlan | Decomposition | None = None
    planning_round: int = 0
    trigger: str = "normal"
    goal: Goal
    act_memories: Sequence[ActMemory] = ()
    task_memories: Sequence[TaskMemory] = ()
    task_table: Sequence[PlanEntry] = ()
    episode_memories: Sequence[EpisodeMemory] = ()
    task_background: Sequence[MemoryTreeNode] = ()
    episode_background: Sequence[MemoryTreeNode] = ()
    run_background: Sequence[MemoryTreeNode] = ()
    observation: FrameObservation | None = None
    knowledge: str = ""
    allow_interrupt: bool = False

    ram_observations: list[RamObservation] = Field(default_factory=list, max_length=5)

    @model_serializer(mode="wrap")
    def serialize_incremental(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        """历史对象事件保留原信封形状；RAM 空窗口统一输出空列表。"""
        data = handler(self)
        return data

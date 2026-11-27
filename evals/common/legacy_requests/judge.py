"""`FromHarnessToBrainToolJudgeReq`：harness → `BrainTool` 的判定请求。

**只装素材**（目标、历史、截图）——`BrainTool` 自己拼 prompt（`prompts.judge_success`
的 `build_prompt()`）、自己渲染 `history` 文本，再交给大脑。harness 不碰 prompt
（0913 定案："拼 prompt"与"问模型"都在 tool 一处的入口上，不分散两个地方）。
"""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel

from pokemon_agent.brain.interface import Goal
from pokemon_agent.schemas.harness.domain import PlanEntry
from pokemon_agent.schemas.memory import ActMemory, EpisodeMemory
from pokemon_agent.world import FrameObservation

from .memory_tree import MemoryTreeNode
from .task_memory import TaskMemory


class FromHarnessToBrainToolJudgeReq(BaseModel):
    """harness 侧组装、交给 `BrainTool` 的判定请求。

    goal：要判的目标。
    act_memories：本 task 全部动作记忆（prompt 渲 `$history` 时与决策记忆同一渲染
        滤掉——判定看"发生了什么"，不看决策者的主张）。**要带的截图也由
        `BrainTool.judge()` 从这同一批 history 取**（`dedup_snapshots()`，
        0915 130 收权）——信封不另开 images 通道。
    task_memories：episode 层判定的素材（本局已跑 task 的记忆）；task 层留空。
    task_table：episode 层判定的素材（本局任务表——成败以表为准，含人审推翻）；另两层留空。
    episode_memories：L0 详情，本 run 全部局，与 plan·L0 的 details 共用；下两层留空。
    run_background：过往 run 的部分展开树，不含本 run。
    task_background：本 episode 内更早的兄弟 task 树，只有 task 层填写。
    episode_background：本 run 内更早的兄弟局树，不含本局。
    observation：episode / run 层当前画面；task 层留空。
    knowledge：三层各自检索到的领域知识。
    allow_interrupt：只有 task 层置真——prompt 多一段「是不是被打断了」的判法，
        判定员多回答一个 `interrupted`。另两层不问，结果里 `interrupted` 恒为假。


    **`prompt` 不是本模型的字段**（0913 删）：它是 `BrainTool.judge()` 入口处
    调 `build_prompt(req)` 的产物，只活在那一次调用的局部——shell 与"问模型"
    共享同一个 req 这个中间态不再外露。
    **`images` 同样不是本模型的字段**（0915 130 删）：拼图与拼 prompt 同在
    tool 入口，harness 只装素材。
    """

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

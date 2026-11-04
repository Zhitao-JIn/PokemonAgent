"""episode 图的唯一状态载体：`EpisodeRunState`（一 task 一圈）。

    身份    run_id / episode_id / goal                        begin_episode 写，全程只读
    计数    step（已派 task 数） / total_acts（累计键数）         act 写 / perceive 写
            fail_streak（连续失败 task 数）                     perceive 写
    感知    ep_ctx（当前帧 + 本局 TaskMemory + 跨局摘要 + 知识）  perceive 写
            pending_task（刚跑完的 TaskOutput，格间流转）        act 写、perceive 吸收后清
            task_outputs（本局全部 TaskOutput）                 perceive 写
    规划    tasks（任务表 PlanEntry）   plan_episode 追加、act 标 RUNNING、review 盖章
    判定    termination（done / success 由它推出）              review_and_judge 写
    收尾    reason / memory / output            episode_done 写

**一圈的数据流**：`act` 弹队首、拼 `TaskInput`、经 `task_entry.run_task` 跑子图，
只把 `TaskOutput` 写进 `pending_task`、`step+1` → 回 `perceive`：先吸收
`pending_task`（键数、失败连击、`task_outputs`），再 `sense` 取一帧（内存观测）、做三路检索。
判定、拆解、收尾都只用 perceive 装好的 `ep_ctx`，不再自己查库。
每个子执行结算后若继续，`plan_episode` 都问 decomposer 修订任务表，包括仍有待办时。
应用修订后无待办则携最新规划回 judge 复判，不直接派发或认定失败。

**账面步号（0928 定稿）**：圈号语义——`episode_start` 落 0、圈中与收尾账一律
`step + 1`，同圈所有账共用；与 `total_acts`（帧观测的局内累计键数，帧槽 /
记忆坐标口径）解耦。task 层同式（`task_start` 落 0、`task 内 step + 1`）。

**预算按本层单位**：`goal.max_steps` 是父级建议 **task 数**，配置提供硬限；`total_acts` 只作
键号基数与统计。活对象一个都不进来，它们住 `EpisodeRuntime`。
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from pokemon_agent.brain import Goal
from pokemon_agent.brain.interface import Decomposition
from pokemon_agent.schemas.harness.domain import (
    EpisodeOutput,
    JudgeFeedback,
    PlanEntry,
    Settled,
    TaskOutput,
    Termination,
)
from pokemon_agent.schemas.memory import EpisodeMemory, MemoryTreeNode, TaskMemory
from pokemon_agent.world import FrameObservation, RamReadout


class EpisodeContext(BaseModel):
    """perceive 格的产物束：这一圈判定与规划的全部输入。"""

    observation: FrameObservation | None = Field(
        default=None, description="本圈 sense 取的当前帧（内存观测）；进图前为 None"
    )
    ram: RamReadout | None = Field(default=None, description="与 observation 同帧的 sense 内存读数")
    working_set: list[TaskMemory] = Field(
        default_factory=list, description="本局全部 TaskMemory（按 total_acts 升序）"
    )
    background: list[MemoryTreeNode] = Field(
        default_factory=list,
        description="本 run 内更早的其他局部分展开树，不含本局",
    )
    knowledge_semantic_memory: list[str] | None = Field(
        default=None, description="知识库检索结果；None = 本局还没查过。之后沿用，到下次重查为止"
    )
    knowledge_scene: str = Field(
        default="", description="上次检索知识时的场景（`FrameObservation.scene.value`）；变了就重查"
    )
    knowledge_at_tasks: int = Field(
        default=0, ge=0, description="上次检索知识时已结算的 task 数；此后有 task 失败就重查"
    )

    # ---- 生命周期字段（spec 4.1，三层同构）：只在首次装载时由 False 变 True ----
    # CP1 只加位、不改读口：`knowledge_semantic_memory` / `knowledge_scene` /
    # `knowledge_at_tasks` 三格原样保留，改名与删除在 CP3 做。
    knowledge: list[str] = Field(
        default_factory=list, description="本局检索到的领域知识全文（一篇一条）"
    )
    knowledge_loaded: bool = False
    background_loaded: bool = False
    working_loaded: bool = False


class EpisodeRunState(Settled, BaseModel):
    """一局的全部可序列化状态（分组见模块文档）。"""

    execution_order: list[str] = Field(default_factory=list)
    latest_planning: Decomposition | None = None
    judge_trigger: str = "normal"

    run_id: str = Field(description="所属 run")
    run_goal: str = Field(description="所属 run 的目标文本")
    episode_id: str = Field(description="本局标识")
    goal: Goal = Field(description="本局唯一目标；`max_steps` 单位是 task 数")

    step: int = Field(
        default=0,
        ge=0,
        description=(
            "已派 task 数——预算判据 `step >= config.budget.episode_max_tasks`；"
            "账面步号（圈号）= step + 1，与 total_acts 解耦（0928 定稿）"
        ),
    )
    total_acts: int = Field(
        default=0,
        ge=0,
        description=(
            "累计键数：派 task 时作为快照带下去（TaskInput.total_acts），也是统计量；"
            "帧观测的局内累计键数由它盖章（perceive 的 sense）"
        ),
    )
    decompositions_used: int = Field(
        default=0,
        ge=0,
        description="本局已启动拆解轮数（含人审要求重拆，不含同轮内部的模型重试）",
    )
    actions_budget: int | None = Field(
        default=None, ge=0, description="开局时剩余的跨局动作额度；None 不限"
    )
    remaining_s: float | None = Field(
        default=None, ge=0, description="检查点处剩余运行秒数；None 不限"
    )
    fail_streak: int = Field(
        default=0, ge=0, description="连续失败 task 数——停摆判据 `>= EPISODE_STALL_LIMIT`"
    )

    ep_ctx: EpisodeContext = Field(description="当前帧 + 三路检索；begin_episode 放开局帧")
    pending_task: TaskOutput | None = Field(
        default=None, description="刚跑完的 task 结算；perceive 吸收后清"
    )
    task_outputs: list[TaskOutput] = Field(
        default_factory=list, description="本局全部 task 结算，按执行序"
    )

    tasks: list[PlanEntry] = Field(
        default_factory=list,
        description="任务表：本局拆出的全部 task（表序 = 派发顺序；至多一条 RUNNING）；"
        "没有 PENDING = plan_episode 该拆下一版",
    )

    termination: Termination | None = Field(
        default=None, description="终止类别；None = 还没停（`done` / `success` 由它推出）"
    )
    judge_reason: str = Field(
        default="",
        description="review_and_judge 写的判定依据（判定员的理由 / 机械判停类别）；与 reason 分开",
    )
    last_judge: JudgeFeedback | None = Field(
        default=None,
        description="本局上一次判定及人的表态——本局继续跑时由 review_and_judge 写，"
        "下一次 plan_episode 放进拆解请求",
    )

    reason: str = Field(default="", description="episode_done 里 LLM 写的结论说明")
    memory: EpisodeMemory | None = Field(
        default=None,
        description="summarize_episode 刚写进库的那条（close_episode 装进结算）；"
        "异常摘要 / 空章 / `memorize` 报 `existing` 时为 None",
    )
    output: EpisodeOutput | None = Field(
        default=None, description="episode_done 末单元写的结算；episode_entry.close 取走"
    )


def current_goal(state: EpisodeRunState) -> Goal:
    """本局判据与决策共用的 `Goal`（`state.goal` 的判据形态）。"""
    return Goal(goal=state.goal.goal, success_criteria=state.goal.success_criteria)


def current_knowledge(state: EpisodeRunState) -> list[str]:
    """本圈 perceive 检索到的领域知识全文，一篇一条；没查到给空列表。

    拆解（`plan_episode`）与派发（`act` 带进 `TaskInput`）共用这一份，不各自再取。
    """
    hit = state.ep_ctx.knowledge_semantic_memory
    return list(hit) if hit is not None else []


__all__ = ["EpisodeContext", "EpisodeRunState", "current_goal", "current_knowledge"]

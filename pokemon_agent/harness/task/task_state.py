"""task 图的唯一状态载体：`TaskState`（一键一圈）。

    身份    run_id / episode_id / task / total_acts        begin_task 写，全程只读
    计数    step（本 task 已按键数）                         act 写
    感知    task_ctx（当前帧 + 本 task ActMemory + 受限动作空间）  perceive 写
            after_observation / after_ram（本圈新帧与其内存读数） sense 写、close_step 清
    停摆    stall_key / stall_count                          perceive 写
    决策    action（本圈那一个键或一条脚本）                  plan_task 写，perceive 消费后清
            last_report / last_outcome / last_observations（MCP 结果、停摆输入、逐键观察） act 写
    判定    termination（done / success 由它推出）                     review_and_judge 写
    收尾    reason / memory / output                 task_done 写

**一圈的数据流**：`perceive` 的 `sense` 取一帧落 `after_observation`（观测的局内累计键数 =
`total_acts + step`；**账面步号** = `step + 1`，圈号语义：dispatch 落 0、每圈取帧 +1，
同圈所有账共用）
→ 有 `action`（上一圈按过键）才构造 ActMemory / 停摆 → `close_step` 把新帧转正进
`task_ctx.observation` 并清 `action` → `review_and_judge` → `plan_task` 出一个键 → `act` 按键、
`step+1` → 回 `perceive`。首圈 `action` 为 None：`sense` 取的就是开局帧，直接转正。

活对象一个都不进来（world / tools / brain / trace），它们住 `TaskRuntime`。
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from pokemon_agent.brain import Action, Goal
from pokemon_agent.schemas.harness.communication import RetrievedNote
from pokemon_agent.schemas.harness.communication.script import (
    ScriptToolReport,
)
from pokemon_agent.schemas.harness.domain import JudgeFeedback, Settled, TaskOutput, Termination
from pokemon_agent.schemas.memory import DEFAULT_CAMPAIGN_ID, ActMemory, MemoryTreeNode, TaskMemory
from pokemon_agent.world import ActionSpace, FrameObservation, RamReadout


class TaskContext(BaseModel):
    """perceive 格的产物束：当前帧 + 本 task 的 ActMemory + 本键受限动作空间。"""

    observation: FrameObservation | None = Field(
        default=None, description="当前帧（下一个键按下之前的那一帧）；首圈 perceive 前为 None"
    )
    ram: RamReadout | None = Field(default=None, description="与 observation 同帧的内存读数")
    action_space: ActionSpace | None = Field(default=None, description="本键允许的动作边界")
    working_set: list[ActMemory] = Field(
        default_factory=list, description="本 task 已写的全部 ActMemory（按 step 升序）"
    )
    background: list[MemoryTreeNode | RetrievedNote] = Field(default_factory=list)
    background_loaded: bool = False

    # ---- 生命周期字段（spec 4.1，三层同构）：只在首次装载时由 False 变 True ----
    knowledge: list[str] = Field(
        default_factory=list, description="task 自检索到的领域知识全文（一篇一条）"
    )
    knowledge_loaded: bool = False
    working_loaded: bool = False


class TaskState(Settled, BaseModel):
    """一个 task 的全部可序列化状态（分组见模块文档）。"""

    campaign_id: str = DEFAULT_CAMPAIGN_ID
    run_id: str = Field(description="所属 run（ActMemory 归属章）")
    episode_id: str = Field(description="所属 episode（记忆按局分组）")
    goal: Goal = Field(description="本 task：目标、判据、父级建议键数 `max_steps`，硬限来自配置")
    task_id: str = Field(description="本次执行标识")
    total_acts: int = Field(
        ge=0,
        description=(
            "进 task 时定格的局内累计键数快照（episode 派发时带下，task 内恒定）——"
            "观测的局内累计键数 = total_acts + step（帧槽 / ActMemory 键控用）；"
            "账面步号与它解耦（= step + 1，圈号，0928 定稿）"
        ),
    )

    actions_budget: int | None = Field(
        default=None, ge=0, description="开任务时剩余的跨局动作额度；None 不限"
    )
    remaining_s: float | None = Field(
        default=None, ge=0, description="检查点处剩余运行秒数；None 不限"
    )

    knowledge: list[str] = Field(
        default_factory=list,
        description="episode 交下来的领域知识全文（task 内只读；决策与判定走 "
        "`task_prompt_knowledge`，与 task 自检索的那份去重合并）",
    )

    step: int = Field(
        default=0,
        ge=0,
        description="本 task 已按键数——预算判据 `step >= config.budget.task_max_steps`",
    )

    task_ctx: TaskContext = Field(
        default_factory=TaskContext, description="当前帧 + 动作空间；首圈 perceive 前为空"
    )
    after_observation: FrameObservation | None = Field(
        default=None, description="本圈 sense 刚取的新帧——perceive 格内流转，出格前恒为 None"
    )

    after_ram: RamReadout | None = Field(
        default=None, description="与 after_observation 同帧的内存读数；close_step 后清空"
    )

    stall_key: str | None = Field(
        default=None, description="上一键的停摆键；None = 还没有可比的历史"
    )
    stall_count: int = Field(default=0, ge=0, description="连续多少键画面与动作都无变化")

    action: Action | None = Field(
        default=None, description="本圈那一个键或一条脚本；perceive 消费后清为 None"
    )
    last_report: ScriptToolReport | None = Field(
        default=None,
        description="上个动作是脚本时的 MCP CallToolResult；其它动作时为 None（act 每次覆盖）",
    )
    last_outcome: ActMemory.CallToolResult | None = None
    last_observations: list[ActMemory.Observation.StepObs] = Field(default_factory=list)

    termination: Termination | None = Field(
        default=None, description="终止类别；None = 还没停（`done` / `success` 由它推出）"
    )
    judge_reason: str = Field(
        default="",
        description="review_and_judge 写的判定依据（判定员的理由 / 机械判停类别）；与 reason 分开",
    )

    last_judge: JudgeFeedback | None = Field(
        default=None, description="启用 task 审点时的上次判定与复核意见；随图状态保存"
    )

    reason: str = Field(default="", description="task_done 里 LLM 写的结论说明")
    memory: TaskMemory | None = Field(
        default=None,
        description="summarize_task 刚写进库的那条（close_task 装进结算）；"
        "异常摘要 / 空章 / `memorize` 报 `existing` 时为 None",
    )
    output: TaskOutput | None = Field(
        default=None, description="task_done 末单元写的结算；task_entry.close 取走"
    )


def task_prompt_knowledge(state: TaskState) -> list[str]:
    """决策与判定共用的知识清单：**task 自检索在前、episode 交下的在后**，全文去重。

    `task_ctx.knowledge` 是本 task 按自己的目标与当前帧检索到的那一份；
    `state.knowledge` 是 episode 派发时交下来的。两处都来自同一个知识库，
    同一段全文只留第一次出现的那份（逐字比较、保序）——重复只会让 prompt 里
    同一段话出现两次，白占 token 还会让模型以为看到两条不同的知识。

    两个消费方（`plan_task` / task 层 `review_and_judge`）共用这一份，
    不各自再取——否则"task 自己查到的"进不进模型就成了两处说了算。
    """
    merged = list(state.task_ctx.knowledge)
    seen = set(merged)
    for entry in state.knowledge:
        if entry in seen:
            continue
        seen.add(entry)
        merged.append(entry)
    return merged


__all__ = ["TaskContext", "TaskState", "task_prompt_knowledge"]

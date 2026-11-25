"""run 图的唯一状态载体：`RunState`（一局一圈）。

    身份    run_id / run_goal / goals              run 写；goals 另由 plan_run/review 改
    计数    step（已派局数）/ fail_streak          act 写 / perceive 写
            total_acts（跨局累计键数）              perceive 的 absorb 累加
    感知    observation（本圈取的一帧）            perceive 的 sense 写
            plan_ctx（全部局详情 + 过往 run 背景 + 知识）    perceive 写
            pending_episode（刚跑完的结算）        act 写，perceive 吸收后清
            episode_outputs（全部结算）            perceive 写
    交界    episode_input（本局入参）              act 的 dispatch 写
    判定    termination（done / success 由它推出）           review_and_judge 写

**停机只由 `review_and_judge` 判**：机械三类（世界结束 / 连续失败局 ≥ loop.run_stall_limit /
已派局数 ≥ RUN_MAX_EPISODES）或模型判 `run_goal` 达成/无法推进；预算闸门把执行额度耗尽作为异常上抛。
`plan_run` 保存原子表修订与最新规划，无待办时交回 judge，规划次数耗尽则走异常 summary 兜底。
活对象一个都不进来，它们住 `RunRuntime`。
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from pokemon_agent.brain import Goal
from pokemon_agent.brain.interface import RunPlan
from pokemon_agent.schemas.harness.communication import RetrievedNote
from pokemon_agent.schemas.harness.domain import (
    EpisodeInput,
    EpisodeOutput,
    JudgeFeedback,
    PlanEntry,
    Settled,
    Termination,
)
from pokemon_agent.schemas.memory import (
    DEFAULT_CAMPAIGN_ID,
    EpisodeMemory,
    MemoryTreeNode,
    RunMemory,
)
from pokemon_agent.world import FrameObservation, RamReadout


class PlanContext(BaseModel):
    """perceive 格的产物：`plan_run` 与 `review_and_judge` 这一圈的素材。

    **可空构造**：CP1 起 `working_set` 默认空，装载单元用 `PlanContext()` 起手，
    不再靠"`plan_ctx` 是否存在"判断装过没有——那件事由三个 `*_loaded` 位回答。
    """

    working_set: list[EpisodeMemory] = Field(
        default_factory=list, description="本 run 全部 EpisodeMemory，按执行顺序"
    )
    background: list[MemoryTreeNode | RetrievedNote] = Field(
        default_factory=list, description="过往 run 的部分展开树，不含本 run"
    )
    knowledge: list[str] = Field(default_factory=list, description="本圈检索到的领域知识全文")

    # ---- 生命周期字段（spec 4.1，三层同构）：只在首次装载时由 False 变 True ----
    knowledge_loaded: bool = False
    background_loaded: bool = False
    working_loaded: bool = False


class RunState(Settled, BaseModel):
    """一个 run 的全部可序列化状态（分组见模块文档）。"""

    execution_order: list[str] = Field(default_factory=list)
    latest_planning: RunPlan | None = None
    judge_trigger: str = "normal"
    planning_rounds_used: int = Field(default=0, ge=0)

    run_id: str = Field(description="本 run 标识，trace 按它分组")
    campaign_id: str = Field(default=DEFAULT_CAMPAIGN_ID, description="所属 campaign 的标识")
    run_goal: Goal = Field(description="run 级总目标——review_and_judge 问模型的靶子")
    goals: list[PlanEntry] = Field(description="目标表（表序 = 派发顺序；至多一条 RUNNING）")

    step: int = Field(default=0, ge=0, description="已派局数——预算判据 `step >= RUN_MAX_EPISODES`")
    fail_streak: int = Field(
        default=0, ge=0, description="连续失败局数——停摆判据 `>= RUN_STALL_LIMIT`"
    )
    total_acts: int = Field(
        default=0,
        ge=0,
        description="跨局累计键数——absorb_episode 时累加各局 `acts_used`；run 层帧观测的"
        " `step` 盖它（局外帧没有「局内键数」语义，0928 定稿）",
    )

    actions_used: int = Field(default=0, ge=0, description="跨局累计动作预算计数，成功不重置")
    remaining_s: float | None = Field(
        default=None, ge=0, description="检查点处剩余运行秒数；None 不限"
    )

    observation: FrameObservation | None = Field(
        default=None,
        description="本圈 sense 取的一帧（run 层唯一向世界取帧的地方，perceive 的 sense 写）；"
        "None = 还没取过。review_and_judge 的机械判停读 `observation.done`",
    )
    ram: RamReadout | None = Field(default=None, description="与 observation 同帧的 sense 内存读数")

    plan_ctx: PlanContext | None = Field(
        default=None, description="perceive 写；只在进图第一格时为 None"
    )

    episode_input: EpisodeInput | None = Field(
        default=None, description="本局入参；None = 还没派过"
    )
    pending_episode: EpisodeOutput | None = Field(
        default=None, description="刚跑完的那局结算；perceive 吸收后清"
    )
    episode_outputs: list[EpisodeOutput] = Field(
        default_factory=list, description="全部结算，按执行序——RunResp 的汇总源"
    )

    termination: Termination | None = Field(
        default=None, description="终止类别；None = 还没停（`done` / `success` 由它推出）"
    )
    judge_reason: str = Field(
        default="",
        description="review_and_judge 写的判定依据（判定员的理由 / 机械判停类别）；与 reason 分开",
    )
    run_memory_write_attempted: bool = False
    run_memory: RunMemory | None = Field(
        default=None, description="summarize_run 写、store_run_memory 读；None = 还没蒸"
    )
    last_judge: JudgeFeedback | None = Field(
        default=None,
        description="本 run 上一次判定——run 继续跑时由 review_and_judge 写，"
        "下一次 plan_run 放进规划请求",
    )


__all__ = ["PlanContext", "RunState"]

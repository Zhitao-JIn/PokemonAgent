"""harness → run 蒸馏门面的最终素材与来源章。"""

from typing import Literal

from pydantic import BaseModel, Field

from pokemon_agent.schemas.harness.domain.plan_entry import PlanEntry
from pokemon_agent.schemas.harness.domain.termination import Settled, Termination
from pokemon_agent.schemas.memory import DEFAULT_CAMPAIGN_ID, EpisodeMemory, MemoryTreeNode

from .FromHarnessToMemlabToolRetrieveResp import RetrievedNote


class FromHarnessToBrainToolSummarizeRunReq(Settled, BaseModel):
    """正常收尾的 run 蒸馏请求；来源章由 harness 给定。

    `success_criteria` / `knowledge` / `run_background` 与该层最后一次判定的取值同源
    （`state.run_goal.success_criteria` / `plan_ctx.knowledge` / `plan_ctx.background`）。
    """

    run_id: str
    campaign_id: str = Field(default=DEFAULT_CAMPAIGN_ID)
    run_goal: str
    success_criteria: str = Field(description="run 总目标的成功判据（与判定同源）")
    knowledge: str = Field(description="本 run 检索到的领域知识全文（与判定同源）")
    run_background: list[MemoryTreeNode | RetrievedNote] = Field(
        description="过往 run 的部分展开树，不含本 run（与判定同源）"
    )
    goals: list[PlanEntry]
    episode_memories: list[EpisodeMemory] = Field(min_length=1)
    grounding_texts: list[str] = Field(default_factory=list)
    termination: Termination
    judge_reason: str
    episodes: int = Field(ge=0)
    succeeded: int = Field(ge=0)
    acts_used: int = Field(ge=0)
    max_episodes: int = Field(ge=1)
    summary_source: Literal["llm", "mechanical", "fallback_empty"] = "llm"

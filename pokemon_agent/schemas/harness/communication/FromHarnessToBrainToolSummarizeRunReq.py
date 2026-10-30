"""harness → run 蒸馏门面的最终素材与来源章。"""

from typing import Literal

from pydantic import BaseModel, Field

from pokemon_agent.schemas.harness.domain.plan_entry import PlanEntry
from pokemon_agent.schemas.harness.domain.termination import Settled, Termination
from pokemon_agent.schemas.memory import DEFAULT_CAMPAIGN_ID, EpisodeMemory


class FromHarnessToBrainToolSummarizeRunReq(Settled, BaseModel):
    """正常收尾的 run 蒸馏请求；来源章由 harness 给定。"""

    run_id: str
    campaign_id: str = Field(default=DEFAULT_CAMPAIGN_ID)
    run_goal: str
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

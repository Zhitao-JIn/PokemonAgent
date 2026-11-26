"""summarize_run 的独立原料契约。"""

from pydantic import BaseModel

from ...records import BackgroundRecord, EpisodeRecord, GoalDefinition, GoalRecord


class SummarizeRunParams(BaseModel):
    run_goal: GoalDefinition
    goals: list[GoalRecord]
    episode_memories: list[EpisodeRecord]
    knowledge: str
    run_background: list[BackgroundRecord]
    termination: str
    judge_reason: str
    episodes: int
    succeeded: int
    acts_used: int
    max_episodes: int

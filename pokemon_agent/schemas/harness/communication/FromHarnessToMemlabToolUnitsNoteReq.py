"""Harness 与记忆门面的 UnitsNoteReq 信封。"""

from pydantic import BaseModel

from pokemon_agent.schemas.memory import EpisodeMemory, RunMemory, TaskMemory


class FromHarnessToMemlabToolUnitsNoteReq(BaseModel):
    campaign_id: str
    memory: TaskMemory | EpisodeMemory | RunMemory

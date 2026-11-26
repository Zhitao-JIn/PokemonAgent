"""Harness 与记忆门面的 RetrieveResp 信封。"""

from pydantic import BaseModel, JsonValue

from pokemon_agent.schemas.memory import EpisodeMemory, RunMemory, TaskMemory


class RetrievedNote(BaseModel):
    id: str
    scope: str | None
    title: str
    description: str
    text: str
    memory: TaskMemory | EpisodeMemory | RunMemory | None


class FromHarnessToMemlabToolRetrieveResp(BaseModel):
    commit: str
    notes: list[RetrievedNote]
    reason: str
    usage: dict[str, JsonValue]
    error: str | None

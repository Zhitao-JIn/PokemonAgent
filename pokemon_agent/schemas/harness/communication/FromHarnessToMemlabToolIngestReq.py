"""Harness 与记忆门面的 IngestReq 信封。"""

from pydantic import BaseModel

from pokemon_agent.schemas.memory import ActMemory


class FromHarnessToMemlabToolIngestReq(BaseModel):
    campaign_id: str
    acts: list[ActMemory]

"""Harness response containing memory directory rows."""

from pydantic import BaseModel, ConfigDict

from pokemon_agent.schemas.memory import MemoryIndexRow


class FromHarnessToMemoryToolIndexResp(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rows: list[MemoryIndexRow]

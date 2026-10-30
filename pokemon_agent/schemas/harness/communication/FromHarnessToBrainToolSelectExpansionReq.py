"""Harness request for choosing catalog entries to expand."""

from pydantic import BaseModel, ConfigDict

from pokemon_agent.brain import CatalogEntry


class FromHarnessToBrainToolSelectExpansionReq(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purpose: str
    situation: str
    catalog: list[CatalogEntry]
    expanded: list[str]
    rounds_left: int
    max_ids: int = 2

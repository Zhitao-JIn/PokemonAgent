"""Memory catalog entries and brain expansion choices."""

from pydantic import BaseModel, ConfigDict


class CatalogEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    kind: str
    goal: str
    headline: str
    keys: list[str]
    summary: str


class ExpansionChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expand: list[str]
    reason: str

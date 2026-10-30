"""Input contract for choosing which memory catalog entries to expand."""

from pydantic import BaseModel, ConfigDict, Field


class SelectionCatalogEntry(BaseModel):
    """Prompt-side directory entry; the prompt module owns its input shape."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    kind: str
    goal: str
    headline: str
    keys: list[str]
    summary: str


class SelectExpansionParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    purpose: str = Field(min_length=1)
    situation: str = ""
    catalog: list[SelectionCatalogEntry]
    expanded: list[str]
    rounds_left: int = Field(ge=0)
    max_ids: int = Field(gt=0)


__all__ = ["SelectExpansionParams"]

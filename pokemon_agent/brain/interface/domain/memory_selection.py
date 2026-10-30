"""Memory catalog entries and brain expansion choices."""

from pydantic import BaseModel, ConfigDict

from .model_call import ModelCall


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


class SelectExpansionResult(BaseModel):
    """Progressive selection plus the model-call ledger owned by brain."""

    model_config = ConfigDict(extra="forbid")

    choice: ExpansionChoice
    calls: list[ModelCall]

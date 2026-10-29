"""Harness response containing expanded recall-shaped records."""

from pydantic import BaseModel, ConfigDict

from .FromHarnessToMemoryToolRecallResp import FromHarnessToMemoryToolRecallItem


class FromHarnessToMemoryToolExpandResp(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[FromHarnessToMemoryToolRecallItem]
    missing: list[str]

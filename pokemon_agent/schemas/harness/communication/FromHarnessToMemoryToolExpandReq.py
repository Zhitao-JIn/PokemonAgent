"""Harness request for complete memory records by UUID."""

from pydantic import BaseModel, ConfigDict


class FromHarnessToMemoryToolExpandReq(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: list[str]

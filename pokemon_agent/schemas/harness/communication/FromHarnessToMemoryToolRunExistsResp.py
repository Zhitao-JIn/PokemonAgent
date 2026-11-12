"""Harness response for a run id existence check."""

from pydantic import BaseModel, ConfigDict


class FromHarnessToMemoryToolRunExistsResp(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exists: bool

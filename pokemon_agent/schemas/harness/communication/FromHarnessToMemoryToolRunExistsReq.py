"""Harness request for checking whether a run id already exists in memory."""

from pydantic import BaseModel, ConfigDict


class FromHarnessToMemoryToolRunExistsReq(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str

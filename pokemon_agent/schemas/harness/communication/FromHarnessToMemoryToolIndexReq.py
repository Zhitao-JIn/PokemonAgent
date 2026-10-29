"""Harness request for a one-level memory directory listing."""

from pydantic import BaseModel, ConfigDict


class FromHarnessToMemoryToolIndexReq(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope: dict[str, str]

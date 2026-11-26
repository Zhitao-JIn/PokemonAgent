"""Harness 与记忆门面的 IngestResp 信封。"""

from pydantic import BaseModel


class RejectedAct(BaseModel):
    id: str
    code: str
    message: str


class FromHarnessToMemlabToolIngestResp(BaseModel):
    stored: int
    existing: int
    rejected: list[RejectedAct]

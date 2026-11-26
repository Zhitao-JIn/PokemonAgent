"""Harness 与记忆门面的 RetrieveReq 信封。"""

from pydantic import BaseModel


class FromHarnessToMemlabToolRetrieveReq(BaseModel):
    task: str
    instructions: str = ""

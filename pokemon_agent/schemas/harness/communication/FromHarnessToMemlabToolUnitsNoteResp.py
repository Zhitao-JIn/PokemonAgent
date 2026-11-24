"""Harness 与记忆门面的 UnitsNoteResp 信封。"""

from pydantic import BaseModel


class FromHarnessToMemlabToolUnitsNoteResp(BaseModel):
    commit: str

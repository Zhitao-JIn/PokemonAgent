"""一次计划决策中对已有目标的状态更新。"""

from pydantic import ConfigDict
from typing_extensions import TypedDict


class TracePlanUpdate(TypedDict):
    __pydantic_config__ = ConfigDict(extra="forbid")

    task_id: str
    status: str
    note: str

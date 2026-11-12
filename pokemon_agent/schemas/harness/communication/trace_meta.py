"""harness 记账请求的来源和坐标。"""

from typing import NotRequired

from pydantic import ConfigDict
from typing_extensions import TypedDict


class TraceMeta(TypedDict):
    __pydantic_config__ = ConfigDict(extra="forbid", strict=True)

    source: str
    episode_id: str
    task_id: str
    step: int
    run_id: NotRequired[str]
    branch: NotRequired[str]

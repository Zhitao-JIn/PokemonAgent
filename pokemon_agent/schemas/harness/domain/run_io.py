"""run 的结算返回值契约。"""

from __future__ import annotations

from pydantic import BaseModel, Field

from .episode_io import EpisodeOutput


class RunResult(BaseModel):
    """`RunHarness.run` 的返回值。"""

    run_id: str
    sample_id: str = Field(
        default="", description="eval 传入的样本标识，原样带回；非 eval 调用为空串"
    )
    branch: str = Field(default="", description="本执行线名（与 trace 账的 meta.branch 同源）")
    termination: str = Field(
        default="", description="run 级终止类别（与 `run_end` 账同值）；没跑完/打包存档为空串"
    )
    outcomes: list[EpisodeOutput] = Field(default_factory=list)
    total: int = Field(default=0, description="局数")
    succeeded: int = Field(default=0, description="达成局数")
    success_rate: float = Field(default=0.0, ge=0.0, le=1.0)


__all__ = ["RunResult"]

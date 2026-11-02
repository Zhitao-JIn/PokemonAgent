"""solver 向回放与评分交接的单样本运行记录。"""

from inspect_ai.util import StoreModel
from pydantic import BaseModel, Field

from pokemon_agent.schemas.harness import TraceEvent


class RunOneRecord(BaseModel):
    """run.json 的文件契约，不绑定 Inspect 的当前 store。"""

    run_id: str
    invalid: str = ""
    error: str = ""


class RunOneRequest(BaseModel):
    """solver 交给 worker 子进程的单样本请求（经 stdin 的 JSON）；两侧共用本模型，没有命令行。"""

    work_dir: str
    run_config_path: str
    sample_id: str
    time_index: int = Field(default=1, ge=1)
    models: dict[str, str]
    trace_backend: str
    version: str
    effective_budget: dict[str, int] = Field(default_factory=dict)


class AgentRunRecord(StoreModel):
    """旧的单 run Inspect store 形状，迁移完成后删除。"""

    run_id: str = ""
    invalid: str = ""
    error: str = ""
    work_dir: str = ""
    run_result: str = ""

    @property
    def branch(self) -> str:
        """执行线固定为 main，不从 run.json 读取可变值。"""
        return "main"


class RunAttemptResult(BaseModel):
    """一次 time 的结构化评分输入与审计定位。"""

    time_index: int = Field(ge=1)
    run_id: str
    invalid: str = ""
    error: str = ""
    work_dir: str = ""
    run_result: str = ""
    trace_events: list[TraceEvent] = Field(default_factory=list)
    evidence_error: str = ""


class TaskRunBundle(StoreModel):
    """同一 task 的 k 次运行结果，由 solver 写入、scorer 直接消费。"""

    sample_id: str = ""
    times: int = Field(default=1, ge=1)
    attempts: list[RunAttemptResult] = Field(default_factory=list)

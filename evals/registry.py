"""十一个公开评测任务的类型与入口；不导入任务实现。"""

from typing import Literal

from pydantic import BaseModel


class TaskEntry(BaseModel):
    """DeepEval 使用模块入口，Inspect 使用 task 文件入口。"""

    kind: Literal["deepeval", "inspect"]
    entry: str


TASKS: dict[str, TaskEntry] = {
    "brain_plan": TaskEntry(kind="inspect", entry="evals/brain_plan/task.py"),
    "brain_decompose": TaskEntry(kind="inspect", entry="evals/brain_decompose/task.py"),
    "brain_choose": TaskEntry(kind="inspect", entry="evals/brain_choose/task.py"),
    "decode": TaskEntry(kind="deepeval", entry="evals.decode"),
    "memory_store_recall": TaskEntry(kind="deepeval", entry="evals.memory_store_recall"),
    "world_script_execute": TaskEntry(kind="deepeval", entry="evals.world_script_execute"),
    "choose_node": TaskEntry(kind="deepeval", entry="evals.choose_node"),
    "judge_node": TaskEntry(kind="deepeval", entry="evals.judge_node"),
    "brain_judge": TaskEntry(kind="inspect", entry="evals/brain_judge/task.py"),
    "brain_summary": TaskEntry(kind="inspect", entry="evals/brain_summary/task.py"),
    "agent_goal_run": TaskEntry(kind="inspect", entry="evals/agent_goal_run/task.py"),
}

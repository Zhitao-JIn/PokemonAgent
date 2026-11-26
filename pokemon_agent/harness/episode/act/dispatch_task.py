"""`dispatch_task`：选中任务表第一条 `PENDING`、盖 `RUNNING`、拼好 `TaskInput`（纯函数）。"""

from __future__ import annotations

from typing import Any

from pokemon_agent.schemas.harness.domain import EntryStatus, TaskInput

from ...planning import dispatch_index
from ..episode_state import EpisodeRunState, current_knowledge


def dispatch_task(state: EpisodeRunState) -> dict[str, Any]:
    """返回 `{"tasks", "step", "task_input"}`。

    `tasks` / `step` 是 `act` 要写回状态的两项，`task_input` 交给 `run_task`。

    前置条件：任务表里至少一条 `PENDING`（`plan_episode` 保证）。
    后置条件：表里被选中的那条变为 `RUNNING`，它的 task 就是 `task_input.goal`；`step` 比入参多 1。
    """
    index = dispatch_index(state.tasks, state.execution_order)
    entry = state.tasks[index]

    # 步骤 1：标 RUNNING，装配 TaskInput（快照 = 本局累计键数，task 内恒定）。
    task_id = f"{state.episode_id}-task{state.step + 1}"
    running = entry.model_copy(
        update={
            "status": EntryStatus.RUNNING,
            "attempts": entry.attempts + 1,
            "last_child_id": task_id,
        }
    )
    task_input = TaskInput(
        campaign_id=state.campaign_id,
        run_id=state.run_id,
        episode_id=state.episode_id,
        goal=entry.goal,
        task_id=task_id,
        total_acts=state.total_acts,
        knowledge=current_knowledge(state),
        actions_budget=(
            None
            if state.actions_budget is None
            else max(0, state.actions_budget - state.total_acts)
        ),
        remaining_s=state.remaining_s,
    )
    tasks = [*state.tasks[:index], running, *state.tasks[index + 1 :]]
    assert tasks[index].goal.goal_id == task_input.goal.goal_id
    assert task_input.task_id == task_id
    assert task_input.goal.goal_id != task_input.task_id
    return {"tasks": tasks, "step": state.step + 1, "task_input": task_input}


__all__ = ["dispatch_task"]

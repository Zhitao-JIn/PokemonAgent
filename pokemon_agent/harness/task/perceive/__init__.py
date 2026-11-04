"""`perceive` 格（task 层）：取一帧、吸收上一键的后果，再给这一键备好知识与动作空间。

    sense → detect_stall → store_step_episode_memory → close_step
        → read_task_working_set → read_task_background → retrieve_task_knowledge
        → get_action_space

`sense` 每圈都取帧（RAM 档，task 层唯一取帧处）；首圈取到的就是这个 task 的开局帧。
中间两个单元只在上一圈按过键（`action` 非空）时干活。顺序是契约：store 要
before/after 同时在场，所以转正（`close_step`）排在它之后；**工作集的首圈装载
排在 store 之后**——那一次装载是全量的，追加必须落在它之后（首圈无 `action`，
store 直接返回，天然满足）。

**三个"只做一次"的单元**（`working_loaded` / `background_loaded` / `knowledge_loaded`
各自守卫）：工作集、背景树、task 自检索的知识，在本 task 的生命周期内各装一次；
后续增量由写入方直接交出来（`store_step_episode_memory` 把新 ActMemory 并进工作集）。
判定、决策、收尾都只用这里装好的 `task_ctx`，不再自己查库。
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from ...compose import compose_units
from ..task_runtime import TaskRuntime
from ..task_state import TaskState
from .close_step import close_step
from .detect_stall import detect_stall
from .get_action_space import get_action_space
from .retrieve_act_memories import read_task_working_set
from .retrieve_task_background import read_task_background
from .retrieve_task_knowledge import retrieve_task_knowledge
from .sense import sense
from .store_step_episode_memory import store_step_episode_memory

_UNITS = (
    sense,
    detect_stall,
    store_step_episode_memory,
    close_step,
    read_task_working_set,
    read_task_background,
    retrieve_task_knowledge,
    get_action_space,
)


def perceive(state: TaskState, runtime: Runtime[TaskRuntime]) -> dict[str, Any]:
    """按序跑八个单元，返回全部增量的合并。"""
    # 步骤 1：取帧 → 吸收上一键 → 转正 → 三路装一次 → 动作空间（顺序是契约）。
    return compose_units(state, runtime, _UNITS)


__all__ = ["perceive"]

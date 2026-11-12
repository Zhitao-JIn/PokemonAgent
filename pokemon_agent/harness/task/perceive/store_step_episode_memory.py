"""`store_step_episode_memory`：把上一键（before → action → after）反思成一条 ActMemory，落库，
**并直接并进 `task_ctx.working_set`**。

**不另记吸收账**（spec 4.4）：写账与并入发生在同一单元同一次调用里，
`write_act_memory` 那条账就是"这一条进来了"的全部证据——再加一条
`absorb_working_set` 只是把同一件事说两遍。盖四样章：`episode_id` / `run_id` /
`task_id`（大脑不知道自己在哪）与 `before_frame` / `after_frame` 两张截图——
两张图从覆盖式帧槽取（`frames.frame_b64`）：本单元跑在 perceive 格里、`sense`
刚把新帧放进 after 位之后，那一刻槽里正好是"这一键之前"与"这一键之后"两帧，零盘 IO。

**并入顺序与记忆服务 `index()` 一致**（按 `step` 升序、键 `(task_id, step)`）：
父层拿它当"这一 task 到目前为止的全部 ActMemory"，与"重新读一遍库"同序同元素。
上一圈没按键（首圈）时返回空增量。
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.harness.working_set import merge_memory
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolReflectReq,
    FromHarnessToMemoryToolMemorizeRecord,
    FromHarnessToMemoryToolMemorizeReq,
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendWriteActReq,
)
from pokemon_agent.schemas.memory import ActMemory

from ..frames import frame_b64
from ..task_runtime import TaskRuntime
from ..task_state import TaskState


def store_step_episode_memory(state: TaskState, runtime: Runtime[TaskRuntime]) -> dict[str, Any]:
    """反思这一步、落一条情景记忆，并把它并进本 task 的工作集。

    before = `task_ctx.observation`、after = `after_observation`；上一圈没按键（首圈）时不写、
    也不动工作集。上一动作是脚本时写入结构化结局与逐键观察；按键动作分别为空与空列表。

    并入的前提是工作集已经装好（首圈 `read_task_working_set` 先把它置位）：
    本单元排在它之前，首圈又恰好因为没有 `action` 直接返回，所以追加永远落在装载之后。
    """
    if state.action is None:
        return {}
    deps = runtime.context
    assert state.after_observation is not None, "sense 没有产出新帧"
    ep, before, action, after = (
        state.episode_id,
        state.task_ctx.observation,
        state.action,
        state.after_observation,
    )

    # 步骤 1：反思成一条情景记忆，并随请求传入来源章与前后两帧。
    entry = deps.reflector.reflect(
        FromHarnessToBrainToolReflectReq(
            before=before,
            action=action,
            after=after,
            episode_id=ep,
            step=before.step,
            run_id=state.run_id,
            task_id=state.task_id,
            task_goal_id=state.goal.goal_id,
            before_frame=frame_b64(deps, ep, before.step),
            after_frame=frame_b64(deps, ep, before.step + 1),
            outcome=state.last_outcome,
            observations=state.last_observations,
            before_ram=state.task_ctx.ram,
            after_ram=state.after_ram,
        )
    ).entry

    # 步骤 2：落库并记账。
    _write_entry(deps, state, entry)

    # 步骤 3：并入本 task 的工作集（写账与并入同一次调用）。
    working_set = merge_memory(
        state.task_ctx.working_set,
        entry,
        key=lambda memory: (memory.task_id, memory.step),
        order=lambda memory: memory.step,
    )
    return {"task_ctx": state.task_ctx.model_copy(update={"working_set": working_set})}


def _write_entry(deps: TaskRuntime, state: TaskState, entry: ActMemory) -> None:
    """保存一条动作记忆并写同一条账。"""
    deps.memory.memorize(
        FromHarnessToMemoryToolMemorizeReq(
            records=[FromHarnessToMemoryToolMemorizeRecord(kind="act", payload=entry.model_dump())]
        )
    )
    deps.trace.append(
        FromHarnessToTraceToolAppendWriteActReq(
            kind=TraceKind.WRITE_ACT_MEMORY,
            meta={
                "source": "store_step_episode_memory",
                "episode_id": state.episode_id,
                "task_id": state.task_id,
                "step": state.step + 1,
            },
            entry=entry,
        )
    )

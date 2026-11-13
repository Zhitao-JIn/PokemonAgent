"""预算停止时只按来源章生成任务摘要，不请求校验或蒸馏模型。"""

from langgraph.runtime import Runtime

from pokemon_agent.memory.facts import task_facts, task_step_range
from pokemon_agent.prompt import TaskMechanicalInput, render_text
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolMemorizeRecord,
    FromHarnessToMemoryToolMemorizeReq,
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendWriteTaskReq,
)
from pokemon_agent.schemas.memory import TaskMemory
from pokemon_agent.schemas.memory.datastore.task_memory import MemoryIndex

from ..task_runtime import TaskRuntime
from ..task_state import TaskState


def mechanical_summary(state: TaskState, runtime: Runtime[TaskRuntime]) -> dict[str, object]:
    """动作数与机械终止类别来自状态；质量零分表示没有模型评价。"""
    assert state.termination is not None
    text = render_text(
        runtime.context.prompt_renderer,
        TaskMechanicalInput(
            kind="task_mechanical",
            goal=state.goal.goal,
            termination=state.termination.value,
            steps=state.step,
        ),
    )
    reason = text.reason
    memory = TaskMemory(
        run_id=state.run_id,
        episode_id=state.episode_id,
        task_goal_id=state.goal.goal_id,
        task_id=state.task_id,
        goal=state.goal.goal,
        steps_used=state.step,
        total_acts=state.total_acts,
        termination=state.termination.value,
        reason=reason,
        summary_source="mechanical",
        summary=reason,
        quality_score=0,
        quality_rationale=text.quality_rationale,
        facts=task_facts(state.task_ctx.working_set, state.task_id, state.episode_id),
        pointers=task_step_range(state.task_ctx.working_set),
        index=MemoryIndex(),
    )
    runtime.context.memory.memorize(
        FromHarnessToMemoryToolMemorizeReq(
            records=[
                FromHarnessToMemoryToolMemorizeRecord(
                    kind="task", payload=memory.model_dump(mode="json")
                ),
            ]
        )
    )
    runtime.context.trace.append(
        FromHarnessToTraceToolAppendWriteTaskReq(
            kind=TraceKind.WRITE_TASK_MEMORY,
            meta={
                "source": "mechanical_summary",
                "episode_id": state.episode_id,
                "task_id": state.task_id,
                "step": state.step + 1,
            },
            memory=memory,
        )
    )
    return {"reason": reason}

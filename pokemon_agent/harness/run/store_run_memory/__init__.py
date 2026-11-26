"""run 记忆落库格：先查本 run，已有记录保持原样。"""

from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.harness.memory_writes import write_note
from pokemon_agent.schemas.harness import (
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendWriteRunReq,
)

from ..run_state import RunState
from ..runtime import RunRuntime


def store_run_memory(state: RunState, runtime: Runtime[RunRuntime]) -> dict[str, Any]:
    """前置条件：summarize_run 已写交接槽；后置条件：本 run 至多一条记忆。"""
    assert state.run_memory is not None, "store_run_memory needs a summarized chapter"
    if state.run_memory_write_attempted:
        return {}
    deps = runtime.context
    write_note(
        deps.memlab,
        deps.trace,
        state.campaign_id,
        state.run_memory,
        FromHarnessToTraceToolAppendWriteRunReq(
            kind=TraceKind.WRITE_RUN_MEMORY,
            meta={
                "source": "run.store_run_memory",
                "episode_id": state.run_id,
                "task_id": state.run_id,
                "step": state.step + 1,
            },
            memory=state.run_memory,
        ),
    )
    return {}

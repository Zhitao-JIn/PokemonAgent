"""Working-set and child reads isolate duplicate hierarchy ids by run."""

from pathlib import Path

from _doubles.memory_server import memory_server_context

from pokemon_agent.harness.memory_reads import read_child_memory, read_working_set
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolMemorizeRecord,
    FromHarnessToMemoryToolMemorizeReq,
)
from pokemon_agent.schemas.memory import TaskMemory


def _task(run_id: str) -> TaskMemory:
    return TaskMemory(
        run_id=run_id,
        episode_id="shared-episode",
        task_id="shared-task",
        task_goal_id="goal",
        goal="reach the door",
        termination="goal_done",
        reason="arrived",
        summary_source="llm",
        steps_used=1,
        total_acts=1,
        summary=f"Summary from {run_id}.",
        quality_score=0.5,
        quality_rationale="clear outcome",
        facts=[],
        pointers=[],
        index={"headline": "door", "keys": [], "evidence": []},
    )


def test_working_set_and_child_read_select_the_requested_run(tmp_path: Path) -> None:
    records = [
        FromHarnessToMemoryToolMemorizeRecord(kind="task", payload=_task(run_id).model_dump())
        for run_id in ("r1", "r2")
    ]

    with memory_server_context(tmp_path / "server") as (_capability, memory):
        memory.memorize(FromHarnessToMemoryToolMemorizeReq(records=records))
        working_set = read_working_set(memory, {"episode_id": "shared-episode"}, run_id="r1")
        child = read_child_memory(
            memory,
            {"episode_id": "shared-episode"},
            match=lambda row: row.run_id == "r1" and row.task_id == "shared-task",
        )

    assert [item.payload["run_id"] for item in working_set] == ["r1"]
    assert child is not None and child.payload["run_id"] == "r1"

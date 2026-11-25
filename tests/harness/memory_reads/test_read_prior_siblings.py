"""Prior sibling trees keep every earlier unit under the same parent, regardless of goal."""

from types import SimpleNamespace

from _harness_fixtures.memory import FixtureMemlabTool, _Memory
from langgraph.runtime import Runtime

from pokemon_agent.brain import Goal
from pokemon_agent.harness.task.perceive.retrieve_task_background import read_task_background
from pokemon_agent.harness.task.task_state import TaskState
from pokemon_agent.mcpclient.memlab_notes import unit_scope
from pokemon_agent.schemas.harness.communication import FromHarnessToMemlabToolUnitsNoteReq
from pokemon_agent.schemas.memory import TaskMemory


def _task(
    task_id: str,
    goal: str,
    *,
    episode_id: str = "e1",
    termination: str = "budget_exhausted",
    summary: str = "task 首句。",
) -> TaskMemory:
    return TaskMemory(
        run_id="r1",
        episode_id=episode_id,
        task_goal_id=f"goal-{task_id}",
        task_id=task_id,
        goal=goal,
        termination=termination,
        steps_used=12,
        total_acts=12,
        summary=summary,
        quality_score=0.5,
        quality_rationale="q",
        facts=[],
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
        reason="",
        summary_source="llm",
    )


def _state() -> TaskState:
    return TaskState(
        run_id="r1",
        episode_id="e1",
        task_id="t2",
        goal=Goal(goal_id="goal-t2", goal="去柜台", success_criteria="到达", max_steps=6),
        total_acts=12,
    )


def _runtime(memory: _Memory) -> Runtime:
    memlab = FixtureMemlabTool()
    for item in memory.tasks:
        memlab.units_note(FromHarnessToMemlabToolUnitsNoteReq(campaign_id="default", memory=item))
        memlab.remote.script.append(unit_scope(item, "default"))
    return Runtime(
        context=SimpleNamespace(
            memlab=memlab,
            trace=SimpleNamespace(append=lambda _entry: None),
            config=SimpleNamespace(
                loop=SimpleNamespace(
                    memory_expansion=SimpleNamespace(
                        task=SimpleNamespace(max_rounds=2, max_expanded=3)
                    )
                )
            ),
        )
    )


def test_task_background_keeps_earlier_siblings_and_same_goal_retries() -> None:
    memory = _Memory()
    memory.tasks = [
        _task("t0", "离开房间", termination="goal_done", summary="走到了门口。"),
        _task("t1", "买解毒药", summary="未买到。连续按 a 无进展。"),
        _task("t1-retry", "买解毒药"),
        _task("t2", "去柜台", termination="stalled"),
        _task("foreign", "买解毒药", episode_id="e2"),
    ]

    updates = read_task_background(_state(), _runtime(memory))

    background = updates["task_ctx"].background
    assert [node.memory.task_id for node in background] == ["t0", "t1", "t1-retry"]
    assert all(node.memory.episode_id == "e1" for node in background)
    assert all(node.memory is not None for node in background)
    assert background[1].memory.termination == "budget_exhausted"
    assert background[1].memory.steps_used == 12


def test_task_background_is_empty_for_the_first_task_in_an_episode() -> None:
    memory = _Memory()
    memory.tasks = [_task("t2", "去柜台")]

    updates = read_task_background(_state(), _runtime(memory))

    assert updates["task_ctx"].background == []

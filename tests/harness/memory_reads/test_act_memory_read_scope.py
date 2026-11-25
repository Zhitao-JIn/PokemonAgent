"""ActMemory 工作集只读本 task，并同步缩小读账 refs。"""

from types import SimpleNamespace

from langgraph.runtime import Runtime

from pokemon_agent.brain import Goal
from pokemon_agent.harness.task.perceive.retrieve_act_memories import read_task_working_set
from pokemon_agent.harness.task.task_state import TaskContext, TaskState
from pokemon_agent.schemas.memory import ActMemory


def test_act_working_set_initialization_preserves_the_in_process_entries() -> None:
    observation = ActMemory.Observation(facts={"overlay": "none"}, step=1, scene="")
    memory = ActMemory(
        before=observation,
        after=observation,
        action="up",
        step=1,
        run_id="r1",
        episode_id="e1",
        task_id="t1",
        observations=[],
        outcome=None,
        task_goal_id="",
        before_frame=None,
        after_frame=None,
    )

    state = TaskState(
        run_id="r1",
        episode_id="e1",
        task_id="t1",
        goal=Goal(goal_id="t1", goal="g", success_criteria="c", max_steps=2),
        total_acts=0,
        task_ctx=TaskContext(working_set=[memory]),
    )

    result = read_task_working_set(state, Runtime(context=SimpleNamespace()))

    assert result["task_ctx"].working_set == [memory]
    assert result["task_ctx"].working_loaded

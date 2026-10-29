"""task 背景只在 perceive 首圈读取一次。"""

from types import SimpleNamespace

from _harness_fixtures.memory import SelectorDouble
from langgraph.runtime import Runtime

from pokemon_agent.brain import Task
from pokemon_agent.harness.task.perceive.retrieve_task_background import retrieve_task_background
from pokemon_agent.harness.task.task_state import TaskState


class _Memory:
    def __init__(self) -> None:
        self.index_calls = 0

    def index(self, _req):
        self.index_calls += 1
        return SimpleNamespace(rows=[])

    def expand(self, _req):
        raise AssertionError("empty catalog must not be expanded")


def test_task_background_is_loaded_once_across_perceive_rounds() -> None:
    memory = _Memory()
    runtime = Runtime(context=SimpleNamespace(memory=memory, selector=SelectorDouble()))
    state = TaskState(
        run_id="r1",
        episode_id="e1",
        entry_id="goal1",
        task=Task(task_id="t1", goal="g", success_criteria="c", max_steps=2),
        total_acts=0,
    )

    first = retrieve_task_background(state, runtime)
    state = state.model_copy(update=first)
    second = retrieve_task_background(state, runtime)
    third = retrieve_task_background(state, runtime)

    assert memory.index_calls == 1
    assert state.task_ctx.task_index_loaded
    assert second == third == {}

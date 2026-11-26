"""task 背景只在 perceive 首圈读取一次。"""

from types import SimpleNamespace

from langgraph.runtime import Runtime

from pokemon_agent.brain import Goal
from pokemon_agent.harness.task.perceive.retrieve_task_background import read_task_background
from pokemon_agent.harness.task.task_state import TaskState
from pokemon_agent.schemas.harness.communication import FromHarnessToMemlabToolRetrieveResp


class _Memlab:
    def __init__(self) -> None:
        self.calls = 0

    def retrieve(self, _request):
        self.calls += 1
        return FromHarnessToMemlabToolRetrieveResp(
            commit="test", notes=[], reason="", usage={}, error=None
        )


def test_task_background_is_loaded_once_across_perceive_rounds() -> None:
    memlab = _Memlab()
    runtime = Runtime(
        context=SimpleNamespace(
            memlab=memlab,
            config=SimpleNamespace(
                loop=SimpleNamespace(
                    memory_expansion=SimpleNamespace(
                        task=SimpleNamespace(max_rounds=2, max_expanded=3)
                    )
                )
            ),
            trace=SimpleNamespace(append=lambda _entry: None),
        )
    )
    state = TaskState(
        run_id="r1",
        episode_id="e1",
        task_id="goal1",
        goal=Goal(goal_id="t1", goal="g", success_criteria="c", max_steps=2),
        total_acts=0,
    )

    first = read_task_background(state, runtime)
    state = state.model_copy(update=first)
    second = read_task_background(state, runtime)
    third = read_task_background(state, runtime)

    assert memlab.calls == 1
    assert state.task_ctx.background_loaded
    assert second == third == {}

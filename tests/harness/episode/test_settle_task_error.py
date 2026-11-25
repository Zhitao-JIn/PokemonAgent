"""Episode task-error settlement uses the harness-owned press counter."""

from types import SimpleNamespace

from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY
from _harness_fixtures.memory import FixtureMemlabTool

from pokemon_agent.brain import Goal
from pokemon_agent.errors import BudgetExhausted
from pokemon_agent.harness.episode.act.settle_task_error import settle_task_error
from pokemon_agent.prompt import PromptGateway
from pokemon_agent.schemas.harness import TraceKind
from pokemon_agent.schemas.harness.domain import TaskInput, Termination


class _Trace:
    def __init__(self) -> None:
        self.appended = []

    def append(self, request) -> None:
        self.appended.append(request)


def test_task_error_settlement_uses_press_count_without_reading_trace() -> None:
    trace = _Trace()
    deps = SimpleNamespace(
        prompt_renderer=PromptGateway(DEFAULT_PROMPT_REGISTRY),
        task=SimpleNamespace(
            presses=3,
            trace=trace,
            memlab=FixtureMemlabTool(),
            prompt_renderer=PromptGateway(DEFAULT_PROMPT_REGISTRY),
        ),
        trace=trace,
    )
    task_input = TaskInput(
        run_id="run",
        episode_id="episode",
        goal=Goal(goal_id="goal", goal="目标", success_criteria="完成", max_steps=5),
        task_id="task",
        total_acts=4,
    )

    output = settle_task_error(
        deps,
        task_input,
        BudgetExhausted("task.plan_task", reason="budget_exhausted"),
        source="episode.act",
    )

    assert output.termination is Termination.ERROR
    assert output.steps_used == 3
    assert output.memory.summary_source == "fallback_empty"
    assert trace.appended[0].kind is TraceKind.TASK_ERROR
    assert trace.appended[0].meta["step"] == 4
    assert not hasattr(trace, "read_events")

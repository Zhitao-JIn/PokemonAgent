"""The task scorer aggregates solver-provided times without reading trace artifacts."""

import asyncio
import math

from _efficiency_fixtures import action, event, example_sample, example_stream, frame
from inspect_ai import Task, eval_async
from inspect_ai.dataset import Sample
from inspect_ai.solver import solver
from inspect_ai.util import store_as

from evals.agent_short_goal_run.scorer.stream import RunStream
from evals.agent_short_goal_run.scorer.task_scorer import e2e_scorer
from evals.agent_short_goal_run.solver.record import RunAttemptResult, TaskRunBundle
from pokemon_agent.direct.trace.content import ModelCallContent
from pokemon_agent.schemas.harness import TraceEvent


def _trace_events(run_id: str) -> list[TraceEvent]:
    stream = example_stream(
        frame(),
        event("choose_call", ModelCallContent(input_tokens=100, output_tokens=20)),
        action(),
        frame(map_id=2),
    )
    raw_events = []
    for sequence, item in enumerate(stream.events):
        metadata = item.meta.model_copy(update={"run_id": run_id})
        raw_events.append(
            TraceEvent(
                uuid=f"{run_id}-{sequence}",
                seq=sequence,
                kind=item.kind,
                type=item.type,
                started_at=item.started_at,
                ended_at=item.ended_at,
                meta=metadata.model_dump_json(),
                content=item.content.model_dump_json(),
            )
        )
    return raw_events


@solver
def in_memory_times(times: int):
    """Populate one task-local bundle as the production solver does."""

    async def solve(state, generate):
        del generate
        bundle = store_as(TaskRunBundle)
        bundle.sample_id = "goal"
        bundle.times = times
        bundle.attempts = [
            RunAttemptResult(
                time_index=index,
                run_id=f"run-{index}",
                trace_events=_trace_events(f"run-{index}"),
            )
            for index in range(1, times + 1)
        ]
        return state

    return solve


def replay_task(times: int) -> Task:
    sample = example_sample()
    return Task(
        dataset=[
            Sample(
                input=sample.goal,
                target=sample.success_criteria,
                id=sample.sample_id,
                metadata={
                    "sample_id": sample.sample_id,
                    "eval_sample": sample.model_dump(mode="json"),
                    "times": times,
                },
            )
        ],
        solver=in_memory_times(times),
        scorer=[e2e_scorer(stall_limits=(3, 3), sample_ids=["goal"])],
    )


def test_inspect_scorer_aggregates_all_times_from_memory_only(tmp_path, monkeypatch):
    monkeypatch.setattr(
        RunStream,
        "load",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("scorer read trace files")),
    )

    logs = asyncio.run(
        eval_async(replay_task(times=3), model="mockllm/model", epochs=1, log_dir=str(tmp_path))
    )

    assert logs[0].status == "success"
    assert len(logs[0].results.scores) == 1
    metrics = logs[0].results.scores[0].metrics
    assert metrics["pass_at_k_rate"].value == 1
    assert metrics["pass_at_k_tasks"].value == 1
    assert metrics["expected_run_count"].value == 3
    assert metrics["end_to_end_evaluable_runs"].value == 3
    assert metrics["redline_violation_rate"].value == 0
    assert metrics["redline_evaluable_runs"].value == 3
    assert metrics["mean_act_count"].value == 1
    assert metrics["task_macro_mean_act_count"].value == 1
    assert metrics["ineffective_repeat_rate"].value == 0
    assert metrics["repeat_rate_action_count"].value == 3
    assert metrics["mean_post_completion_act_count"].value == 0
    assert metrics["mean_input_tokens"].value == 100
    assert metrics["mean_output_tokens"].value == 20
    assert metrics["mean_total_tokens"].value == 120
    assert metrics["mean_run_duration_seconds"].value == 6.5
    assert math.isnan(metrics["cost_per_success"].value)

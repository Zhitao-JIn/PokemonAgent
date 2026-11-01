"""The single end-to-end scorer exposes outcome and efficiency metrics from one saved trace."""

import asyncio
import math
from pathlib import Path

from _efficiency_fixtures import action, event, example_sample, example_stream, frame, write_trace
from inspect_ai import Task, eval_async
from inspect_ai.dataset import Sample
from inspect_ai.solver import solver
from inspect_ai.util import store_as

from evals.agent_short_goal_run.scorer.task_scorer import e2e_scorer
from evals.agent_short_goal_run.solver.record import AgentRunRecord
from pokemon_agent.direct.trace.content import ModelCallContent


@solver
def saved_trace(work_dir: str):
    """Expose an existing trace to Inspect; generate is deliberately never called."""

    async def solve(state, generate):
        record = store_as(AgentRunRecord)
        record.run_id, record.work_dir = "run", work_dir
        return state

    return solve


def replay_task(work: Path) -> Task:
    return Task(
        dataset=[
            Sample(
                input="Replay",
                id="goal",
                metadata={"sample_id": "goal", "dataset_version": "test", "k": 3},
            )
        ],
        solver=saved_trace(str(work)),
        scorer=[e2e_scorer(stall_limits=(3, 3))],
    )


def test_inspect_report_aggregates_e2e_and_efficiency_from_the_same_unchanged_trace(
    tmp_path, monkeypatch
):
    work = tmp_path / "saved"
    stream = example_stream(
        frame(),
        event(
            "choose_call",
            ModelCallContent(
                input_tokens=100,
                output_tokens=20,
                cached_tokens=40,
                reasoning_tokens=5,
            ),
        ),
        action(),
        frame(map_id=2),
    )
    write_trace(work / "trace", stream)
    trace_files_before = sorted(path.name for path in (work / "trace").glob("*.json"))
    monkeypatch.setattr(
        "evals.agent_short_goal_run.scorer.task_scorer.load_samples", lambda _: [example_sample()]
    )

    logs = asyncio.run(
        eval_async(
            replay_task(work), model="mockllm/model", epochs=2, log_dir=str(tmp_path / "report")
        )
    )

    assert logs[0].status == "success"
    assert len(logs[0].results.scores) == 1
    metrics = logs[0].results.scores[0].metrics
    assert metrics["pass_at_k_rate"].value == 1
    assert metrics["pass_at_k_tasks"].value == 1
    assert metrics["end_to_end_evaluable_runs"].value == 2
    assert metrics["redline_violation_rate"].value == 0
    assert metrics["redline_evaluable_runs"].value == 2
    assert metrics["mean_act_count"].value == 1
    assert metrics["ineffective_repeat_rate"].value == 0
    assert metrics["repeat_rate_action_count"].value == 2
    assert metrics["mean_post_completion_act_count"].value == 0
    assert metrics["mean_model_calls"].value == 1
    assert metrics["mean_input_tokens"].value == 100
    assert metrics["mean_output_tokens"].value == 20
    assert metrics["mean_total_tokens"].value == 120
    assert metrics["token_usage_measured_runs"].value == 2
    assert metrics["duration_measured_runs"].value == 2
    assert math.isnan(metrics["cost_per_success"].value)
    assert sorted(path.name for path in (work / "trace").glob("*.json")) == trace_files_before

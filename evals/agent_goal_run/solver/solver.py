"""Run each task's independent times in the solver and pass their evidence to scorers."""

from __future__ import annotations

import asyncio
import json
from contextlib import ExitStack
from pathlib import Path

from inspect_ai.event import InfoEvent
from inspect_ai.log._transcript import transcript as sample_transcript
from inspect_ai.solver import Generate, Solver, TaskState, solver
from inspect_ai.util import store_as

from evals.agent_goal_run.dataset import EvalSample
from evals.agent_goal_run.dataset.loader import load_samples
from evals.agent_goal_run.scorer.stream import RunStream
from evals.agent_goal_run.solver.record import (
    RunAttemptResult,
    TaskRunBundle,
)
from evals.agent_goal_run.solver.run_process import (
    _run_time,
    _service_options,
)
from evals.agent_goal_run.solver.runner.one import run_id_for
from evals.agent_goal_run.solver.transcript import replay_into_transcript
from evals.common.budget import derive_sample_budget, sample_timeout
from evals.common.shared_memory import current_shared_memory, shared_memory_service
from evals.runconfig import load_config

__all__ = [
    "Generate",
    "Solver",
    "TaskState",
    "run_k_solver",
    "run_one_solver",
    "run_id_for",
    "solver",
]


def _replay_attempts(
    attempts: list[RunAttemptResult], models: dict[str, str], backend: str
) -> None:
    """Replay collected events in stable time order after concurrent runs finish."""
    transcript = sample_transcript()
    for attempt in attempts:
        if attempt.invalid or not attempt.trace_events:
            transcript._event(
                InfoEvent(
                    source="agent_goal_run",
                    data={
                        "time_index": attempt.time_index,
                        "invalid": attempt.invalid,
                        "error": attempt.error,
                    },
                )
            )
            continue
        stream = RunStream.from_trace_events(attempt.trace_events, attempt.run_id, "main")
        replay_into_transcript(stream, models)


async def _collect_times(
    *,
    sample: EvalSample,
    report_root: Path,
    semaphore: asyncio.Semaphore,
    run_config_path: str,
    models: dict[str, str],
    timeout: int,
    trace_backend: str,
    version: str,
    budget: dict[str, int],
    times: int,
    ignore_initial_memory: bool,
    shared_memory: tuple[str, str],
) -> list[RunAttemptResult]:
    """Schedule a task's isolated repetitions under its configured concurrency limit."""

    async def run_limited(time_index: int) -> RunAttemptResult:
        async with semaphore:
            return await _run_time(
                time_index=time_index,
                sample=sample,
                report_dir=report_root,
                run_config_path=run_config_path,
                models=models,
                timeout=timeout,
                trace_backend=trace_backend,
                version=version,
                budget=budget,
                service_options={
                    **_service_options(sample, version, ignore_initial_memory),
                    "shared_memory_url": shared_memory[0],
                    "shared_memory_secret": shared_memory[1],
                },
            )

    return await asyncio.gather(*(run_limited(index) for index in range(1, times + 1)))


async def _solve_task(
    state: TaskState,
    *,
    report_root: Path,
    semaphore: asyncio.Semaphore,
    run_config_path: str,
    models: dict[str, str],
    timeout: int,
    times: int,
    trace_backend: str,
    version: str,
    transcript: bool,
    ignore_initial_memory: bool,
    budget_config: dict[str, object] | None,
    shared_memory: tuple[str, str],
) -> TaskState:
    """Collect all times, store their bundle, and optionally replay the trace transcript."""
    sample_id = str(state.metadata["sample_id"])
    sample = next(item for item in load_samples(version) if item.sample_id == sample_id)
    limits = budget_config or load_config()
    attempts = await _collect_times(
        sample=sample,
        report_root=report_root,
        semaphore=semaphore,
        run_config_path=run_config_path,
        models=models,
        timeout=sample_timeout(sample, limits),
        trace_backend=trace_backend,
        version=version,
        budget=derive_sample_budget(sample, limits),
        times=times,
        ignore_initial_memory=ignore_initial_memory,
        shared_memory=shared_memory,
    )
    bundle = store_as(TaskRunBundle)
    bundle.sample_id, bundle.times, bundle.attempts = sample_id, times, attempts
    state.output.completion = json.dumps(
        [
            {
                "time_index": item.time_index,
                "run_id": item.run_id,
                "status": _attempt_status(item),
            }
            for item in attempts
        ],
        ensure_ascii=False,
    )
    if transcript:
        _replay_attempts(attempts, models, trace_backend)
    return state


def _attempt_status(attempt: RunAttemptResult) -> str:
    """Give Inspect's completion text a concise per-time state summary."""
    if attempt.invalid == "timeout":
        return "timeout"
    if attempt.invalid:
        return "invalid"
    if attempt.error or attempt.evidence_error:
        return "error"
    return "collected"


@solver
def run_k_solver(
    *,
    report_dir: str,
    run_config_path: str,
    models: dict[str, str],
    timeout: int,
    times: int,
    times_parallelism: int,
    trace_backend: str = "local",
    version: str = "v1",
    transcript: bool = True,
    ignore_initial_memory: bool = False,
    budget_config: dict[str, object] | None = None,
) -> Solver:
    """Run k isolated times per task and put the complete result bundle in task state."""
    if times < 1:
        raise ValueError(f"times must be at least 1, received {times}")
    if not 1 <= times_parallelism <= times:
        raise ValueError("times_parallelism must be between 1 and times")
    report_root = Path(report_dir)

    async def solve(state: TaskState, generate: Generate) -> TaskState:
        del generate
        semaphore = asyncio.Semaphore(times_parallelism)

        async def run(shared_memory: tuple[str, str]) -> TaskState:
            return await _solve_task(
                state,
                report_root=report_root,
                semaphore=semaphore,
                run_config_path=run_config_path,
                models=models,
                timeout=timeout,
                times=times,
                trace_backend=trace_backend,
                version=version,
                transcript=transcript,
                ignore_initial_memory=ignore_initial_memory,
                budget_config=budget_config,
                shared_memory=shared_memory,
            )

        bound = current_shared_memory()
        if bound is not None:
            return await run(bound)
        stack = ExitStack()
        entering = asyncio.create_task(
            asyncio.to_thread(stack.enter_context, shared_memory_service())
        )
        try:
            shared_memory = await asyncio.shield(entering)
            return await run(shared_memory)
        finally:
            if not entering.done():
                await asyncio.shield(entering)
            await asyncio.shield(asyncio.to_thread(stack.close))

    return solve


def run_one_solver(
    *,
    report_dir: str,
    run_config_path: str,
    models: dict[str, str],
    timeout: int,
    trace_backend: str = "local",
    version: str = "v1",
    transcript: bool = True,
    ignore_initial_memory: bool = False,
    budget_config: dict[str, object] | None = None,
) -> Solver:
    """Build the same solver path with one time for isolated worker tests."""
    return run_k_solver(
        report_dir=report_dir,
        run_config_path=run_config_path,
        models=models,
        timeout=timeout,
        times=1,
        times_parallelism=1,
        trace_backend=trace_backend,
        version=version,
        transcript=transcript,
        ignore_initial_memory=ignore_initial_memory,
        budget_config=budget_config,
    )

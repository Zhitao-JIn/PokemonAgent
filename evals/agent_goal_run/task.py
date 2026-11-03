"""Assemble the Inspect task that runs each sample's configured times."""

from __future__ import annotations

import os

from inspect_ai import Task, task

from evals.agent_goal_run.task_setup import (
    _build_task,
    _prepare_task,
    _resolve_task_options,
    _select,
    write_run_config,
)
from evals.runconfig import load_config
from pokemon_agent.env import load_env_file

__all__ = ["agent_goal_run", "_select", "write_run_config"]


@task
def agent_goal_run(
    config_path: str | None = None,
    profile: str | None = None,
    version: str | None = None,
    split: str | None = None,
    samples: list[str] | None = None,
    timeout: int | None = None,
    log_dir: str | None = None,
    trace_backend: str | None = None,
    transcript: bool = True,
    grader_model: str | None = None,
    prompt_registry: str | None = None,
    times: int | None = None,
    times_parallelism: int | None = None,
    baseline_epoch: int = 1,
) -> Task:
    """Run each task's configured times and score their in-memory bundle once.

    `grader_model=None` keeps the optional result grader disabled. The task scorer receives typed
    trace events from solver state and does not open run or trace files.
    """
    config = load_config(config_path, profile=profile)
    load_env_file()
    os.environ.setdefault("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    options = _resolve_task_options(
        config,
        version=version,
        split=split,
        samples=samples,
        timeout=timeout,
        log_dir=log_dir,
        trace_backend=trace_backend,
        transcript=transcript,
        grader_model=grader_model,
        prompt_registry=prompt_registry,
        times=times,
        times_parallelism=times_parallelism,
    )
    return _build_task(_prepare_task(options, baseline_epoch))

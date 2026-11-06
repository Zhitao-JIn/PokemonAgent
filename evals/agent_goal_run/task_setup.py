"""Prepare reproducible Inspect task settings for one short-evaluation epoch."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from inspect_ai import Task

from evals.agent_goal_run.bridge import samples_to_dataset
from evals.agent_goal_run.dataset import EvalSample, load
from evals.agent_goal_run.scorer import RULES
from evals.agent_goal_run.scorer.result_grade import llm_task_completion_scorer
from evals.agent_goal_run.scorer.task_scorer import e2e_scorer
from evals.agent_goal_run.solver.solver import run_k_solver
from evals.common.budget import derive_sample_budget
from evals.common.overlay import eval_overlay, write_overlay
from evals.runconfig import (
    ResultGraderConfig,
    resolve_grader,
    resolve_model_thinking,
    resolve_models,
)
from pokemon_agent.settings import load_config as load_app_config


def write_run_config(report_dir: str | Path, overlay: Mapping[str, object]) -> tuple[Path, str]:
    """将本次评测的 settings 覆盖层落成唯一文件，并在派 worker 前验证它能与保底合并。"""
    path, digest = write_overlay(Path(report_dir).resolve() / "run_config.json", overlay)
    load_app_config(path)
    return path, digest


def _select(
    samples: list[EvalSample], split: str | None, ids: list[str] | None
) -> list[EvalSample]:
    """按切分与 id 过滤（给了 id 就只跑这些，顺序照数据集）。"""
    chosen = [s for s in samples if split is None or s.split == split]
    if ids:
        missing = set(ids) - {s.sample_id for s in chosen}
        assert not missing, f"数据集里没有这些样本：{sorted(missing)}"
        chosen = [s for s in chosen if s.sample_id in ids]
    return chosen


def _result_grader(
    evaluation_models: Mapping[str, object], grader_model: str | None
) -> ResultGraderConfig | None:
    """缺省关闭独立模型评分；显式型号沿用评分配置，none 仍关闭。"""
    if grader_model is None:
        return None
    return resolve_grader(evaluation_models, grader_model)


@dataclass(frozen=True)
class _TaskSetup:
    """Resolved inputs shared by the solver, scorer and Inspect task metadata."""

    config: dict[str, object]
    version: str
    split: str | None
    chosen: list[EvalSample]
    timeout: int
    report_dir: str
    trace_backend: str
    prompt_registry: str | None
    transcript: bool
    models: dict[str, str]
    model_thinking: dict[str, bool]
    grader: ResultGraderConfig | None
    times: int
    times_parallelism: int
    baseline_epoch: int
    run_config_path: Path
    run_config_sha256: str
    stall_limits: tuple[int, int]


@dataclass(frozen=True)
class _TaskOptions:
    """Normalized task inputs before creating this epoch's files."""

    config: dict[str, object]
    version: str
    split: str | None
    chosen: list[EvalSample]
    timeout: int
    report_dir: str
    trace_backend: str
    prompt_registry: str | None
    transcript: bool
    models: dict[str, str]
    model_thinking: dict[str, bool]
    grader: ResultGraderConfig | None
    times: int
    times_parallelism: int


def _write_baseline_context(
    run_config_path: Path,
    *,
    config: dict[str, object],
    models: dict[str, str],
    model_thinking: dict[str, bool],
    chosen: list[EvalSample],
    times: int,
    times_parallelism: int,
    baseline_epoch: int,
    timeout: int,
    trace_backend: str,
    prompt_registry: str | None,
    run_config_sha256: str,
) -> None:
    """Write reproducibility inputs beside the Inspect output for this epoch."""
    payload = {
        "run_config_path": str(run_config_path),
        "run_config_sha256": run_config_sha256,
        "models": models,
        "model_thinking": model_thinking,
        "sample_ids": [sample.sample_id for sample in chosen],
        "times": times,
        "times_parallelism": times_parallelism,
        "baseline_epoch": baseline_epoch,
        "timeout": timeout,
        "sample_budgets": {
            sample.sample_id: derive_sample_budget(sample, config) for sample in chosen
        },
        "trace_backend": trace_backend,
        "prompt_registry": prompt_registry,
    }
    run_config_path.parent.joinpath("baseline_context.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _resolve_times(
    config: dict[str, object], times: int | None, parallelism: int | None
) -> tuple[int, int]:
    """Resolve and validate task-local repetition and concurrency counts."""
    times = int(config["times"]) if times is None else times
    parallelism = (
        int(config.get("times_parallelism", times)) if parallelism is None else parallelism
    )
    if times < 1:
        raise ValueError(f"times 必须至少为 1，收到 {times}")
    if not 1 <= parallelism <= times:
        raise ValueError("times_parallelism 必须介于 1 与 times 之间")
    return times, parallelism


def _resolve_task_options(
    config: dict[str, object],
    *,
    version: str | None,
    split: str | None,
    samples: list[str] | None,
    timeout: int | None,
    log_dir: str | None,
    trace_backend: str | None,
    transcript: bool,
    grader_model: str | None,
    prompt_registry: str | None,
    times: int | None,
    times_parallelism: int | None,
) -> _TaskOptions:
    """Normalize overrides and select the task set for one epoch."""
    version = version or str(config["version"])
    times, times_parallelism = _resolve_times(config, times, times_parallelism)
    config["times"], config["times_parallelism"] = times, times_parallelism
    split = split if split is not None else (str(config["split"]) if config["split"] else None)
    sample_ids = (
        samples if samples is not None else [str(item) for item in config.get("samples", [])]
    )
    timeout = int(config["budget"]["wall_clock_s"]) if timeout is None else timeout
    report_dir = log_dir or str(config["log_dir"])
    trace_backend = trace_backend or str(config.get("trace_backend", "local"))
    prompt_registry = prompt_registry or (
        str(config["prompt_registry"]) if config.get("prompt_registry") else None
    )
    chosen = _select(load(version, rule_ids=set(RULES)), split, sample_ids)
    return _TaskOptions(
        config=config,
        version=version,
        split=split,
        chosen=chosen,
        timeout=timeout,
        report_dir=report_dir,
        trace_backend=trace_backend,
        prompt_registry=prompt_registry,
        transcript=transcript,
        models=resolve_models(config.get("models", {})),
        model_thinking=resolve_model_thinking(config),
        grader=_result_grader(config["evaluation_models"], grader_model),
        times=times,
        times_parallelism=times_parallelism,
    )


def _prepare_task(options: _TaskOptions, baseline_epoch: int) -> _TaskSetup:
    """Write the epoch settings and return the fully resolved Inspect task setup."""
    effective_config = dict(options.config)
    overlay_config = {
        **effective_config,
        "trace_backend": options.trace_backend,
        "model_thinking": options.model_thinking,
    }
    if options.prompt_registry is not None:
        overlay_config["prompt_registry"] = options.prompt_registry
    overlay = eval_overlay(overlay_config)
    run_config_path, run_config_sha256 = write_run_config(options.report_dir, overlay)
    app_config = load_app_config(run_config_path).config
    _write_baseline_context(
        run_config_path,
        config=effective_config,
        models=options.models,
        model_thinking=options.model_thinking,
        chosen=options.chosen,
        times=options.times,
        times_parallelism=options.times_parallelism,
        baseline_epoch=baseline_epoch,
        timeout=options.timeout,
        trace_backend=options.trace_backend,
        prompt_registry=options.prompt_registry,
        run_config_sha256=run_config_sha256,
    )
    return _TaskSetup(
        config=effective_config,
        version=options.version,
        split=options.split,
        chosen=options.chosen,
        timeout=options.timeout,
        report_dir=options.report_dir,
        trace_backend=options.trace_backend,
        prompt_registry=options.prompt_registry,
        transcript=options.transcript,
        models=options.models,
        model_thinking=options.model_thinking,
        grader=options.grader,
        times=options.times,
        times_parallelism=options.times_parallelism,
        baseline_epoch=baseline_epoch,
        run_config_path=run_config_path,
        run_config_sha256=run_config_sha256,
        stall_limits=(app_config.loop.episode_stall_limit, app_config.loop.run_stall_limit),
    )


def _build_task(setup: _TaskSetup) -> Task:
    """Wire the resolved epoch settings into Inspect's one-epoch task."""
    sample_ids = [sample.sample_id for sample in setup.chosen]
    scorers = [
        e2e_scorer(stall_limits=setup.stall_limits, sample_ids=sample_ids),
    ]
    if setup.grader is not None:
        scorers.append(llm_task_completion_scorer(setup.grader))
    return Task(
        dataset=samples_to_dataset(setup.chosen, setup.times),
        epochs=1,
        solver=run_k_solver(
            report_dir=setup.report_dir,
            run_config_path=str(setup.run_config_path),
            models=setup.models,
            timeout=setup.timeout,
            times=setup.times,
            times_parallelism=setup.times_parallelism,
            trace_backend=setup.trace_backend,
            version=setup.version,
            transcript=setup.transcript,
            ignore_initial_memory=bool(setup.config["ignore_initial_memory"]),
            budget_config=setup.config,
        ),
        scorer=scorers,
        metadata={
            "dataset_version": setup.version,
            "split": setup.split,
            "timeout": setup.timeout,
            "trace_backend": setup.trace_backend,
            "prompt_registry": setup.prompt_registry,
            "transcript": setup.transcript,
            "models": setup.models,
            "model_thinking": setup.model_thinking,
            "stall_limits": list(setup.stall_limits),
            "sample_ids": sample_ids,
            "times": setup.times,
            "times_parallelism": setup.times_parallelism,
            "baseline_epoch": setup.baseline_epoch,
            "run_config_path": str(setup.run_config_path),
            "run_config_sha256": setup.run_config_sha256,
        },
    )


__all__ = ["write_run_config"]

"""Run one isolated task time and collect its typed output and trace."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager, suppress
from pathlib import Path

from evals.agent_goal_run.dataset import EvalSample
from evals.agent_goal_run.scorer.stream import RunStream
from evals.agent_goal_run.solver.record import RunAttemptResult, RunOneRecord, RunOneRequest
from evals.agent_goal_run.solver.runner.one import run_id_for
from evals.common.eval_services import eval_services
from evals.common.memlab_instance import memlab_instance
from evals.common.overlay import write_overlay
from evals.common.shared_memory import SECRET_ENV, URL_ENV, eval_memory_space
from evals.paths import REPO_ROOT


def work_dir_of(report_dir: str | Path, sample_id: str, time_index: int) -> Path:
    """Return the isolated directory for one task repetition."""
    return Path(report_dir) / "runs" / f"{sample_id}#t{time_index}"


def _service_options(
    sample: EvalSample, version: str, ignore_initial_memory: bool
) -> dict[str, object]:
    """Build a fresh isolated service configuration for one time."""
    options: dict[str, object] = {
        "world": True,
        "memory": True,
        "knowledge_source": REPO_ROOT / "memory" / "knowledge_memory",
        "export_env": False,
    }
    if sample.initial_memory is not None and not ignore_initial_memory:
        options["memory_seed"] = (
            REPO_ROOT
            / "evals"
            / "agent_goal_run"
            / "dataset"
            / version
            / sample.initial_memory.path
        )
    if sample.knowledge_exclude_topics:
        options["knowledge_exclude_topics"] = sample.knowledge_exclude_topics
    return options


def _read_attempt(
    *, time_index: int, work: Path, run_id: str, backend: str, invalid: str = ""
) -> RunAttemptResult:
    """Collect one worker's typed result and trace events for the scorer."""
    attempt = RunAttemptResult(time_index=time_index, run_id=run_id, work_dir=str(work))
    record_file = work / "run.json"
    if record_file.is_file() and not invalid:
        saved = RunOneRecord.model_validate_json(record_file.read_text(encoding="utf-8"))
        attempt.run_id = saved.run_id
        attempt.invalid, attempt.error = saved.invalid, saved.error
    else:
        attempt.invalid = invalid or "run-one 未生成 run.json"
    result_file = work / "run_result.json"
    if result_file.is_file():
        attempt.run_result = result_file.read_text(encoding="utf-8")
    trace_root = work / "trace"
    if trace_root.is_dir():
        try:
            attempt.trace_events = RunStream.read_trace_events(
                trace_root, attempt.run_id, branch="main", backend=backend
            )
        except (OSError, ValueError, RuntimeError) as exc:
            attempt.evidence_error = f"{type(exc).__name__}: {exc}"
    return attempt


async def _run_time(
    *,
    time_index: int,
    sample: EvalSample,
    report_dir: Path,
    run_config_path: str,
    models: dict[str, str],
    timeout: int,
    trace_backend: str,
    version: str,
    budget: dict[str, int],
    service_options: dict[str, object],
) -> RunAttemptResult:
    """Run one isolated time, then collect its typed output and trace."""
    run_id = run_id_for(sample.sample_id, time_index)
    work = work_dir_of(report_dir, sample.sample_id, time_index)
    request = RunOneRequest(
        work_dir=str(work),
        run_config_path=run_config_path,
        sample_id=sample.sample_id,
        time_index=time_index,
        models=models,
        trace_backend=trace_backend,
        version=version,
        effective_budget=budget,
    )
    invalid, error = await _run_worker(request, timeout, service_options)
    if error:
        return RunAttemptResult(
            time_index=time_index,
            run_id=run_id,
            error=error,
            work_dir=str(work),
        )
    return _read_attempt(
        time_index=time_index,
        work=work,
        run_id=run_id,
        backend=trace_backend,
        invalid=invalid,
    )


async def _run_worker(
    request: RunOneRequest, timeout: int, service_options: dict[str, object]
) -> tuple[str, str]:
    """Run one worker in an isolated service context and return invalid/error status."""
    stack = ExitStack()
    service_options = {**service_options, "work_dir": Path(request.work_dir).resolve()}
    entering = asyncio.create_task(
        asyncio.to_thread(stack.enter_context, _worker_services(service_options))
    )
    entered = False
    invalid, error = "", ""
    try:
        service_environment = await asyncio.shield(entering)
        entered = True
        memory_space = service_environment.pop("memory_space")
        memlab_url = service_environment.pop("memlab_server_url")
        worker_request = _request_with_memory_space(request, memory_space, memlab_url)
        worker_environment = {
            key: value for key, value in os.environ.items() if key not in {SECRET_ENV, URL_ENV}
        }
        worker = asyncio.create_task(
            asyncio.to_thread(
                subprocess.run,
                [sys.executable, "-m", "evals.agent_goal_run.solver.worker"],
                input=worker_request.model_dump_json().encode(),
                cwd=str(REPO_ROOT),
                timeout=timeout,
                check=False,
                env={**worker_environment, **service_environment},
            )
        )
        try:
            await asyncio.shield(worker)
        except asyncio.CancelledError:
            with suppress(OSError, RuntimeError, subprocess.TimeoutExpired):
                await asyncio.shield(worker)
            raise
    except subprocess.TimeoutExpired:
        invalid = "timeout"
    except (OSError, RuntimeError, TimeoutError, ValueError) as exc:
        error = f"{type(exc).__name__}: {exc}"
    except asyncio.CancelledError:
        if not entered:
            try:
                await asyncio.shield(entering)
                entered = True
            except (OSError, RuntimeError, TimeoutError):
                pass
        raise
    finally:
        if entered:
            await asyncio.shield(asyncio.to_thread(stack.close))
    return invalid, error


def _request_with_memory_space(
    request: RunOneRequest, memory_space: str, memlab_url: str
) -> RunOneRequest:
    """Write the created evaluation space into the worker's run configuration."""
    work = Path(request.work_dir)
    if not work.is_absolute():
        work = REPO_ROOT / work
    work.mkdir(parents=True, exist_ok=True)

    run_config = Path(request.run_config_path)
    if not run_config.is_absolute():
        run_config = REPO_ROOT / run_config
    overlay = json.loads(run_config.read_text(encoding="utf-8"))
    if not isinstance(overlay, dict):
        raise ValueError("run config overlay must be a JSON object")
    services = overlay.setdefault("services", {})
    if not isinstance(services, dict):
        raise ValueError("run config services overlay must be a JSON object")
    services["memory_space"] = memory_space
    services["memlab_server_url"] = memlab_url
    services["memlab_token_env"] = "MEMLAB_TOKEN"
    worker_config, _digest = write_overlay(work / "config-worker.json", overlay)
    return request.model_copy(update={"run_config_path": str(worker_config)})


@contextmanager
def _worker_services(options: dict[str, object]) -> Iterator[dict[str, str]]:
    """同时管理一次运行的独立 world 与共享 memory 空间。"""
    with ExitStack() as stack:
        memory = stack.enter_context(eval_memory_space(options))
        world = stack.enter_context(eval_services(world=True, memory=False, export_env=False))
        work = Path(options["work_dir"])
        executable = str(
            options.get("memlab_executable") or os.getenv("MEMLAB_EXECUTABLE", "memlab")
        )
        instance = stack.enter_context(
            memlab_instance(
                REPO_ROOT / "memlab_service.yaml",
                work,
                command=(executable,),
                seed=options.get("memory_seed"),
                export_memory_dir=options.get("export_memory_dir"),
                search_enabled=True,
                knowledge_source=options["knowledge_source"],
                knowledge_exclude_topics=options.get("knowledge_exclude_topics", ()),
            )
        )
        yield {**world, **memory, "memlab_server_url": instance.url, "MEMLAB_TOKEN": instance.token}


__all__ = ["_read_attempt", "_run_time", "_service_options", "work_dir_of"]

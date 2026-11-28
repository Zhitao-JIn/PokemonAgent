"""Run repeated background selections through the harness and its trace."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING

import yaml
from dotenv import dotenv_values

from evals.common.memlab_instance import memlab_instance
from pokemon_agent.direct.interface import MemlabToolPort, TraceToolPort
from pokemon_agent.direct.trace import TraceTool, parse
from pokemon_agent.direct.trace.content import ReadSelectionContent
from pokemon_agent.harness.memory_reads import BackgroundScope, retrieve_background
from pokemon_agent.mcpclient import McpClient, MemlabMcpTool, MemlabTool, mcp_endpoint
from pokemon_agent.schemas.harness import TraceKind
from scripts.convert_memory_seeds import load_seed

from .cost import ModelTurn, measure_select, read_model_turns
from .faults import stop_for_fault
from .report import (
    Attempt,
    ReportHeader,
    SelectionReport,
    build_report,
    content_hash,
    copy_memlab_evidence,
    read_memlab_diagnostics,
    record_attempt,
    write_report,
)
from .schemas import LiveSettings as LiveSettings
from .schemas import NoteIdentity
from .status import build_observation
from .treatment import tree_hash, wiki_hash

if TYPE_CHECKING:
    from .verify_dataset import DatasetCase

MODEL = "claude-haiku-5-5"
REPEATS = 3
PRICE_PER_MILLION = (0.10, 0.50)
TRIAL_CASES = (
    "run-s1-brock",
    "run-s4-misty-cash",
    "episode-b2-tower",
    "task-s3-doll-counter",
    "task-b1-brock-fight",
)
SELECT_TIMEOUT_S = 1500


@dataclass(frozen=True)
class SelectionRun:
    attempts: tuple[Attempt, ...]
    stop_reason: str | None


def _select(
    case: DatasetCase,
    repeat_index: int,
    step: int,
    trace: TraceToolPort,
    memlab: MemlabToolPort,
    header: ReportHeader,
    ledger: Callable[[], Sequence[ModelTurn]],
    ledger_offset: int,
    identities: Sequence[NoteIdentity],
) -> tuple[Attempt, Sequence[ModelTurn]]:
    task = case.task
    metadata = {
        "source": "pc0",
        "episode_id": task.episode_id or "",
        "task_id": task.task_id,
        "step": step,
    }
    notes = retrieve_background(
        memlab,
        trace,
        level=task.level,
        situation=task.situation,
        max_notes=task.max_notes,
        scope=BackgroundScope(
            task.campaign_id, task.run_id, task.episode_id or "", task.scope_task_id or ""
        ),
        meta=metadata,
    )
    [event] = [
        parse(row)
        for row in trace.read_events(meta=metadata)
        if row.kind == TraceKind.READ_SELECTION
    ]
    content = event.content
    assert isinstance(content, ReadSelectionContent)
    observation = build_observation(event, notes, library_notes=identities)
    turns = ledger()[ledger_offset:]
    usage = content.usage or {}
    cost = measure_select(
        task.task_id,
        repeat_index,
        event.ended_at - event.started_at,
        turns,
        usage,
        prices_per_million=PRICE_PER_MILLION,
    )
    return record_attempt(case, observation, cost, header, usage, content.error), turns


def run_selections(
    cases: Sequence[DatasetCase],
    memlab: MemlabToolPort,
    trace: TraceToolPort,
    header: ReportHeader,
    *,
    budget_usd: float,
    ledger: Callable[[], Sequence[ModelTurn]],
    identities: Sequence[NoteIdentity] = (),
) -> SelectionRun:
    """Retain all trace-backed attempts and stop before sending another over-limit select."""
    attempts: list[Attempt] = []
    spent = Decimal("0")
    budget = Decimal(str(budget_usd))
    if budget <= 0:
        raise ValueError("budget_usd must be positive")
    offset = len(ledger())
    assert offset == 0, "each run requires an isolated model ledger"
    for case in cases:
        for index in range(REPEATS):
            attempt, turns = _select(
                case,
                index,
                len(attempts) + 1,
                trace,
                memlab,
                header,
                ledger,
                offset,
                identities,
            )
            attempts.append(attempt)
            offset += len(turns)
            spent += Decimal(str(attempt.cost.cost_usd or 0))
            reason = stop_for_fault(attempt.error, turns, header.model)
            if reason is not None:
                return SelectionRun(tuple(attempts), reason)
            if spent >= budget:
                return SelectionRun(tuple(attempts), f"runner spend limit: USD {spent}")
    return SelectionRun(tuple(attempts), None)


@contextmanager
def _model_environment(dotenv: Path) -> Iterator[None]:
    """Read the dedicated key from disk and keep both SDK overrides out of the child."""
    key = dotenv_values(dotenv, interpolate=False).get("ANTHROPIC_API_KEY")
    if not key:
        raise ValueError("ANTHROPIC_API_KEY is missing from the project .env")
    names = ("ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN")
    previous = {name: os.environ.pop(name, None) for name in names}
    os.environ["ANTHROPIC_API_KEY"] = key
    try:
        yield
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def _config_for_live(settings: LiveSettings) -> Path:
    """Create the service configuration under .tmp/pc0 without changing the source YAML."""
    try:
        source = settings.base_config.read_bytes()
        config = yaml.safe_load(source)
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as error:
        raise ValueError(
            f"cannot read or parse Memlab config {settings.base_config.name}"
        ) from error
    if not isinstance(config, dict) or not all(isinstance(key, str) for key in config):
        raise ValueError(
            f"Memlab config {settings.base_config.name} must have a mapping at its root"
        )
    if settings.memlab_config is None or sha256(source).hexdigest() != settings.memlab_config.get(
        "source_sha256"
    ):
        raise ValueError("Memlab config changed after CLI validation")
    config = deepcopy(config)
    config.setdefault("llm", {})["spend_limit_usd"] = settings.service_limit_usd
    config_path = settings.output / "memlab-base.yaml"
    config_path.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
    return config_path


def _header(
    settings: LiveSettings,
    case: DatasetCase,
    library: Path,
) -> ReportHeader:
    module = Path(__file__).resolve().parent
    memlab_source = settings.memlab.parents[2] / "src" / "memlab"
    prompts = memlab_source / "retrieve" / "prompts"
    harness_source = Path(retrieve_background.__code__.co_filename)
    files = settings.treatment_files
    scorer_files = ("scorer.py", "metrics.py", "sources.py")
    return ReportHeader(
        dataset_version=settings.dataset.name,
        base_library_hash=content_hash(
            library / name for name in ("library.json", "events.jsonl", "notes.jsonl")
        ),
        wiki_hash=wiki_hash(files) if files is not None else "none",
        tree_hash=tree_hash(files) if files is not None else "unrecorded",
        memlab_config=dict(settings.memlab_config or {}),
        scorer_version=content_hash(module / name for name in scorer_files),
        memlab_version=case.library.contract_version,
        prompt_version=content_hash(
            [
                prompts / "retrieval_system.md",
                prompts / "retrieval_task.md",
                harness_source,
            ]
        ),
        model=MODEL,
        date=datetime.now().astimezone().date(),
    )


def _live_select(
    settings: LiveSettings,
    config: Path,
    library: Path,
    cases: Sequence[DatasetCase],
    header: ReportHeader,
    target_selects: int,
) -> SelectionReport:
    output = settings.output
    trace = TraceTool.build(run_id=output.name, trace_root=output / "trace")
    evidence = output / "memlab-data-copy"
    with (
        _model_environment(settings.dotenv),
        memlab_instance(config, output, command=(str(settings.memlab),)) as instance,
    ):
        client = McpClient(
            mcp_endpoint(instance.url),
            SELECT_TIMEOUT_S,
            headers={"Authorization": f"Bearer {instance.token}"},
        )
        client.start()
        try:
            remote = MemlabMcpTool(client)
            load_seed(library, remote)
            identities = [
                NoteIdentity(id=f"units/{note.scope}/note.md", scope=note.scope)
                for note in cases[0].notes
            ]
            result = run_selections(
                cases,
                MemlabTool(remote),
                trace,
                header,
                budget_usd=settings.runner_limit_usd,
                ledger=lambda: read_model_turns(instance.data_root / "ledger" / "llm.jsonl"),
                identities=identities,
            )
        finally:
            client.stop()
        report = build_report(
            header,
            result.attempts,
            cases,
            target_selects=target_selects,
            stop_reason=result.stop_reason,
        )
        write_report(output, report, result.attempts)
        copy_memlab_evidence(instance.data_root, evidence)
    return report


def run_live(settings: LiveSettings) -> SelectionReport:
    """Open one isolated service, seed once, and preserve evidence before cleanup."""
    from .verify_dataset import verify_dataset

    if settings.memlab_config is None:
        raise ValueError("run_live requires a CLI-validated Memlab config")
    temporary = Path(__file__).resolve().parents[2] / ".tmp" / "pc0"
    if not settings.output.resolve().is_relative_to(temporary.resolve()):
        raise ValueError("live output must be inside the worktree .tmp/pc0")
    dataset = verify_dataset(settings.dataset, strict_audit=True)
    cases = dataset.cases
    if settings.trial:
        by_id = {case.task.task_id: case for case in cases}
        cases = tuple(by_id[task_id] for task_id in TRIAL_CASES)
    library = settings.dataset / "libraries" / cases[0].library.id
    header = _header(settings, cases[0], library)
    settings.output.mkdir(parents=True)
    config = _config_for_live(settings)
    report = _live_select(settings, config, library, cases, header, len(dataset.cases) * REPEATS)
    diagnostics = read_memlab_diagnostics(
        settings.output / "memlab-data-copy", report.costs.selections
    )
    (settings.output / "memlab-diagnostics.json").write_text(
        diagnostics.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )
    return report

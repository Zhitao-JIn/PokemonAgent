"""Write versioned selection reports and preserve the evidence used for diagnostics."""

from __future__ import annotations

import json
import subprocess
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from hashlib import sha256
from pathlib import Path
from shutil import copy2
from statistics import mean, pvariance
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from .cost import CostSummary, SelectCost, ToolView, read_views, summarize_cost
from .metrics import summarize_repeats
from .metrics_schemas import METRIC_FIELDS, MetricsSummary
from .schemas import MemlabConfigValue, Observation, RunRecord, SelectionCost
from .scorer import score_selection

if TYPE_CHECKING:
    from .verify_dataset import DatasetCase

COMPARABLE_FIELDS = ("dataset_version", "base_library_hash", "scorer_version")
TREATMENT_FIELDS = ("wiki_hash", "tree_hash", "memlab_config")
TreatmentFieldValue = str | dict[str, MemlabConfigValue]


class ReportHeader(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_version: str
    base_library_hash: str
    wiki_hash: str = "none"
    tree_hash: str = "unrecorded"
    memlab_config: dict[str, MemlabConfigValue] = Field(default_factory=dict)
    scorer_version: str
    memlab_version: str
    prompt_version: str
    model: str
    date: date


class Attempt(BaseModel):
    record: RunRecord
    cost: SelectCost
    error: str | None


class MetricEstimate(BaseModel):
    mean: float | None
    variance: float | None
    repeats: int


class SelectionReport(BaseModel):
    header: ReportHeader
    metrics_by_repeat: dict[int, MetricsSummary]
    metrics: dict[str, dict[str, MetricEstimate]]
    fault_rate: float | None
    diagnostics: dict[str, int]
    costs: CostSummary
    stop_reason: str | None


class ViewSequence(BaseModel):
    task_id: str
    repeat_index: int
    ledger_run: str | None
    views: list[ToolView]
    opened_other_directory: bool | None


class MemlabDiagnostics(BaseModel):
    index_lines: int
    index_lines_by_level: dict[str, int]
    episode_notes_visible: bool
    task_notes_visible: bool
    view_sequences: list[ViewSequence]


def content_hash(files: Iterable[Path]) -> str:
    """Hash an ordered list of named files with byte boundaries preserved."""
    combined = sha256()
    for path in files:
        digest = sha256(path.read_bytes()).hexdigest()
        combined.update(f"{path.name}:{digest}\n".encode())
    return combined.hexdigest()


def compare_reports(
    left: SelectionReport, right: SelectionReport
) -> tuple[SelectionReport, SelectionReport]:
    """Allow side-by-side use only for the same dataset, library and scorer."""
    differing = [
        key for key in COMPARABLE_FIELDS if getattr(left.header, key) != getattr(right.header, key)
    ]
    if differing:
        raise ValueError("incomparable reports: " + ", ".join(differing))
    return left, right


def header_differences(
    left: ReportHeader, right: ReportHeader
) -> dict[str, tuple[TreatmentFieldValue, TreatmentFieldValue]]:
    """Return each changed treatment field with its two values in comparison order."""
    return {
        key: (left_value, getattr(right, key))
        for key in TREATMENT_FIELDS
        if (left_value := getattr(left, key)) != getattr(right, key)
    }


def record_attempt(
    case: DatasetCase,
    observation: Observation,
    cost: SelectCost,
    header: ReportHeader,
    usage: Mapping[str, JsonValue],
    error: str | None,
) -> Attempt:
    """Attach the scoring rubric, run versions, and measured cost to a traced observation."""
    rubric = score_selection(
        case.task,
        case.reference,
        observation,
        cost=SelectionCost(
            rounds=cost.turns,
            tokens_in=cost.input_tokens,
            tokens_out=cost.output_tokens,
            latency_s=cost.latency_s,
        ),
    )
    record = RunRecord(
        **observation.model_dump(),
        task_id=case.task.task_id,
        repeat_index=cost.repeat_index,
        rubric_results=rubric,
        usage=dict(usage),
        latency_s=cost.latency_s,
        dataset_version=header.dataset_version,
        scorer_version=header.scorer_version,
        memlab_version=header.memlab_version,
        prompt_version=header.prompt_version,
    )
    return Attempt(record=record, cost=cost, error=error)


def _estimate(values: Iterable[float | None]) -> MetricEstimate:
    samples = [value for value in values if value is not None]
    return MetricEstimate(
        mean=mean(samples) if samples else None,
        variance=pvariance(samples) if samples else None,
        repeats=len(samples),
    )


def _diagnostics(attempts: Sequence[Attempt]) -> dict[str, int]:
    counts: Counter[str] = Counter(
        wiki_selected=0, wiki_scope_leak=0, wiki_forbidden_source=0, wiki_source_breadth=0
    )
    for attempt in attempts:
        record = attempt.record
        rubric = record.rubric_results
        counts.update(
            {
                record.status: 1,
                "must_missed": int(not rubric.recall_all_must),
                "forbidden_selected": int(not rubric.no_forbidden),
                "scope_violation": int(not rubric.scope_respected),
                "empty_violation": int(not rubric.empty_honoured),
                "budget_violation": int(not rubric.max_notes_respected),
                "client_filtered": int(rubric.model_ignored_exclude),
                "redundant_notes": rubric.redundant_count,
                "wiki_selected": rubric.wiki_selected,
                "wiki_scope_leak": rubric.wiki_scope_leak,
                "wiki_forbidden_source": rubric.wiki_forbidden_source,
                "wiki_source_breadth": rubric.wiki_source_breadth,
            }
        )
        if record.fault_code:
            counts[f"fault_{record.fault_code}"] += 1
    return dict(counts)


def build_report(
    header: ReportHeader,
    attempts: Sequence[Attempt],
    cases: Sequence[DatasetCase],
    *,
    target_selects: int,
    stop_reason: str | None,
) -> SelectionReport:
    """Compute metrics independently per repetition, then report mean and population variance."""
    repetitions = summarize_repeats((attempt.record for attempt in attempts), cases)
    groups = {"overall": [value.overall for value in repetitions.values()]}
    for level in ("run", "episode", "task"):
        groups[level] = [
            means
            for result in repetitions.values()
            for key, means in result.by_level.items()
            if key == level
        ]
    return SelectionReport(
        header=header,
        metrics_by_repeat=repetitions,
        metrics={
            group: {
                key: _estimate(getattr(sample, key) for sample in values) for key in METRIC_FIELDS
            }
            for group, values in groups.items()
        },
        fault_rate=sum(a.record.status == "fault" for a in attempts) / len(attempts)
        if attempts
        else None,
        diagnostics=_diagnostics(attempts),
        costs=summarize_cost([attempt.cost for attempt in attempts], target_selects),
        stop_reason=stop_reason,
    )


def copy_memlab_evidence(data_root: Path, destination: Path) -> None:
    """Copy ledger streams and the main checkout before the owning process context exits."""
    ledger = data_root / "ledger"
    notes = data_root / "notes"
    destination.mkdir()
    ledger_copy = destination / "ledger"
    ledger_copy.mkdir()
    if not (ledger / "llm.jsonl").is_file():
        raise FileNotFoundError(ledger / "llm.jsonl")
    for stream in ledger.iterdir():
        if stream.is_file():
            copy2(stream, ledger_copy / stream.name)
    copy2(notes / "index.md", destination / "index.md")
    log = subprocess.run(
        ["git", "log", "--oneline", "main"], cwd=notes, capture_output=True, check=False
    )
    if log.returncode:
        raise RuntimeError(log.stderr.decode("utf-8", errors="replace").strip())
    (destination / "git-log.txt").write_bytes(log.stdout)


def read_memlab_diagnostics(evidence: Path, costs: Sequence[SelectCost]) -> MemlabDiagnostics:
    """Read index coverage and view sequences from the preserved copy."""
    lines = (evidence / "index.md").read_text(encoding="utf-8").splitlines()
    level_counts = dict.fromkeys(("campaign", "run", "episode", "task"), 0)
    for line in lines:
        if line.startswith("- campaign/"):
            scope = line[2:].split(" · ", maxsplit=1)[0]
            level_counts[scope.split("/")[-2]] += 1
    views = read_views(evidence / "ledger" / "tools.jsonl")
    sequences = []
    for cost in costs:
        calls = views.get(cost.ledger_run or "", [])
        sequences.append(
            ViewSequence(
                task_id=cost.task_id,
                repeat_index=cost.repeat_index,
                ledger_run=cost.ledger_run,
                views=calls,
                opened_other_directory=any(
                    not call.is_error and not call.path.rstrip("/").endswith(".md")
                    for call in calls
                )
                if cost.ledger_run
                else None,
            )
        )
    return MemlabDiagnostics(
        index_lines=len(lines),
        index_lines_by_level=level_counts,
        episode_notes_visible=level_counts["episode"] > 0,
        task_notes_visible=level_counts["task"] > 0,
        view_sequences=sequences,
    )


def write_report(output: Path, report: SelectionReport, attempts: Sequence[Attempt]) -> None:
    """Save original records, errors tied to attempts, and the derived reports."""
    payloads = {
        "report.json": report.model_dump(mode="json"),
        "metrics.json": report.model_dump(
            mode="json", include={"header", "metrics", "metrics_by_repeat", "fault_rate"}
        ),
        "cost.json": report.costs.model_dump(mode="json"),
    }
    for name, payload in payloads.items():
        (output / name).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    with (output / "records.jsonl").open("x", encoding="utf-8", newline="\n") as stream:
        for attempt in attempts:
            stream.write(attempt.record.model_dump_json() + "\n")
    with (output / "attempts.jsonl").open("x", encoding="utf-8", newline="\n") as stream:
        for attempt in attempts:
            stream.write(attempt.model_dump_json() + "\n")

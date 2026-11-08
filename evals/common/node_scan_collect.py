"""Read baseline inputs and collect paired choose/judge scan results."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from .node_scan_audit import _record_image_audits
from .node_scan_choose import _scan_choose, _substitute_code
from .node_scan_config import (
    ATTEMPTS_FILE,
    COMPOSITION_FILE,
    MID_NEW_ROOT,
    MID_OLD_ROOT,
    SHORT_ROOT,
)
from .node_scan_judge import _scan_judge, _terminal_agreement
from .node_scan_models import (
    Attempt,
    Candidate,
    Composition,
    ImageAudit,
    RunInput,
    RunMetadata,
    ScanAccumulation,
)
from .node_scan_utils import _record_pairing_counts
from .node_trace import TraceParseFailure, pair_node_calls, read_run_trace


def _load_inputs() -> tuple[Composition, list[Attempt]]:
    """Read the composite membership and mechanical outcome inputs."""
    try:
        comp = json.loads(COMPOSITION_FILE.read_text(encoding="utf-8"))["composition"]
        raw = json.loads(ATTEMPTS_FILE.read_text(encoding="utf-8"))["attempts"]
        return Composition.model_validate(comp), TypeAdapter(list[Attempt]).validate_python(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, ValidationError) as exc:
        raise RuntimeError(f"baseline input could not be read: {exc}") from exc


def _select_runs(composition: Composition) -> list[RunInput]:
    """Select the complete Short set and the two specified Mid groups."""
    groups = (
        ("Short 2026-11-07", "short", SHORT_ROOT, None),
        ("Mid composite", "mid", MID_OLD_ROOT, set(composition.old_reused_samples)),
        ("Mid composite", "mid", MID_NEW_ROOT, set(composition.post_fix_target_samples)),
    )
    selected: list[RunInput] = []
    counts: list[int] = []
    for baseline, tier, root, names in groups:
        paths = sorted(
            (
                p
                for p in root.iterdir()
                if p.is_dir()
                and "#t" in p.name
                and (names is None or p.name.split("#t")[0] in names)
            ),
            key=lambda p: p.name,
        )
        counts.append(len(paths))
        for path in paths:
            sample, repetition = path.name.rsplit("#t", maxsplit=1)
            selected.append(RunInput(baseline, tier, sample, int(repetition), path))
    if counts != [117, 18, 21]:
        raise RuntimeError(f"unexpected baseline run counts: {counts}")
    return selected


def _read_run_metadata(path: Path, failures: list[str]) -> RunMetadata | None:
    try:
        return RunMetadata.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValidationError) as exc:
        failures.append(f"{path.as_posix()}: {type(exc).__name__}: {exc}")
        return None


def _scan_run(
    spec: RunInput,
    attempt: Attempt | None,
    counts: Counter[str],
    candidates: list[Candidate],
    failures: list[TraceParseFailure],
    metadata_failures: list[str],
    missing: list[str],
    image_audits: list[ImageAudit],
) -> tuple[int, int, str]:
    """Read one run, record call evidence, and return file and event counts."""
    if attempt is None:
        missing.append(f"{spec.baseline}:{spec.sample_id}#t{spec.time_index}")
    outcome = attempt.mechanical_outcome if attempt and attempt.mechanical_outcome else "unknown"
    status = attempt.run_status if attempt else "unknown"
    trace = read_run_trace(spec.directory)
    metadata = _read_run_metadata(spec.directory / "run.json", metadata_failures)
    run_id = metadata.run_id if metadata is not None else trace.run_id
    pairs = pair_node_calls(trace)
    _record_image_audits(pairs, run_id, image_audits)
    counts[f"runs|tier|{spec.tier}"] += 1
    counts["runs|error"] += int(status == "error")
    counts["files"] += trace.file_count
    counts["events"] += len(trace.events)
    failures.extend(trace.parse_failures)
    _record_pairing_counts(pairs, counts)
    _scan_choose(spec, run_id, outcome, trace, pairs.choose_calls, counts, candidates)
    _scan_judge(spec, run_id, outcome, status, trace, pairs.judge_calls, counts, candidates)
    for event in trace.events:
        code = _substitute_code(event)
        if code:
            counts[f"c2|{code}"] += 1
    counts[f"terminal|{_terminal_agreement(pairs, status, outcome)}"] += 1
    return trace.file_count, len(trace.events), run_id


def _scan_baseline(
    specs: list[RunInput], lookup: dict[tuple[str, str, int], Attempt]
) -> ScanAccumulation:
    counts: Counter[str] = Counter()
    candidates: list[Candidate] = []
    failures: list[TraceParseFailure] = []
    metadata_failures: list[str] = []
    missing: list[str] = []
    image_audits: list[ImageAudit] = []
    for spec in specs:
        _scan_run(
            spec,
            lookup.get((spec.baseline, spec.sample_id, spec.time_index)),
            counts,
            candidates,
            failures,
            metadata_failures,
            missing,
            image_audits,
        )
    return ScanAccumulation(
        specs, counts, candidates, failures, metadata_failures, missing, image_audits
    )

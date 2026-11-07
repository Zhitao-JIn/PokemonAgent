"""Assemble scan reports and render their stable Markdown summary."""

from __future__ import annotations

import json
from collections import Counter

from .node_scan_audit import _legacy_trace_audit, _structured_prompt_audit
from .node_scan_collect import _load_inputs, _scan_baseline, _select_runs
from .node_scan_config import ATTEMPTS_FILE, MID_NEW_ROOT, MID_OLD_ROOT, SHORT_ROOT
from .node_scan_models import Candidate, QuotaLine, ScanAccumulation, ScanReport
from .node_scan_utils import _cap, _commit, _count_table


def _quota_row(
    quota: int,
    legacy: int,
    needed: int,
    candidates: int | None,
    status: str,
) -> QuotaLine:
    remaining = max(0, needed - candidates) if candidates is not None else None
    return QuotaLine(
        quota=quota,
        legacy=legacy,
        baseline_needed=needed,
        coarse_candidates=candidates,
        remaining=remaining,
        status=status,
    )


def _quota_report(
    choose: list[Candidate], judge: list[Candidate], raw_judge: list[Candidate]
) -> dict[str, QuotaLine]:
    quotas = {
        "choose_total": _quota_row(
            15, 5, 10, len(choose), "enough" if len(choose) >= 10 else "short"
        ),
        "judge_total": _quota_row(15, 2, 13, None, "not_measurable_before_labeling"),
        "judge_false_achieved": _quota_row(
            4, 2, 2, len(judge), "enough" if len(judge) >= 2 else "short"
        ),
        "judge_hard_positive": _quota_row(3, 0, 3, None, "not_measurable_before_evidence_review"),
    }
    deduplicated = _cap(raw_judge, "judge", sample_cap=None)
    for layer, needed, legacy in (("task", 2, 1), ("episode", 3, 0), ("run", 2, 1)):
        found = sum(item.layer == layer for item in deduplicated)
        quotas[f"judge_layer_{layer}"] = _quota_row(
            3, legacy, needed, found, "pre_sample_cap_coarse_candidates"
        )
    for tier, needed, legacy in (("short", 5, 0), ("mid", 3, 2)):
        found = sum(item.tier == tier for item in deduplicated)
        quotas[f"judge_tier_{tier}"] = _quota_row(
            5, legacy, needed, found, "pre_sample_cap_coarse_candidates"
        )
    return quotas


def _candidate_sets(candidates: list[Candidate]) -> tuple[list[Candidate], list[Candidate]]:
    choose = _cap([item for item in candidates if item.node == "choose"], "choose")
    judge = _cap([item for item in candidates if item.node == "judge"], "judge")
    return choose, judge


def _create_report(
    accumulated: ScanAccumulation,
    choose: list[Candidate],
    judge: list[Candidate],
    quotas: dict[str, QuotaLine],
) -> ScanReport:
    counts = accumulated.counts
    baselines = Counter(spec.baseline for spec in accumulated.specs)
    codes = {key.split("|", 1)[1]: value for key, value in counts.items() if key.startswith("c2|")}
    rules = {rule: counts[f"rule|{rule}"] for rule in ("C1", "C3", "C4")}
    false = {layer: counts[f"false|{layer}"] for layer in ("task", "episode", "run")}
    terminal = {value: counts[f"terminal|{value}"] for value in ("agree", "disagree", "unknown")}
    excluded = {layer: counts[f"excluded|{layer}"] for layer in ("task", "episode", "run")}
    pairing = {
        key.split("|", 1)[1]: value for key, value in counts.items() if key.startswith("missing|")
    }
    return ScanReport(
        git_commit=_commit(),
        baseline_roots={
            "short": SHORT_ROOT.as_posix(),
            "mid_old": MID_OLD_ROOT.as_posix(),
            "mid_new": MID_NEW_ROOT.as_posix(),
            "attempts": ATTEMPTS_FILE.as_posix(),
        },
        run_counts_by_baseline=dict(sorted(baselines.items())),
        trace_file_count=counts["files"],
        parsed_event_count=counts["events"],
        parse_failures=accumulated.failures,
        run_metadata_failures=accumulated.metadata_failures,
        missing_attempts=sorted(accumulated.missing_attempts),
        calls_by_layer=_count_table(counts, "layer"),
        calls_by_scene=_count_table(counts, "scene"),
        calls_by_outcome=_count_table(counts, "outcome"),
        choose_rule_hits=rules,
        c2_substitute_refusal_codes=dict(sorted(codes.items())),
        judge_false_achieved_by_layer=false,
        terminal_consistency=terminal,
        run_status_error_count=counts["runs|error"],
        judge_error_run_excluded_by_layer=excluded,
        pairing_missing=pairing,
        image_audits=sorted(accumulated.image_audits, key=lambda item: item.call_uuid),
        structured_prompt_params=_structured_prompt_audit(),
        legacy_trace_audit=_legacy_trace_audit(),
        quotas=quotas,
        choose_candidates=choose,
        judge_candidates=judge,
    )


def _build_report() -> ScanReport:
    """Scan all selected runs and assemble count tables and quota gaps."""
    composition, attempts = _load_inputs()
    lookup = {(item.baseline, item.sample_id, item.time_index): item for item in attempts}
    accumulated = _scan_baseline(_select_runs(composition), lookup)
    choose, judge = _candidate_sets(accumulated.candidates)
    raw_judge = [item for item in accumulated.candidates if item.node == "judge"]
    quotas = _quota_report(choose, judge, raw_judge)
    return _create_report(accumulated, choose, judge, quotas)


def _count_section(title: str, table: dict[str, dict[str, int]]) -> list[str]:
    lines = ["", f"### Calls by {title}", "", "| Node | Value | Calls |", "|---|---|---:|"]
    lines.extend(
        f"| {node} | {value} | {count} |"
        for node, values in table.items()
        for value, count in values.items()
    )
    return lines


def _judge_summary_lines(report: ScanReport) -> list[str]:
    lines = [
        "",
        "## Judge coarse candidates",
        "",
        "| Layer | Achieved on failed run |",
        "|---|---:|",
    ]
    lines.extend(
        f"| {layer} | {count} |" for layer, count in report.judge_false_achieved_by_layer.items()
    )
    lines.extend(
        [
            "",
            f"Terminal run judge: {report.terminal_consistency['agree']} agree, "
            f"{report.terminal_consistency['disagree']} disagree, "
            f"{report.terminal_consistency['unknown']} unknown.",
            f"run_status=error runs: {report.run_status_error_count}; "
            "excluded judge calls by layer: "
            f"{json.dumps(report.judge_error_run_excluded_by_layer, sort_keys=True)}.",
        ]
    )
    return lines


def _quota_lines(report: ScanReport) -> list[str]:
    lines = [
        "",
        "## Pilot quota gaps",
        "",
        "| Group | Baseline needed | Coarse candidates | Remaining | Status |",
        "|---|---:|---:|---:|---|",
    ]
    lines.extend(
        f"| {name} | {row.baseline_needed} | "
        f"{row.coarse_candidates if row.coarse_candidates is not None else 'unmeasured'} "
        f"| {row.remaining if row.remaining is not None else 'unknown'} | {row.status} |"
        for name, row in report.quotas.items()
    )
    return lines


def _pairing_lines(report: ScanReport) -> list[str]:
    lines = ["", "## Pairing and parsing", ""]
    lines.extend(f"- {key}: {value}" for key, value in report.pairing_missing.items())
    lines.extend(f"- Run metadata: {item}" for item in report.run_metadata_failures)
    lines.extend(
        f"- {item.file}: {item.error_type}: {item.message}" for item in report.parse_failures
    )
    lines.append(f"- Missing mechanical attempts: {len(report.missing_attempts)}")
    return lines


def _trace_audit_lines(report: ScanReport) -> list[str]:
    lines = ["", "## Trace audits", "", "### Images sent to audited calls", ""]
    lines.extend(
        f"- {item.call_uuid} ({item.node}/{item.layer}, step {item.step}): "
        f"{item.image_count} images in order; sha256 prefixes {', '.join(item.sha256_prefixes)}"
        for item in report.image_audits
    )
    lines.extend(
        [
            "",
            "### Structured prompt parameters",
            "",
            "```json\n"
            + json.dumps(report.structured_prompt_params, ensure_ascii=False, indent=2)
            + "\n```",
            "",
            "### Legacy trace sources",
            "",
            "| Source case | UUID | Seq | Kind | Status | Location |",
            "|---|---|---:|---|---|---|",
        ]
    )
    lines.extend(
        f"| {item.case_file} | {item.trace_uuid} | {item.trace_seq} | {item.event_kind} | "
        f"{item.status} | {item.location or 'not found in searched trace roots'} |"
        for item in report.legacy_trace_audit
    )
    return lines


def _markdown(report: ScanReport) -> str:
    """Render all requested count and quota tables without prompts or outputs."""
    lines = [
        "# Node set baseline scan",
        "",
        f"- Git commit: {report.git_commit}",
        f"- Runs: {sum(report.run_counts_by_baseline.values())}; "
        f"trace files: {report.trace_file_count}; parsed events: {report.parsed_event_count}",
        f"- Parse failures: {len(report.parse_failures)}; "
        f"run metadata failures: {len(report.run_metadata_failures)}; "
        f"missing attempts: {len(report.missing_attempts)}",
        "",
        "## Calls by layer",
        "",
        "| Node | Layer | Calls |",
        "|---|---|---:|",
    ]
    lines.extend(
        f"| {node} | {layer} | {count} |"
        for node, values in report.calls_by_layer.items()
        for layer, count in values.items()
    )
    lines.extend(_count_section("scene", report.calls_by_scene))
    lines.extend(_count_section("mechanical outcome", report.calls_by_outcome))
    lines.extend(["", "## Choose rule hits", "", "| Rule | Hits |", "|---|---:|"])
    lines.extend(f"| {rule} | {count} |" for rule, count in report.choose_rule_hits.items())
    lines.append(
        "\nC2 substitute refusal codes: "
        f"{json.dumps(report.c2_substitute_refusal_codes, sort_keys=True)}"
    )
    lines.extend(_judge_summary_lines(report))
    lines.extend(_quota_lines(report))
    lines.extend(_pairing_lines(report))
    lines.extend(_trace_audit_lines(report))
    return "\n".join(lines) + "\n"

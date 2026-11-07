"""Select candidate sets deterministically and report quota gaps and audits."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence

from .node_prelabel_judge import error_type as _error_type
from .node_prelabel_models import Candidate
from .node_prelabel_models import candidate_step as _candidate_step
from .node_prelabel_sources import missing_source_fields

RULE_PRIORITY = {
    "C0": 0,
    "C1": 0,
    "C3": 1,
    "C4": 2,
    "C2": 3,
    "H1": 0,
    "H2": 1,
    "H3": 2,
    "H4": 3,
    "H4b": 4,
    "H5": 5,
}
LAYER_TARGET = 3
"""Per-layer judge target before legacy samples are subtracted."""


def select_candidates(candidates: Sequence[Candidate], node: str, quota: int) -> list[Candidate]:
    """Order, deduplicate, cover scarce layers, and cap candidates for one node."""
    legacy = [item for item in candidates if "legacy" in item.case.tags]
    mined = [item for item in candidates if "legacy" not in item.case.tags]
    ordered = _deduplicate([*legacy, *_ordered_mined(mined)])
    cap = math.floor(quota * 1.5)
    selected: list[Candidate] = []
    sample_counts: Counter[str] = Counter()
    layer_counts: Counter[str] = Counter()
    for item in _layer_coverage(ordered, node, legacy):
        if _accept(item, node, selected, sample_counts, cap):
            selected.append(item)
            sample_counts[item.case.source.sample_id] += 1
            layer_counts[item.case.layer] += 1
    for item in ordered:
        if item.rule_id != "H5" and _accept(item, node, selected, sample_counts, cap):
            selected.append(item)
            sample_counts[item.case.source.sample_id] += 1
            layer_counts[item.case.layer] += 1
    for item in [candidate for candidate in ordered if candidate.rule_id == "H5"]:
        if not _accept(item, node, selected, sample_counts, cap):
            continue
        correct_in_layer = sum(
            candidate.rule_id == "H5"
            for candidate in selected
            if candidate.case.layer == item.case.layer
        )
        if correct_in_layer >= layer_counts[item.case.layer]:
            continue
        selected.append(item)
        sample_counts[item.case.source.sample_id] += 1
    return sorted(selected, key=lambda item: item.case.case_id)


def _accept(
    item: Candidate,
    node: str,
    selected: Sequence[Candidate],
    sample_counts: Counter[str],
    cap: int,
) -> bool:
    """Check node, capacity, sample cap, and duplicate identity for one candidate."""
    if item.case.node != node or len(selected) >= cap:
        return False
    if sample_counts[item.case.source.sample_id] >= 2:
        return False
    return all(chosen.case.case_id != item.case.case_id for chosen in selected)


def _layer_coverage(
    ordered: Sequence[Candidate], node: str, legacy: Sequence[Candidate]
) -> list[Candidate]:
    """Reserve judge slots per layer so a scarce layer is not crowded out."""
    if node != "judge":
        return []
    legacy_layers = Counter(item.case.layer for item in legacy if _valid_legacy(item))
    reserved: list[Candidate] = []
    for layer in ("run", "episode", "task"):
        target = max(0, LAYER_TARGET - legacy_layers[layer])
        reserved.extend(
            [item for item in ordered if item.case.layer == layer and item.rule_id != "H5"][:target]
        )
    return reserved


def _ordered_mined(candidates: Sequence[Candidate]) -> list[Candidate]:
    return sorted(
        candidates,
        key=lambda item: (
            RULE_PRIORITY.get(item.rule_id, 9),
            item.case.source.sample_id,
            item.case.source.time_index,
            _candidate_step(item) if _candidate_step(item) is not None else -1,
            item.case.case_id,
        ),
    )


def _deduplicate(candidates: Sequence[Candidate]) -> list[Candidate]:
    result: list[Candidate] = []
    seen: dict[tuple[str, int, str, str], tuple[Candidate, int | None]] = {}
    seen_locator: set[tuple[str, str]] = set()
    for item in candidates:
        locator = (item.case.source.trace_uuid, item.case.node)
        if locator[0] not in {"", "unknown"}:
            if locator in seen_locator:
                continue
            seen_locator.add(locator)
        key = (
            item.case.source.sample_id,
            item.case.source.time_index,
            item.case.layer,
            item.rule_id,
        )
        step = _candidate_step(item)
        prior = seen.get(key)
        prior_item, prior_step = prior if prior is not None else (None, None)
        same_label = prior_item is not None and prior_item.proposed == item.proposed
        if (
            same_label
            and step is not None
            and prior_step is not None
            and abs(step - prior_step) <= 1
        ):
            seen[key] = (prior_item, step)
            continue
        result.append(item)
        seen[key] = (item, step)
    return result


def quota_lines(
    choose: Sequence[Candidate],
    judge: Sequence[Candidate],
    choose_legacy: Sequence[Candidate],
    judge_legacy: Sequence[Candidate],
) -> list[str]:
    """Render the choose and judge quota gaps."""
    choose_count = _eligible(choose, "choose")
    judge_count = _eligible(judge, "judge")
    choose_legacy_valid = sum(_valid_legacy(item) for item in choose_legacy)
    judge_legacy_valid = sum(_valid_legacy(item) for item in judge_legacy)
    choose_needed = max(0, 15 - choose_legacy_valid)
    judge_needed = max(0, 15 - judge_legacy_valid)
    lines = [
        (
            f"- choose: total target=15 (legacy={len(choose_legacy)}, "
            f"valid legacy={choose_legacy_valid}, baseline needed={choose_needed}); "
            f"candidates={len(choose)}, eligible baseline={choose_count}, "
            f"gap={max(0, choose_needed - choose_count)}."
        ),
        (
            f"- judge: total target=15 (legacy={len(judge_legacy)}, "
            f"valid legacy={judge_legacy_valid}, baseline needed={judge_needed}); "
            f"candidates={len(judge)}, eligible baseline={judge_count}, "
            f"gap={max(0, judge_needed - judge_count)}."
        ),
    ]
    lines.extend(_judge_quota_lines(judge, judge_legacy))
    return lines


def _judge_quota_lines(judge: Sequence[Candidate], judge_legacy: Sequence[Candidate]) -> list[str]:
    lines: list[str] = []
    legacy_layers = Counter(item.case.layer for item in judge_legacy if _valid_legacy(item))
    for layer in ("task", "episode", "run"):
        need = max(0, 3 - legacy_layers[layer])
        count = sum(item.case.layer == layer and "legacy" not in item.case.tags for item in judge)
        lines.append(
            f"- judge layer {layer}: baseline target={need}; candidates={count}; "
            f"gap={max(0, need - count)}."
        )
    for error_type, target in (("false_achieved", 4), ("hard_positive", 3)):
        legacy_count = sum(
            _error_type(item) == error_type and _valid_legacy(item) for item in judge_legacy
        )
        count = sum(
            _error_type(item) == error_type and "legacy" not in item.case.tags for item in judge
        )
        need = max(0, target - legacy_count)
        lines.append(
            f"- judge {error_type}: baseline target={need}; candidates={count}; "
            f"gap={max(0, need - count)}."
        )
    for tier in ("short", "mid"):
        legacy_count = sum(item.case.tier == tier and _valid_legacy(item) for item in judge_legacy)
        count = sum(item.case.tier == tier and "legacy" not in item.case.tags for item in judge)
        need = max(0, 5 - legacy_count)
        lines.append(
            f"- judge tier {tier}: baseline target={need}; candidates={count}; "
            f"gap={max(0, need - count)}."
        )
    return lines


def _eligible(candidates: Sequence[Candidate], node: str) -> int:
    return sum(
        item.case.node == node
        and "fails_new_rules" not in item.case.tags
        and "unrenderable" not in item.case.tags
        for item in candidates
        if "legacy" not in item.case.tags
    )


def _valid_legacy(candidate: Candidate) -> bool:
    return (
        "fails_new_rules" not in candidate.case.tags and "unrenderable" not in candidate.case.tags
    )


def audit_lines(
    choose: Sequence[Candidate],
    judge: Sequence[Candidate],
    failures: Sequence[str],
    act_code_summary: str,
) -> list[str]:
    """Render the source-audit notes for the review page and gaps file."""
    all_candidates = [*choose, *judge]
    legacy = [item for item in all_candidates if "legacy" in item.case.tags]
    missing_trace = [item for item in all_candidates if "trace_missing" in item.case.tags]
    incomplete = [item for item in all_candidates if "source_incomplete" in item.case.tags]
    fail_rules = [item for item in all_candidates if "fails_new_rules" in item.case.tags]
    unrenderable = [item for item in all_candidates if "unrenderable" in item.case.tags]
    missing_ids = ", ".join(item.case.case_id for item in missing_trace) or "none"
    return [
        f"- All {len(all_candidates)} candidates have label_review.status=pending.",
        f"- C0 act_call codes: {act_code_summary}",
        (
            f"- Legacy source audit: {len(legacy) - len(missing_trace)}/{len(legacy)} "
            f"source traces found; missing: {missing_ids}."
        ),
        f"- Source incomplete: {candidate_findings(incomplete)}",
        f"- fails_new_rules: {candidate_findings(fail_rules)}",
        f"- unrenderable: {candidate_findings(unrenderable)}",
        f"- Trace parse failures: {len(failures)}; none were written back to source traces.",
        "- m12 uses production BrainTool.choose with a recording provider; "
        "no real provider or network was used.",
        *[f"- parse failure: {failure}" for failure in failures],
    ]


def candidate_findings(candidates: Sequence[Candidate]) -> str:
    if not candidates:
        return "none"
    return "; ".join(f"{item.case.case_id} ({finding_reason(item)})" for item in candidates)


def finding_reason(candidate: Candidate) -> str:
    """Explain why one candidate carries a source or rule warning tag."""
    for prefix in ("source_incomplete", "fails_new_rules", "unrenderable"):
        note = next((value for value in candidate.notes if value.startswith(f"{prefix}:")), "")
        if note:
            return note.split(":", 1)[1].strip()
    if "trace_missing" in candidate.case.tags:
        return "source trace unavailable in the audited baseline"
    missing = missing_source_fields(candidate.case)
    return "missing source fields: " + ", ".join(missing) if missing else "no reason recorded"

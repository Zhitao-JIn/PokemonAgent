"""Select candidate sets deterministically and report quota gaps and audits."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence

from .node_prelabel_judge import error_type as _error_type
from .node_prelabel_models import Candidate
from .node_prelabel_models import candidate_step as _candidate_step
from .node_prelabel_sources import missing_source_fields

RULE_PRIORITY = {
    "C0": 4,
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

CHOOSE_RULE_RESERVE = {"C1": 1, "C2": 2, "C3": 1, "C4": 1}
"""Slots each choose rule reserves before C0 fills the remaining budget."""

JUDGE_CORRECT_STRATA = (
    ("task", "short"),
    ("task", "mid"),
    ("episode", "short"),
    ("episode", "mid"),
    ("run", "short"),
    ("run", "mid"),
)
"""One H5 control per layer x tier stratum, taken in this order."""


class _Budget:
    """Track remaining new slots, the per-sample cap, and the chosen set."""

    def __init__(self, node: str, quota: int, carried: Sequence[Candidate]) -> None:
        self.node = node
        self.remaining = max(0, quota - len(carried))
        self.selected = list(carried)
        self.samples = Counter(item.case.source.sample_id for item in carried)

    def take(self, item: Candidate) -> bool:
        """Accept one candidate when node, budget, sample cap, and identity allow it."""
        if item.case.node != self.node or self.remaining <= 0:
            return False
        if self.samples[item.case.source.sample_id] >= 2:
            return False
        if any(chosen.case.case_id == item.case.case_id for chosen in self.selected):
            return False
        self.selected.append(item)
        self.samples[item.case.source.sample_id] += 1
        self.remaining -= 1
        return True


def select_candidates(
    candidates: Sequence[Candidate],
    node: str,
    quota: int,
    *,
    carried: Sequence[Candidate] = (),
) -> list[Candidate]:
    """Reserve per-rule slots, cover correct strata, then fill the remaining budget."""
    ordered = _ordered_pool(candidates, carried)
    budget = _Budget(node, quota, carried)
    for item in _rule_reservation(ordered, node):
        budget.take(item)
    _take_correct_strata(ordered, node, budget)
    _fill_controls(ordered, budget)
    for item in ordered:
        if item.rule_id != "H5":
            budget.take(item)
    return sorted(budget.selected, key=lambda item: item.case.case_id)


def _ordered_pool(candidates: Sequence[Candidate], carried: Sequence[Candidate]) -> list[Candidate]:
    """Drop carried identities, then order legacy first and mined by rule priority."""
    carried_ids = {item.case.case_id for item in carried}
    taken = {
        (item.case.source.trace_uuid, item.case.node)
        for item in carried
        if item.case.source.trace_uuid not in {"", "unknown"}
    }
    remaining = [
        item
        for item in candidates
        if item.case.case_id not in carried_ids
        and (item.case.source.trace_uuid, item.case.node) not in taken
    ]
    legacy = [item for item in remaining if "legacy" in item.case.tags]
    mined = [item for item in remaining if "legacy" not in item.case.tags]
    return _deduplicate([*legacy, *_ordered_mined(mined)])


def _rule_reservation(ordered: Sequence[Candidate], node: str) -> list[Candidate]:
    """Pick the reserved slots for C1-C4 so C0 cannot crowd them out."""
    if node != "choose":
        return []
    reserved: list[Candidate] = []
    for rule, slots in CHOOSE_RULE_RESERVE.items():
        if slots > 0:
            reserved.extend([item for item in ordered if item.rule_id == rule][:slots])
    return reserved


def _take_correct_strata(ordered: Sequence[Candidate], node: str, budget: _Budget) -> None:
    """Take one H5 control per layer x tier stratum while the half rule allows it."""
    if node != "judge":
        return
    for layer, tier in JUDGE_CORRECT_STRATA:
        for item in ordered:
            if item.rule_id != "H5" or item.case.layer != layer or item.case.tier != tier:
                continue
            if _control_allowed(budget, layer) and budget.take(item):
                break


def _control_allowed(budget: _Budget, layer: str) -> bool:
    """Return whether one more H5 control keeps correct <= non-correct in that layer."""
    return _count_rule(budget.selected, layer, "H5") < _count_others(budget.selected, layer)


def _count_rule(selected: Sequence[Candidate], layer: str, rule: str) -> int:
    return sum(item.rule_id == rule for item in selected if item.case.layer == layer)


def _count_others(selected: Sequence[Candidate], layer: str) -> int:
    return sum(item.rule_id != "H5" for item in selected if item.case.layer == layer)


def _fill_controls(ordered: Sequence[Candidate], budget: _Budget) -> None:
    """Add further H5 controls while each layer keeps correct <= non-correct."""
    for item in ordered:
        if item.rule_id == "H5" and _control_allowed(budget, item.case.layer):
            budget.take(item)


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
    carried_choose: Sequence[Candidate],
    carried_judge: Sequence[Candidate],
    rule_counts: Mapping[str, int],
) -> list[str]:
    """Render the carried/new split, per-rule reservation, layer, and tier gaps."""
    lines = [
        _node_line("choose", choose, carried_choose),
        *(_rule_lines(rule_counts)),
        _node_line("judge", judge, carried_judge),
        *_judge_layer_lines(judge),
        *_judge_tier_lines(judge),
    ]
    return lines


def _node_line(node: str, selected: Sequence[Candidate], carried: Sequence[Candidate]) -> str:
    budget = max(0, 15 - len(carried))
    new_count = len(selected) - len(carried)
    return (
        f"- {node}: target=15, carried confirmed={len(carried)}, new budget={budget}, "
        f"new selected={new_count}, gap={max(0, budget - new_count)}."
    )


def _rule_lines(rule_counts: Mapping[str, int]) -> list[str]:
    lines = []
    for rule, slots in CHOOSE_RULE_RESERVE.items():
        taken = rule_counts.get(rule, 0)
        lines.append(f"- choose rule {rule}: reserved={slots}, selected={taken}.")
    return lines


def _judge_layer_lines(judge: Sequence[Candidate]) -> list[str]:
    lines = []
    for layer in ("task", "episode", "run"):
        chosen = [item for item in judge if item.case.layer == layer]
        controls = sum(item.rule_id == "H5" for item in chosen)
        errors = Counter(_error_type(item) for item in chosen if item.rule_id != "H5")
        detail = ", ".join(f"{name}={count}" for name, count in sorted(errors.items())) or "none"
        lines.append(
            f"- judge layer {layer}: total={len(chosen)}, correct={controls}, "
            f"cap(half)={len(chosen) // 2}; non-correct: {detail}."
        )
    return lines


def _judge_tier_lines(judge: Sequence[Candidate]) -> list[str]:
    lines = []
    for tier in ("short", "mid"):
        chosen = [item for item in judge if item.case.tier == tier]
        controls = sum(item.rule_id == "H5" for item in chosen)
        lines.append(f"- judge tier {tier}: total={len(chosen)}, correct={controls}.")
    return lines


def audit_lines(
    choose: Sequence[Candidate],
    judge: Sequence[Candidate],
    failures: Sequence[str],
    act_code_summary: str,
) -> list[str]:
    """Render the source-audit notes for the review page and gaps file."""
    new_candidates = [*choose, *judge]
    incomplete = [item for item in new_candidates if "source_incomplete" in item.case.tags]
    fail_rules = [item for item in new_candidates if "fails_new_rules" in item.case.tags]
    unrenderable = [item for item in new_candidates if "unrenderable" in item.case.tags]
    return [
        f"- All {len(new_candidates)} new candidates have label_review.status=pending.",
        f"- C0 act_call codes: {act_code_summary}",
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

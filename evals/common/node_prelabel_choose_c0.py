"""Build C0 candidates from an action the world deterministically rejected."""

from __future__ import annotations

from .node_case import (
    ArgumentConstraint,
    ChooseLabel,
    ChoosePattern,
    EvidenceQuote,
    ExactValue,
    KeyPattern,
    OneOfValues,
    ScriptPattern,
)
from .node_prelabel_act_codes import classify_act_code
from .node_prelabel_models import Candidate, json_value
from .node_prelabel_review import make_trace_candidate, trace_quote
from .node_scan_models import RunInput
from .node_scan_utils import _bare, _code, _script
from .node_trace import NodeCallPair, RunTrace, TraceEvent


def build_c0_candidate(
    spec: RunInput,
    run_id: str,
    trace: RunTrace,
    pair: NodeCallPair,
    seen: set[tuple[str, str, str]],
) -> Candidate | None:
    """Build one C0 candidate when the chosen action was deterministically rejected."""
    hit = c0_label_and_evidence(pair)
    if hit is None:
        return None
    label, evidence, act = hit
    key = (json_value(label.model_dump(mode="json")), _code(act) or "", _position(act))
    if key in seen:
        return None
    seen.add(key)
    return make_trace_candidate(
        spec,
        run_id,
        pair,
        trace,
        label,
        "C0",
        evidence,
        notes=["target_criterion:Mechanical choose rule C0 matched the paired trace."],
    )


def c0_label_and_evidence(
    pair: NodeCallPair,
) -> tuple[ChooseLabel, list[EvidenceQuote], TraceEvent] | None:
    """Return the C0 forbid label, refusal quotations, and rejected action result."""
    hit = c0_hit(pair)
    if hit is None:
        return None
    act, pattern = hit
    label = ChooseLabel(rule="forbid", patterns=[pattern])
    evidence = [
        EvidenceQuote(
            field="act_call.content.code", quote=trace_quote(act, "code"), phase="post_call"
        ),
        EvidenceQuote(
            field="act_call.content.data", quote=trace_quote(act, "data"), phase="post_call"
        ),
    ]
    return label, evidence, act


def choose_c0_rule_hit(pair: NodeCallPair) -> bool:
    """Report whether the selected action was rejected for a deterministic reason."""
    return c0_hit(pair) is not None


def c0_hit(pair: NodeCallPair) -> tuple[TraceEvent, ChoosePattern] | None:
    """Find the rejected action result and the pattern it produced."""
    act = next(
        (
            event
            for event in pair.act_events
            if classify_act_code(_code(event)) == "deterministic_rejection"
        ),
        None,
    )
    if act is None:
        return None
    pattern = action_pattern(pair)
    return (act, pattern) if pattern is not None else None


def action_pattern(pair: NodeCallPair) -> ChoosePattern | None:
    """Map the chosen action to the predicate vocabulary, rejecting bare sequences."""
    bare = _bare(pair)
    if bare is not None:
        return KeyPattern(kind="key", key=bare)
    action = _script(pair.verdict)
    if action is None or action[0] == "sequence":
        return None
    return script_pattern(action)


def script_pattern(action: tuple[str, dict[str, object]]) -> ScriptPattern:
    """Convert one script call into an argument-constrained script pattern."""
    name, args = action
    constraints: dict[str, ArgumentConstraint] = {}
    for key, value in args.items():
        if isinstance(value, list):
            constraints[key] = OneOfValues(kind="one_of", values=value)
        else:
            constraints[key] = ExactValue(kind="exact", value=value)
    return ScriptPattern(kind="script", name=name, args=constraints or None)


def _position(event: TraceEvent) -> str:
    data = event.content.data or {}
    return json_value(data.get("pos") or data.get("final_pos") or {})


__all__ = [
    "action_pattern",
    "build_c0_candidate",
    "c0_hit",
    "c0_label_and_evidence",
    "choose_c0_rule_hit",
    "script_pattern",
]

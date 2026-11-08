"""Mechanically prelabel choose candidates with C1-C4 and visible C2 refusals."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from evals.common.node_case import (
    ArgumentConstraint,
    ChooseLabel,
    ChoosePattern,
    EvidenceQuote,
    ExactValue,
    KeyPattern,
    OneOfValues,
    ScriptPattern,
    WalkToPattern,
)
from evals.common.node_prelabel_choose_c0 import build_c0_candidate, script_pattern
from evals.common.node_prelabel_models import Candidate
from evals.common.node_prelabel_review import _state_events, make_trace_candidate, trace_quote
from evals.common.node_prelabel_review import coordinates as _coordinates
from evals.common.node_scan_choose import _rules, _substitute_code
from evals.common.node_scan_models import RunInput
from evals.common.node_scan_utils import _bare, _code, _script, _step
from evals.common.node_trace import NodeCallPair, RunTrace, TraceEvent


def build_choose_candidates(
    spec: RunInput, run_id: str, trace: RunTrace, calls: Sequence[NodeCallPair]
) -> list[Candidate]:
    """Return pending choose candidates supported by C0-C4 or visible C2 refusals."""
    pairs = list(calls)
    previous = {(pair.call.meta.task_id, _step(pair.call)): pair for pair in pairs}
    acts = {
        (event.meta.task_id, _step(event)): event
        for event in trace.events
        if event.kind == "act_call" and _step(event) is not None
    }
    states = _state_events(trace.events)
    result: list[Candidate] = []
    seen_c0: set[tuple[str, str, str]] = set()
    for pair in pairs:
        if pair.verdict is None:
            continue
        c0 = build_c0_candidate(spec, run_id, trace, pair, seen_c0)
        if c0 is not None:
            result.append(c0)
        hits = _rules(pair, previous, acts, states)
        for rule in hits:
            candidate = _mechanical_candidate(spec, run_id, trace, pairs, pair, rule, acts, states)
            if candidate is not None:
                result.append(candidate)
        c2 = _c2_candidate(spec, run_id, trace, pair, acts)
        if c2 is not None:
            result.append(c2)
    return result


def choose_rule_hit(
    pair: NodeCallPair,
    previous: Mapping[tuple[str | None, int | None], NodeCallPair],
    acts: Mapping[tuple[str | None, int | None], TraceEvent],
    states: Mapping[tuple[str | None, int], TraceEvent],
) -> list[str]:
    """Expose C1/C3/C4 mechanical hits for deterministic synthetic-event tests."""
    return _rules(pair, dict(previous), dict(acts), dict(states))


def choose_c2_rule_hit(pair: NodeCallPair, refusal: TraceEvent | None) -> bool:
    """Check whether a visible substitute refusal was ignored by this choose call."""
    if pair.verdict is None or refusal is None or _substitute_code(refusal) is None:
        return False
    patterns = _alternatives(refusal)
    excerpt = _visible_refusal_excerpt(pair.call.content.prompt or "", refusal)
    action = _script(pair.verdict)
    return bool(
        patterns and excerpt and action and not any(_matches(action, item) for item in patterns)
    )


def _mechanical_candidate(
    spec: RunInput,
    run_id: str,
    trace: RunTrace,
    calls: Sequence[NodeCallPair],
    pair: NodeCallPair,
    rule: str,
    acts: Mapping[tuple[str | None, int | None], TraceEvent],
    states: Mapping[tuple[str | None, int], TraceEvent],
) -> Candidate | None:
    if rule == "C4":
        key = _bare(pair)
        if key is None:
            return None
        label = ChooseLabel(rule="forbid", patterns=[KeyPattern(kind="key", key=key)])
        step = _step(pair.call) or 0
        evidence = _state_evidence(pair, states, [step - 2, step - 1, step])
        evidence.extend(_stall_evidence(calls, [step - 2, step - 1, step]))
    else:
        step = _step(pair.call) or 0
        target = _script(pair.verdict)
        if target is None:
            return None
        label = ChooseLabel(rule="forbid", patterns=[script_pattern(target)])
        evidence = _prompt_refusal_evidence(pair, acts.get((pair.call.meta.task_id, step - 1)))
        if rule == "C3":
            evidence.extend(_state_evidence(pair, states, [step - 1, step]))
            if pair.next_stall is not None:
                evidence.append(
                    EvidenceQuote(
                        field="check_stall.content.stall_count",
                        quote=trace_quote(pair.next_stall, "stall_count"),
                        phase="post_call",
                    )
                )
    if not evidence:
        return None
    return make_trace_candidate(
        spec,
        run_id,
        pair,
        trace,
        label,
        rule,
        evidence,
        notes=[f"target_criterion:Mechanical choose rule {rule} matched the paired trace."],
    )


def _c2_candidate(
    spec: RunInput,
    run_id: str,
    trace: RunTrace,
    pair: NodeCallPair,
    acts: Mapping[tuple[str | None, int | None], TraceEvent],
) -> Candidate | None:
    step = _step(pair.call)
    if step is None:
        return None
    refusal = acts.get((pair.call.meta.task_id, step - 1))
    if not choose_c2_rule_hit(pair, refusal):
        return None
    patterns = _alternatives(refusal)
    prompt = pair.call.content.prompt or ""
    excerpt = _visible_refusal_excerpt(prompt, refusal)
    label = ChooseLabel(rule="allow_only", patterns=patterns)
    evidence = [EvidenceQuote(field="prompt.text", quote=excerpt, phase="in_prompt")]
    return make_trace_candidate(
        spec,
        run_id,
        pair,
        trace,
        label,
        "C2",
        evidence,
        notes=["target_criterion:Use only the alternatives returned by the previous refusal."],
    )


def _alternatives(event: TraceEvent) -> list[ChoosePattern]:
    data = event.content.data or {}
    code = _code(event)
    reason = str(data.get("reason", ""))
    match = re.search(r"exit_map\s*\(\s*target_warp\s*=\s*(-?\d+)\s*\)", reason)
    if match:
        return [
            ScriptPattern(
                kind="script",
                name="exit_map",
                args={"target_warp": ExactValue(kind="exact", value=int(match.group(1)))},
            )
        ]
    if code == "target_required":
        exits = data.get("visible_exits", [])
        indices = [
            int(item["index"])
            for item in exits
            if isinstance(item, Mapping) and isinstance(item.get("index"), int)
        ]
        args: dict[str, ArgumentConstraint] | None = None
        if indices:
            args = {"target_warp": OneOfValues(kind="one_of", values=indices)}
        return [ScriptPattern(kind="script", name="exit_map", args=args)]
    if "exit_map" in reason:
        return [ScriptPattern(kind="script", name="exit_map")]
    values = data.get("visible_grass") or data.get("valid_targets") or []
    coordinates = _coordinates(values)
    if coordinates:
        return [WalkToPattern(kind="walk_to", coordinates=coordinates)]
    names = data.get("alternatives", [])
    alternatives = names if isinstance(names, list) else []
    return [
        ScriptPattern(kind="script", name=str(name))
        for name in alternatives
        if isinstance(name, str)
    ]


def _matches(action: tuple[str, dict[str, object]], pattern: object) -> bool:
    name, args = action
    if isinstance(pattern, ScriptPattern):
        if name != pattern.name:
            return False
        return all(
            _matches_constraint(args.get(key), constraint)
            for key, constraint in (pattern.args or {}).items()
        )
    if isinstance(pattern, WalkToPattern):
        return name == "walk_to" and any(
            args.get("x") == coordinate.x and args.get("y") == coordinate.y
            for coordinate in pattern.coordinates
        )
    if isinstance(pattern, KeyPattern):
        return name == pattern.key and not args
    return False


def _matches_constraint(value: object, constraint: ArgumentConstraint) -> bool:
    if isinstance(constraint, ExactValue):
        return value == constraint.value
    if isinstance(constraint, OneOfValues):
        return value in constraint.values
    return False


def _prompt_refusal_evidence(pair: NodeCallPair, refusal: TraceEvent | None) -> list[EvidenceQuote]:
    if refusal is None:
        return []
    prompt = pair.call.content.prompt or ""
    excerpt = _visible_refusal_excerpt(prompt, refusal)
    return [EvidenceQuote(field="prompt.text", quote=excerpt, phase="in_prompt")] if excerpt else []


def _visible_refusal_excerpt(prompt: str, refusal: TraceEvent) -> str | None:
    """Quote the refusal block that the frozen prompt repeats as history."""
    code = _code(refusal)
    if not code or code not in prompt:
        return None
    data = refusal.content.data or {}
    reason = str(data.get("reason", ""))
    if code == "target_required" and "visible_exits" not in prompt:
        return None
    needs_exit_map = code != "target_required" and "exit_map" in reason
    if needs_exit_map and ("exit_map" not in prompt or "target_warp" not in prompt):
        return None
    anchor = _refusal_anchor(prompt, code, reason)
    if anchor is None:
        return None
    return prompt[max(0, anchor - 120) : anchor + 340].strip()


def _refusal_anchor(prompt: str, code: str, reason: str) -> int | None:
    """Find the most recent place the prompt repeats this refusal."""
    for needle in (f'"code": "{code}"', reason, code):
        if not needle:
            continue
        found = prompt.rfind(needle)
        if found >= 0:
            return found
    return None


def _state_evidence(
    pair: NodeCallPair,
    states: Mapping[tuple[str | None, int], TraceEvent],
    steps: Sequence[int],
) -> list[EvidenceQuote]:
    return [
        EvidenceQuote(
            field=f"write_act_memory.content.after.step_{step}",
            quote=trace_quote(event, "after"),
            phase="post_call",
        )
        for step in steps
        if (event := states.get((pair.call.meta.task_id, step))) is not None
    ]


def _stall_evidence(calls: Sequence[NodeCallPair], steps: Sequence[int]) -> list[EvidenceQuote]:
    by_step = {_step(item.call): item for item in calls}
    return [
        EvidenceQuote(
            field=f"check_stall.content.stall_count.step_{step}",
            quote=trace_quote(item.next_stall, "stall_count"),
            phase="post_call",
        )
        for step in steps
        if (item := by_step.get(step)) is not None and item.next_stall is not None
    ]

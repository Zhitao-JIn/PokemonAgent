"""Detect mechanical choose-rule hits and produce coarse choose candidates."""

from __future__ import annotations

from collections import Counter

from .node_scan_config import REFUSAL_CODES
from .node_scan_models import Candidate, RunInput
from .node_scan_utils import (
    _bare,
    _code,
    _count_call,
    _make_candidate,
    _script,
    _stall,
    _state,
    _step,
)
from .node_trace import NodeCallPair, RunTrace, TraceEvent


def _rules(
    pair: NodeCallPair,
    previous: dict[tuple[str | None, int], NodeCallPair],
    acts: dict[tuple[str | None, int], TraceEvent],
    states: dict[tuple[str | None, int], TraceEvent],
) -> list[str]:
    """Return mechanical C1, C3, and C4 hits for one choose call."""
    step = _step(pair.call)
    task = pair.call.meta.task_id
    if step is None or pair.verdict is None:
        return []
    current = _script(pair.verdict)
    prior_act = acts.get((task, step - 1))
    prior_pair = previous.get((task, step - 1))
    hits: list[str] = []
    if current and current == _script(prior_act) and _code(prior_act) in REFUSAL_CODES:
        hits.append("C1")
    old_state = _state(states.get((task, step - 1)), ("position", "scene", "screen", "ram"))
    new_state = _state(states.get((task, step)), ("position", "scene", "screen", "ram"))
    if (
        current
        and _script(prior_pair.verdict if prior_pair else None) == current
        and _stall(pair) is not None
        and _stall(pair) >= 2
        and old_state is not None
        and old_state == new_state
    ):
        hits.append("C3")
    sequence = [previous.get((task, step - 2)), prior_pair, pair]
    keys = [_bare(item) for item in sequence]
    snapshots = [
        _state(
            states.get((task, _step(item.call))) if item else None,
            ("screen", "ram"),
        )
        for item in sequence
    ]
    stall_keys = [
        item.next_stall.content.stall_key if item and item.next_stall else None for item in sequence
    ]
    if (
        keys[2]
        and keys == [keys[2]] * 3
        and stall_keys[2]
        and stall_keys == [stall_keys[2]] * 3
        and all(state is not None for state in snapshots)
        and len(set(snapshots)) == 1
    ):
        hits.append("C4")
    return hits


def _substitute_code(event: TraceEvent) -> str | None:
    """Return only rejection codes whose result includes an alternative."""
    code = _code(event)
    if event.kind != "act_call" or code not in REFUSAL_CODES:
        return None
    data = event.content.data or {}
    fields = (
        "visible_exits",
        "visible_grass",
        "alternatives",
        "valid_targets",
        "available_targets",
    )
    if any(isinstance(data.get(field), list) and bool(data[field]) for field in fields):
        return code
    reason = data.get("reason")
    markers = ("exit_map", "walk_to", "请先调用", "必须先调用")
    return code if isinstance(reason, str) and any(marker in reason for marker in markers) else None


def _scan_choose(
    spec: RunInput,
    run_id: str,
    outcome: str,
    trace: RunTrace,
    calls: list[NodeCallPair],
    counts: Counter[str],
    candidates: list[Candidate],
) -> None:
    """Count all choose calls and append C1, C3, C4 rough candidates."""
    previous = {(p.call.meta.task_id, _step(p.call)): p for p in calls if _step(p.call) is not None}
    acts = {
        (e.meta.task_id, _step(e)): e
        for e in trace.events
        if e.kind == "act_call" and _step(e) is not None
    }
    states: dict[tuple[str | None, int], TraceEvent] = {}
    for event in trace.events:
        after = event.content.after
        if event.kind == "write_act_memory" and after is not None:
            try:
                state_step = int(after["step"])
            except (KeyError, TypeError, ValueError):
                continue
            states[(event.meta.task_id, state_step)] = event
    for pair in calls:
        _count_call(counts, "choose", pair, outcome, trace.events)
        action = _script(pair.verdict)
        prior_step = (_step(pair.call) or 0) - 1
        for rule in _rules(pair, previous, acts, states):
            counts[f"rule|{rule}"] += 1
            candidate_action = action
            if rule == "C4" and candidate_action is None:
                bare = _bare(pair)
                candidate_action = (bare, {}) if bare else None
            candidates.append(
                _make_candidate(
                    spec,
                    run_id,
                    outcome,
                    pair,
                    rule,
                    trace.events,
                    candidate_action,
                    _code(acts.get((pair.call.meta.task_id, prior_step))),
                )
            )

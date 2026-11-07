"""Mechanical judge-rule predicates supporting H3, H4, and H4b."""

from __future__ import annotations

from collections.abc import Sequence

from .node_prelabel_frames import _same_unit_event
from .node_scan_models import Attempt
from .node_scan_utils import _state, _step
from .node_trace import NodeCallPair, RunTrace, TraceEvent


def _last_in_unit(pair: NodeCallPair, calls: Sequence[NodeCallPair]) -> bool:
    """Return whether this call is the last judge call of its unit in the run."""
    siblings = [
        item for item in calls if item.layer == pair.layer and _unit_key(item) == _unit_key(pair)
    ]
    return bool(siblings) and siblings[-1].call.uuid == pair.call.uuid


def _unit_key(pair: NodeCallPair) -> str:
    """Return the unit identity a judge call belongs to."""
    if pair.layer == "task":
        return str(pair.call.meta.task_id or "")
    if pair.layer == "episode":
        return str(pair.call.meta.episode_id or "")
    return str(pair.call.meta.run_id or "")


def _run_mismatch(decision: str | None, outcome: str | None) -> bool:
    """Return whether a terminal run decision contradicts the mechanical outcome."""
    return (outcome == "fail" and decision == "achieved") or (
        outcome == "pass" and decision in {"continue", "blocked"}
    )


def _run_match(decision: str | None, outcome: str | None) -> bool:
    """Return whether a terminal run decision agrees with the mechanical outcome."""
    return (outcome == "pass" and decision == "achieved") or (
        outcome == "fail" and decision in {"continue", "blocked"}
    )


def unit_agrees(layer: str, decision: str | None, outcome: str | None) -> bool:
    """Return whether a terminal unit decision agrees with the mechanical run outcome."""
    if outcome not in {"pass", "fail"} or decision is None:
        return False
    if layer == "run":
        return _run_match(decision, outcome)
    return outcome == "pass" and decision == "achieved"


def _no_progress_then_achieved(
    pair: NodeCallPair, calls: Sequence[NodeCallPair], trace: RunTrace
) -> bool:
    """Return whether two unchanged actions preceded a later achieved verdict."""
    events = _no_progress_state_events(pair, calls, trace)
    states = [_state(event, ("position", "scene", "screen", "ram")) for event in events]
    return len(states) >= 2 and all(state is not None for state in states) and len(set(states)) == 1


def _no_progress_state_events(
    pair: NodeCallPair, calls: Sequence[NodeCallPair], trace: RunTrace
) -> list[TraceEvent]:
    """Collect the unchanged after-state events between this call and a later achieved."""
    later = _later_achieved(pair, calls)
    if later is None:
        return []
    start = (pair.call.ended_at, pair.call.seq)
    end = (later.call.ended_at, later.call.seq)
    actions = [
        event
        for event in trace.events
        if event.kind == "act_call"
        and _same_unit_event(pair, event)
        and start < (event.ended_at, event.seq) < end
    ]
    states = [_state_event_after(action, trace.events) for action in actions]
    if len(actions) < 2 or any(state is None for state in states):
        return []
    return [state for state in states if state is not None]


def _state_event_after(action: TraceEvent, events: Sequence[TraceEvent]) -> TraceEvent | None:
    """Find the act-memory snapshot written for the same step as one action."""
    step = _step(action)
    return next(
        (
            event
            for event in events
            if event.kind == "write_act_memory"
            and event.meta.task_id == action.meta.task_id
            and event.meta.episode_id == action.meta.episode_id
            and event.content.after is not None
            and step is not None
            and str(event.content.after.get("step")) == str(step)
        ),
        None,
    )


def _later_achieved(pair: NodeCallPair, calls: Sequence[NodeCallPair]) -> NodeCallPair | None:
    """Find the next achieved verdict in the same unit."""
    return next(
        (
            item
            for item in calls
            if item.layer == pair.layer
            and _unit_key(item) == _unit_key(pair)
            and (item.call.ended_at, item.call.seq) > (pair.call.ended_at, pair.call.seq)
            and item.verdict is not None
            and item.verdict.content.decision == "achieved"
        ),
        None,
    )


def _episode_count(calls: Sequence[NodeCallPair]) -> int:
    """Count distinct episode units among episode-layer judge calls."""
    return len(
        {
            item.call.meta.episode_id
            for item in calls
            if item.layer == "episode" and item.call.meta.episode_id
        }
    )


def _hard_positive(
    pair: NodeCallPair, calls: Sequence[NodeCallPair], attempt: Attempt, *, adjacent: bool = True
) -> bool:
    """Return whether a continue verdict preludes a mechanically passing parent unit."""
    if pair.layer not in {"episode", "run"} or attempt.mechanical_outcome != "pass":
        return False
    if _lower_achieved(pair, calls, adjacent=adjacent) is None:
        return False
    return pair.layer == "run" or _episode_count(calls) == 1


def _previous_lower_achieved(
    pair: NodeCallPair, calls: Sequence[NodeCallPair]
) -> NodeCallPair | None:
    """Find an immediately preceding achieved child verdict in the same parent unit."""
    return _lower_achieved(pair, calls, adjacent=True)


def _earlier_lower_achieved(
    pair: NodeCallPair, calls: Sequence[NodeCallPair]
) -> NodeCallPair | None:
    """Find any earlier achieved child verdict in the same parent unit."""
    return _lower_achieved(pair, calls, adjacent=False)


def _lower_achieved(
    pair: NodeCallPair, calls: Sequence[NodeCallPair], *, adjacent: bool
) -> NodeCallPair | None:
    """Find a prior achieved child verdict, optionally requiring adjacency."""
    expected = "task" if pair.layer == "episode" else "episode" if pair.layer == "run" else ""
    previous = sorted(
        (
            item
            for item in calls
            if item.call.meta.run_id == pair.call.meta.run_id
            and (item.call.ended_at, item.call.seq) < (pair.call.ended_at, pair.call.seq)
        ),
        key=lambda item: (item.call.ended_at, item.call.seq),
    )
    candidates = previous[-1:] if adjacent else previous
    return next(
        (item for item in reversed(candidates) if _is_lower_achieved(item, expected, pair)),
        None,
    )


def _is_lower_achieved(item: NodeCallPair, expected: str, pair: NodeCallPair) -> bool:
    """Return whether one prior call is an achieved child of the parent unit."""
    if item.layer != expected or item.verdict is None:
        return False
    if item.verdict.content.decision != "achieved":
        return False
    return pair.layer != "episode" or item.call.meta.episode_id == pair.call.meta.episode_id


def judge_needs_human(rule: str, layer: str) -> bool:
    """Decide whether a rule hit still requires a human label ruling."""
    if rule in {"H1", "H5"}:
        return layer != "run"
    return rule in {"H3", "H4", "H4b"}


__all__ = [
    "_earlier_lower_achieved",
    "_episode_count",
    "_hard_positive",
    "_last_in_unit",
    "_later_achieved",
    "_lower_achieved",
    "_no_progress_state_events",
    "_no_progress_then_achieved",
    "_previous_lower_achieved",
    "_run_match",
    "_run_mismatch",
    "judge_needs_human",
    "unit_agrees",
]

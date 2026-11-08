"""Read frame facts and unit-scoped review context from baseline traces."""

from __future__ import annotations

import json

from .node_trace import NodeCallPair, RunTrace, TraceEvent

_RAM_KEYS = ("in_battle", "party", "bag", "money", "battle")


def _same_unit_event(pair: NodeCallPair, event: TraceEvent) -> bool:
    """Return whether an event belongs to the same task, episode, or run unit."""
    if pair.layer == "task":
        return event.meta.task_id == pair.call.meta.task_id
    if pair.layer == "episode":
        return event.meta.episode_id == pair.call.meta.episode_id
    return event.meta.run_id == pair.call.meta.run_id


def _target_criterion(prompt: str) -> str:
    """Extract the goal criterion text carried by a frozen prompt."""
    lines = prompt.splitlines()
    for index, line in enumerate(lines):
        heading = line.strip().lstrip("#").strip().lower()
        if heading not in {"目标", "目标判据", "success criteria", "goal"}:
            continue
        content = []
        for following in lines[index + 1 :]:
            value = following.strip()
            if value.startswith("#"):
                break
            if value:
                content.append(value)
        if content:
            return " ".join(content)
    return "goal criterion must be checked against the frozen prompt"


def frame_summary(frame: TraceEvent | None) -> str:
    """Serialize frame facts carried by one sense_frame event."""
    if frame is None:
        return "same-frame sense_frame unavailable"
    facts = frame.content.facts
    ram = frame.content.ram or {}
    summary = {
        "scene": frame.content.scene or facts.get("scene"),
        "place": frame.content.place,
        "screen": facts.get("screen"),
        "dialog_text": facts.get("dialog_text"),
        "ram": {key: ram.get(key) for key in _RAM_KEYS if key in ram},
    }
    return json.dumps(summary, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _same_frame(pair: NodeCallPair, trace: RunTrace) -> str:
    """Summarize the last same-unit sense_frame before the sampled call."""
    frame = next(
        (
            event
            for event in reversed(trace.events)
            if event.kind == "sense_frame"
            and _same_unit_event(pair, event)
            and (event.ended_at, event.seq) < (pair.call.ended_at, pair.call.seq)
        ),
        None,
    )
    return frame_summary(frame)


def event_frame_summary(trace: RunTrace, event: TraceEvent) -> str:
    """Summarize the last sense_frame before a located event, ignoring task identity."""
    frame = next(
        (
            candidate
            for candidate in reversed(trace.events)
            if candidate.kind == "sense_frame"
            and (candidate.ended_at, candidate.seq) < (event.ended_at, event.seq)
        ),
        None,
    )
    return frame_summary(frame)


def _review_context(pair: NodeCallPair, trace: RunTrace) -> list[str]:
    """Build the criterion and frame notes shown on the review page."""
    prompt = pair.call.content.prompt or ""
    criterion = _target_criterion(prompt)
    return [f"target_criterion:{criterion[:500]}", f"same_frame:{_same_frame(pair, trace)}"]


__all__ = [
    "event_frame_summary",
    "frame_summary",
    "_review_context",
    "_same_frame",
    "_same_unit_event",
    "_target_criterion",
]

"""Build pending cases and deterministic review artifacts from trace evidence."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path

from .node_case import (
    CaseSource,
    Coordinate,
    EvidenceQuote,
    FrozenPrompt,
    LabelReview,
    NodeCase,
    NodeLabel,
)
from .node_prelabel_frames import _same_frame
from .node_prelabel_models import Candidate, json_value
from .node_prelabel_models import (
    case_id as _case_id,
)
from .node_scan_models import RunInput
from .node_scan_utils import _scene, _step
from .node_trace import NodeCallPair, RunTrace, TraceEvent


def make_trace_candidate(
    spec: RunInput,
    run_id: str,
    pair: NodeCallPair,
    trace: RunTrace,
    label: NodeLabel,
    rule_id: str,
    evidence: Sequence[EvidenceQuote],
    *,
    needs_human_check: bool = False,
    notes: Sequence[str] = (),
) -> Candidate:
    """Create a pending candidate from one paired baseline invocation."""
    call = pair.call
    case = _trace_case(spec, run_id, pair, trace, label, rule_id, evidence)
    review_notes = list(notes)
    if pair.node == "choose":
        review_notes.append(f"same_frame:{_same_frame(pair, trace)}")
    step = _step(call)
    review_notes.append(f"trace_step:{step if step is not None else 'unknown'}")
    return Candidate(
        case=case,
        rule_id=rule_id,
        proposed=label,
        needs_human_check=needs_human_check,
        notes=review_notes,
    )


def _trace_case(
    spec: RunInput,
    run_id: str,
    pair: NodeCallPair,
    trace: RunTrace,
    label: NodeLabel,
    rule_id: str,
    evidence: Sequence[EvidenceQuote],
) -> NodeCase:
    call = pair.call
    task_id = call.meta.task_id or ""
    prompt_text = call.content.prompt or ""
    tags = [spec.tier, pair.node, f"rule_{rule_id}"]
    if not prompt_text or (pair.layer == "task" and not task_id):
        tags.append("source_incomplete")
    scene = _scene(trace.events, call) if pair.node == "choose" else None
    keys = _action_keys(trace.events, call) if pair.node == "choose" else []
    if pair.node == "choose" and not keys:
        tags.append("keys_missing")
    case = NodeCase(
        case_id=_case_id(
            spec.tier, spec.sample_id, spec.time_index, pair.node, _step(call), rule_id, call.uuid
        ),
        node=pair.node,
        tier=spec.tier,
        layer=pair.layer if pair.node == "judge" else "task",
        source=CaseSource(
            baseline=spec.baseline,
            sample_id=spec.sample_id,
            time_index=spec.time_index,
            run_id=call.meta.run_id or run_id,
            task_id=task_id,
            trace_uuid=call.uuid,
            trace_seq=call.seq,
            trace_file=call.file,
        ),
        prompt=_trace_prompt(call, prompt_text),
        prompt_origin="baseline_871",
        images=list(call.content.images),
        scene=scene,
        keys=keys,
        baseline_output=call.content.raw or "",
        label=label,
        label_review=LabelReview(
            status="pending", reviewed_at="", evidence=list(evidence), note="pending user review"
        ),
        tags=sorted(set(tags)),
    )
    case.assert_prompt_is_unleaked()
    return case


def _trace_prompt(call: TraceEvent, text: str) -> FrozenPrompt:
    return FrozenPrompt(
        task=call.content.prompt_task or "unknown",
        version=call.content.prompt_version or "unknown",
        hash=call.content.prompt_hash or "unknown",
        text=text,
    )


def _action_keys(events: Sequence[TraceEvent], call: TraceEvent) -> list[str]:
    for event in reversed(events):
        if (
            event.kind == "get_action_space"
            and event.meta.task_id == call.meta.task_id
            and event.meta.episode_id == call.meta.episode_id
            and _step(event) == _step(call)
            and (event.ended_at, event.seq) < (call.ended_at, call.seq)
        ):
            content = event.content.model_dump(mode="json")
            names = content.get("names", [])
            return [str(name) for name in names] if isinstance(names, list) else []
    return []


def _state_events(events: Sequence[TraceEvent]) -> dict[tuple[str | None, int], TraceEvent]:
    result: dict[tuple[str | None, int], TraceEvent] = {}
    for event in events:
        after = event.content.after
        if event.kind != "write_act_memory" or after is None:
            continue
        try:
            result[(event.meta.task_id, int(after["step"]))] = event
        except (KeyError, TypeError, ValueError):
            continue
    return result


def coordinates(values: object) -> list[Coordinate]:
    """Parse a list of map coordinate pairs without inventing entries."""
    result: list[Coordinate] = []
    if not isinstance(values, list):
        return result
    for item in values:
        if isinstance(item, Mapping):
            x, y = item.get("x"), item.get("y")
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            x, y = item
        else:
            continue
        if isinstance(x, int) and isinstance(y, int):
            result.append(Coordinate(x=x, y=y))
    return result


__all__ = ["coordinates", "make_trace_candidate", "trace_quote"]


def trace_quote(event: TraceEvent, field: str) -> str:
    """Return the original JSON field excerpt from a trace event file."""
    raw_text = Path(event.file).read_text(encoding="utf-8")
    raw_event = json.loads(raw_text)
    raw_content = raw_event.get("content", {})
    content = json.loads(raw_content) if isinstance(raw_content, str) else raw_content
    value = content.get(field) if isinstance(content, Mapping) else None
    source_text = raw_content if isinstance(raw_content, str) else raw_text
    start_from = 0 if isinstance(raw_content, str) else raw_text.find('"content"')
    token = json.dumps(field)
    match = re.search(re.escape(token) + r"\s*:", source_text[start_from:])
    if match is None:
        return f"{token}:{json_value(value)}"
    start = start_from + match.start()
    value_start = source_text.find(":", start) + 1
    while value_start < len(source_text) and source_text[value_start].isspace():
        value_start += 1
    try:
        _, width = json.JSONDecoder().raw_decode(source_text[value_start:])
    except json.JSONDecodeError:
        return f"{token}:{json_value(value)}"
    return source_text[start : value_start + width].strip()

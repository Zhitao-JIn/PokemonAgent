"""Read and pair model-call trace events for single-node dataset mining."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class TraceMeta(BaseModel):
    model_config = ConfigDict(extra="allow")

    run_id: str | None = None
    source: str | None = None
    episode_id: str | None = None
    task_id: str | None = None
    step: int | str | None = None


class ScriptAction(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    args: dict[str, object] = Field(default_factory=dict)


class SequenceAction(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    times: int | str = 1
    args: dict[str, object] = Field(default_factory=dict)


class TraceContent(BaseModel):
    model_config = ConfigDict(extra="allow")

    raw: str | None = None
    prompt: str | None = None
    prompt_task: str | None = None
    prompt_version: str | None = None
    prompt_hash: str | None = None
    images: list[str] = Field(default_factory=list)
    sequence: list[SequenceAction] = Field(default_factory=list)
    script: ScriptAction | str | None = None
    args: dict[str, object] = Field(default_factory=dict)
    code: str | int | None = None
    data: dict[str, object] | None = None
    before: dict[str, object] | None = None
    after: dict[str, object] | None = None
    facts: dict[str, object] = Field(default_factory=dict)
    place: dict[str, object] | None = None
    ram: dict[str, object] | None = None
    observations: list[dict[str, object]] = Field(default_factory=list)
    scene: str | None = None
    decision: str | None = None
    termination: str | None = None
    judge_trigger: str | None = None
    stall_count: str | int | None = None
    stall_key: str | None = None


class TraceEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    uuid: str
    seq: int
    kind: str
    type: str
    started_at: float
    ended_at: float
    meta: TraceMeta
    content: TraceContent
    file: str


class TraceParseFailure(BaseModel):
    file: str
    error_type: str
    message: str


class RunTrace(BaseModel):
    run_directory: str
    run_id: str
    file_count: int
    events: list[TraceEvent]
    parse_failures: list[TraceParseFailure]


class NodeCallPair(BaseModel):
    node: Literal["choose", "judge"]
    layer: Literal["task", "episode", "run", "unknown"]
    call: TraceEvent
    verdict: TraceEvent | None = None
    act_events: list[TraceEvent] = Field(default_factory=list)
    next_stall: TraceEvent | None = None


class PairedRunTrace(BaseModel):
    choose_calls: list[NodeCallPair]
    judge_calls: list[NodeCallPair]
    choose_missing_verdicts: int
    choose_missing_acts: int
    judge_missing_verdicts: int


def _read_trace_file(path: Path) -> tuple[TraceEvent | None, TraceParseFailure | None]:
    try:
        raw_event = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw_event, dict):
            raise ValueError("trace event root must be a JSON object")
        event_data = dict(raw_event)
        if isinstance(event_data.get("meta"), str):
            event_data["meta"] = json.loads(event_data["meta"])
        if isinstance(event_data.get("content"), str):
            event_data["content"] = json.loads(event_data["content"])
        event_data["file"] = path.as_posix()
        event = TraceEvent.model_validate(event_data)
        return event, None
    except (
        OSError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ValidationError,
        TypeError,
        ValueError,
    ) as exc:
        failure = TraceParseFailure(
            file=path.as_posix(),
            error_type=type(exc).__name__,
            message=str(exc),
        )
        return None, failure


def read_run_trace(
    run_directory: str | Path,
    *,
    max_workers: int | None = None,
    progress: bool = True,
) -> RunTrace:
    """Read a run's trace files concurrently and sort by ended_at, then seq.

    Precondition: run_directory exists and is a directory.
    Postcondition: every trace JSON file is either an event or a named parse failure.
    """
    directory = Path(run_directory)
    assert directory.is_dir(), f"run directory does not exist: {directory}"
    assert max_workers is None or max_workers > 0, "max_workers must be positive"

    trace_directory = directory / "trace"
    files = sorted(trace_directory.glob("*.json"), key=lambda path: path.name)
    worker_count = max_workers or min(32, max(1, len(files)))
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        results = list(executor.map(_read_trace_file, files))

    events = sorted(
        [event for event, _ in results if event is not None],
        key=lambda event: (event.ended_at, event.seq),
    )
    failures = sorted(
        [failure for _, failure in results if failure is not None], key=lambda failure: failure.file
    )
    run_id = next((event.meta.run_id for event in events if event.meta.run_id), directory.name)
    result = RunTrace(
        run_directory=directory.as_posix(),
        run_id=run_id,
        file_count=len(files),
        events=events,
        parse_failures=failures,
    )
    assert len(result.events) + len(result.parse_failures) == result.file_count
    assert [(event.ended_at, event.seq) for event in result.events] == sorted(
        (event.ended_at, event.seq) for event in result.events
    )
    if progress:
        print(
            f"[node-trace] {result.run_id}: {len(result.events)}/{result.file_count} "
            f"events, {len(result.parse_failures)} parse failures"
        )
    return result


def _step(event: TraceEvent) -> int | None:
    try:
        return int(event.meta.step) if event.meta.step is not None else None
    except (TypeError, ValueError):
        return None


def _pair_key(event: TraceEvent, node: Literal["choose", "judge"]) -> tuple[object, ...]:
    step = _step(event)
    if node == "judge":
        return event.meta.run_id, event.meta.source, event.meta.task_id, step
    return event.meta.run_id, event.meta.task_id, step


def _judge_layer(event: TraceEvent) -> Literal["task", "episode", "run", "unknown"]:
    episode_source = not event.meta.task_id and event.meta.episode_id != event.meta.run_id
    return {
        "task.review_and_judge": "task",
        "episode.review_and_judge": "episode",
        "run.review_and_judge": "run",
        "review_and_judge": "episode" if episode_source else "unknown",
    }.get(event.meta.source, "unknown")


def _next_call_index(
    events: list[TraceEvent],
    start: int,
    key: tuple[object, ...],
    node: Literal["choose", "judge"],
    call_kind: str,
) -> int:
    return next(
        (
            index
            for index in range(start + 1, len(events))
            if events[index].kind == call_kind and _pair_key(events[index], node) == key
        ),
        len(events),
    )


def _next_verdict(
    events: list[TraceEvent],
    start: int,
    end: int,
    key: tuple[object, ...],
    node: Literal["choose", "judge"],
    verdict_kind: str,
) -> TraceEvent | None:
    return next(
        (
            event
            for event in events[start + 1 : end]
            if event.kind == verdict_kind and _pair_key(event, node) == key
        ),
        None,
    )


def _matching_acts(
    events: list[TraceEvent],
    start: int,
    end: int,
    lower_position: int,
    call: TraceEvent,
    positions: dict[str, int],
) -> list[TraceEvent]:
    return [
        event
        for event in events[start + 1 : end]
        if event.kind == "act_call"
        and positions[event.uuid] > lower_position
        and _pair_key(event, "choose") == _pair_key(call, "choose")
    ]


def _next_stall(
    events: list[TraceEvent],
    call: TraceEvent,
    step: int | None,
    after_position: int,
    positions: dict[str, int],
) -> TraceEvent | None:
    if step is None:
        return None
    key = (call.meta.run_id, call.meta.task_id, step + 1)
    return next(
        (
            event
            for event in events
            if event.kind == "check_stall"
            and positions[event.uuid] > after_position
            and _pair_key(event, "choose") == key
            and _step(event) == step + 1
        ),
        None,
    )


def _pair_one_kind(
    events: list[TraceEvent],
    *,
    node: Literal["choose", "judge"],
    call_kind: str,
    verdict_kind: str,
) -> list[NodeCallPair]:
    paired: list[NodeCallPair] = []
    positions = {event.uuid: index for index, event in enumerate(events)}
    for call_index, call in enumerate(events):
        if call.kind != call_kind:
            continue
        call_key = _pair_key(call, node)
        next_index = _next_call_index(events, call_index, call_key, node, call_kind)
        verdict = _next_verdict(events, call_index, next_index, call_key, node, verdict_kind)
        lower_position = positions[verdict.uuid] if verdict is not None else call_index
        acts = _matching_acts(events, call_index, next_index, lower_position, call, positions)
        next_step = _step(call)
        last_position = positions[acts[-1].uuid] if acts else lower_position
        stall = _next_stall(events, call, next_step, last_position, positions)
        next_stall = stall if node == "choose" else None
        paired.append(
            NodeCallPair(
                node=node,
                layer=_judge_layer(call) if node == "judge" else "task",
                call=call,
                verdict=verdict,
                act_events=acts,
                next_stall=next_stall,
            )
        )
    return paired


def pair_node_calls(trace: RunTrace) -> PairedRunTrace:
    """Pair choose and judge model calls with same-step outcomes and action results.

    Precondition: trace.events is ordered by (ended_at, seq).
    Postcondition: a verdict or action result is attached to at most one model call.
    """
    assert [(event.ended_at, event.seq) for event in trace.events] == sorted(
        (event.ended_at, event.seq) for event in trace.events
    )
    choose_calls = _pair_one_kind(
        trace.events,
        node="choose",
        call_kind="choose_call",
        verdict_kind="choose_verdict",
    )
    judge_calls = _pair_one_kind(
        trace.events,
        node="judge",
        call_kind="judge_call",
        verdict_kind="judge_verdict",
    )
    return PairedRunTrace(
        choose_calls=choose_calls,
        judge_calls=judge_calls,
        choose_missing_verdicts=sum(pair.verdict is None for pair in choose_calls),
        choose_missing_acts=sum(not pair.act_events for pair in choose_calls),
        judge_missing_verdicts=sum(pair.verdict is None for pair in judge_calls),
    )

"""Usage examples for reading and pairing node-call trace events."""

import json
from pathlib import Path

from evals.common.node_trace import pair_node_calls, read_run_trace


def _write_event(
    path: Path,
    *,
    sequence: int,
    kind: str,
    ended_at: float,
    source: str,
    content: dict[str, object],
) -> None:
    """Write one synthetic trace event with the same JSON-string payloads as disk traces."""
    event = {
        "uuid": f"event-{sequence}",
        "seq": sequence,
        "kind": kind,
        "type": "model_call" if kind.endswith("_call") else "llm_outcome",
        "started_at": ended_at,
        "ended_at": ended_at,
        "meta": json.dumps(
            {
                "run_id": "run-1",
                "source": source,
                "episode_id": "episode-1",
                "task_id": "task-1",
                "step": 1,
            }
        ),
        "content": json.dumps(content),
    }
    path.write_text(json.dumps(event), encoding="utf-8")


def _write_synthetic_run(run: Path) -> None:
    """Write choose/judge examples, a same-time ordering tie, and one malformed trace file."""
    trace_dir = run / "trace"
    trace_dir.mkdir(parents=True)
    events = [
        ("z-call.json", 2, "choose_call", 2.0, "plan_task", {"prompt": "choose prompt"}),
        (
            "a-judge-call.json",
            5,
            "judge_call",
            5.0,
            "task.review_and_judge",
            {"prompt": "judge prompt"},
        ),
        (
            "b-choose-verdict.json",
            3,
            "choose_verdict",
            3.0,
            "plan_task",
            {"key": "a"},
        ),
        ("c-act.json", 4, "act_call", 3.0, "act", {"script": "talk", "code": "ok"}),
        (
            "d-judge-verdict.json",
            6,
            "judge_verdict",
            6.0,
            "task.review_and_judge",
            {"decision": "continue", "termination": ""},
        ),
    ]
    for filename, sequence, kind, ended_at, source, content in events:
        _write_event(
            trace_dir / filename,
            sequence=sequence,
            kind=kind,
            ended_at=ended_at,
            source=source,
            content=content,
        )
    (trace_dir / "broken.json").write_text("{", encoding="utf-8")


def test_run_trace_sorts_events_and_counts_bad_files(tmp_path: Path) -> None:
    """Read a synthetic run ordered by end time and sequence."""
    run = tmp_path / "run-1"
    _write_synthetic_run(run)
    trace = read_run_trace(run, max_workers=3, progress=False)

    assert [event.seq for event in trace.events] == [2, 3, 4, 5, 6]
    assert len(trace.parse_failures) == 1
    assert trace.parse_failures[0].file.endswith("broken.json")


def test_node_calls_pair_with_verdicts_and_action_results(tmp_path: Path) -> None:
    """Pair synthetic choose and judge calls with their trace outcomes."""
    run = tmp_path / "run-1"
    _write_synthetic_run(run)
    trace = read_run_trace(run, max_workers=3, progress=False)
    paired = pair_node_calls(trace)

    assert paired.choose_missing_verdicts == 0
    assert paired.choose_missing_acts == 0
    assert paired.judge_missing_verdicts == 0
    assert paired.choose_calls[0].verdict.seq == 3
    assert paired.choose_calls[0].verdict.content.key == "a"
    assert paired.choose_calls[0].act_events[0].seq == 4
    assert paired.judge_calls[0].layer == "task"
    assert paired.judge_calls[0].verdict.content.decision == "continue"

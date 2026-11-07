"""Show how source locators and frame facts are recovered for frozen node cases."""

from __future__ import annotations

import json
from pathlib import Path

from evals.common.node_case import ChooseLabel, EvidenceQuote, JudgeLabel, ScriptPattern
from evals.common.node_prelabel_models import Candidate
from evals.common.node_prelabel_review import make_trace_candidate
from evals.common.node_prelabel_sources import (
    BaselineIndex,
    apply_source_evidence,
    missing_source_fields,
)
from evals.common.node_scan_models import RunInput
from evals.common.node_trace import (
    NodeCallPair,
    RunTrace,
    ScriptAction,
    TraceContent,
    TraceEvent,
    TraceMeta,
)

_RAW = '{"decision":"achieved"}'


def _run_input() -> RunInput:
    return RunInput(
        baseline="synthetic",
        tier="short",
        sample_id="sample-1",
        time_index=1,
        directory=Path("synthetic"),
    )


def _event(
    seq: int,
    kind: str,
    step: int,
    *,
    task_id: str = "",
    layer: str = "task",
    content: TraceContent | None = None,
    file: str = "synthetic.json",
) -> TraceEvent:
    return TraceEvent(
        uuid=f"uuid-{seq}",
        seq=seq,
        kind=kind,
        type="synthetic",
        started_at=float(seq),
        ended_at=float(seq),
        meta=TraceMeta(
            run_id="run-1",
            source=f"{layer}.review_and_judge",
            episode_id="episode-1",
            task_id=task_id,
            step=step,
        ),
        content=content or TraceContent(),
        file=file,
    )


def _call_content() -> TraceContent:
    return TraceContent(
        raw=_RAW,
        prompt="goal: arrive at the mart",
        prompt_task="judge_success",
        prompt_version="v16",
        prompt_hash="abc",
        decision="achieved",
    )


def _judge_pair(tmp_path: Path, *, task_id: str, layer: str) -> tuple[NodeCallPair, RunTrace]:
    call = _event(2, "judge_call", 1, task_id=task_id, layer=layer, content=_call_content())
    verdict = _event(3, "judge_verdict", 1, task_id=task_id, layer=layer)
    pair = NodeCallPair(node="judge", layer=layer, call=call, verdict=verdict)
    trace = RunTrace(
        run_directory=str(tmp_path),
        run_id="run-1",
        file_count=2,
        events=[call, verdict],
        parse_failures=[],
    )
    return pair, trace


def _judge_candidate(pair: NodeCallPair, trace: RunTrace) -> Candidate:
    label = JudgeLabel(
        expected_decision="continue", error_type="false_achieved", basis="mechanical"
    )
    evidence = [EvidenceQuote(field="judge_call.content.raw", quote=_RAW, phase="in_prompt")]
    return make_trace_candidate(_run_input(), "run-1", pair, trace, label, "H1", evidence)


def _choose_pair(tmp_path: Path, *, task_id: str) -> tuple[NodeCallPair, RunTrace]:
    call = _event(2, "choose_call", 1, task_id=task_id)
    verdict = _event(
        3,
        "choose_verdict",
        1,
        task_id=task_id,
        content=TraceContent(script=ScriptAction(name="walk_to", args={"x": 13, "y": 5})),
    )
    pair = NodeCallPair(node="choose", layer="task", call=call, verdict=verdict, act_events=[])
    trace = RunTrace(
        run_directory=str(tmp_path),
        run_id="run-1",
        file_count=2,
        events=[call, verdict],
        parse_failures=[],
    )
    return pair, trace


def _legacy(
    candidate: Candidate, *, task_id: str = "unknown", trace_file: str = "unknown"
) -> Candidate:
    case = candidate.case
    return candidate.model_copy(
        update={
            "case": case.model_copy(
                update={
                    "tags": sorted({*case.tags, "legacy"}),
                    "source": case.source.model_copy(
                        update={"task_id": task_id, "trace_file": trace_file}
                    ),
                }
            )
        }
    )


def test_episode_layer_case_does_not_require_a_task_id(tmp_path: Path) -> None:
    pair, trace = _judge_pair(tmp_path, task_id="", layer="episode")

    candidate = _judge_candidate(pair, trace)

    assert candidate.case.source.task_id == ""
    assert "source_incomplete" not in candidate.case.tags
    assert "task_id" not in missing_source_fields(candidate.case)


def test_task_layer_case_without_task_id_stays_incomplete(tmp_path: Path) -> None:
    pair, trace = _choose_pair(tmp_path, task_id="")

    label = ChooseLabel(rule="forbid", patterns=[ScriptPattern(kind="script", name="walk_to")])
    candidate = make_trace_candidate(
        _run_input(),
        "run-1",
        pair,
        trace,
        label,
        "C0",
        [EvidenceQuote(field="act_call.content.code", quote='"code":"ok"', phase="post_call")],
    )

    assert "source_incomplete" in candidate.case.tags
    assert "task_id" in missing_source_fields(candidate.case)


def test_legacy_case_recovers_locator_and_frame_from_the_baseline(tmp_path: Path) -> None:
    pair, trace = _judge_pair(tmp_path, task_id="run-1", layer="run")
    candidate = _legacy(_judge_candidate(pair, trace))
    index = BaselineIndex({("sample-1", 1): trace})

    recovered = apply_source_evidence([candidate], index)[0]

    assert recovered.case.source.task_id == "run-1"
    assert recovered.case.source.trace_file == pair.call.file
    assert "source_incomplete" not in recovered.case.tags
    assert any(note.startswith("source_recovered:task_id") for note in recovered.notes)
    assert any(
        note.startswith("same_frame:same-frame sense_frame unavailable") for note in recovered.notes
    )


def test_legacy_case_without_a_baseline_match_keeps_its_warning(tmp_path: Path) -> None:
    pair, trace = _judge_pair(tmp_path, task_id="run-1", layer="run")
    candidate = _legacy(_judge_candidate(pair, trace), task_id="unknown")

    recovered = apply_source_evidence([candidate], BaselineIndex({}))[0]

    assert "source_incomplete" in recovered.case.tags
    assert any(
        note.startswith("same_frame:same-frame sense_frame unavailable") for note in recovered.notes
    )


def test_frame_facts_come_from_sense_frame_content(tmp_path: Path) -> None:
    pair, trace = _judge_pair(tmp_path, task_id="run-1", layer="run")
    frame = _event(
        1,
        "sense_frame",
        0,
        task_id="run-1",
        layer="run",
        content=TraceContent(
            facts={"screen": "MART", "dialog_text": "Hello"},
            ram={"money": 100},
            scene="walk",
            place={"map_id": 42, "x": 2, "y": 5},
        ),
    )
    trace = trace.model_copy(update={"events": [frame, pair.call, pair.verdict], "file_count": 3})
    candidate = _legacy(_judge_candidate(pair, trace))
    index = BaselineIndex({("sample-1", 1): trace})

    recovered = apply_source_evidence([candidate], index)[0]

    note = next(item for item in recovered.notes if item.startswith("same_frame:"))
    summary = json.loads(note.removeprefix("same_frame:"))
    assert summary["screen"] == "MART"
    assert summary["dialog_text"] == "Hello"
    assert summary["ram"] == {"money": 100}

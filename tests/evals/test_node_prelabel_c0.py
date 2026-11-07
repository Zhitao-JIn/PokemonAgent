"""Show how C0 samples are gated on a deterministic world rejection."""

from __future__ import annotations

import json
from pathlib import Path

from evals.common.node_case import ChooseLabel
from evals.common.node_prelabel_act_codes import classify_act_code
from evals.common.node_prelabel_choose import build_choose_candidates
from evals.common.node_prelabel_choose_c0 import choose_c0_rule_hit
from evals.common.node_scan_models import RunInput
from evals.common.node_trace import (
    NodeCallPair,
    RunTrace,
    ScriptAction,
    TraceContent,
    TraceEvent,
    TraceMeta,
)

_REJECTED = {"pos": {"x": 10, "y": 2}}


def _event(
    uuid: str, seq: int, kind: str, *, content: TraceContent, file: str = "synthetic.json"
) -> TraceEvent:
    return TraceEvent(
        uuid=uuid,
        seq=seq,
        kind=kind,
        type="synthetic",
        started_at=float(seq),
        ended_at=float(seq),
        meta=TraceMeta(
            run_id="run-1",
            source="task.review_and_judge",
            episode_id="episode-1",
            task_id="task-1",
            step=1,
        ),
        content=content,
        file=file,
    )


def _pair(code: str | None, *, file: str = "synthetic.json") -> NodeCallPair:
    action = ScriptAction(name="walk_to", args={"x": 13, "y": 5})
    call = _event("uuid-call", 2, "choose_call", content=TraceContent())
    verdict = _event("uuid-verdict", 3, "choose_verdict", content=TraceContent(script=action))
    act = _event(
        "uuid-act",
        1,
        "act_call",
        content=TraceContent(code=code, data=_REJECTED, script=action),
        file=file,
    )
    return NodeCallPair(node="choose", layer="task", call=call, verdict=verdict, act_events=[act])


def test_c0_requires_the_narrowed_door_rejection() -> None:
    assert choose_c0_rule_hit(_pair("exit_required"))
    assert not choose_c0_rule_hit(_pair("target_required"))
    assert not choose_c0_rule_hit(_pair("not_sold_here"))
    assert not choose_c0_rule_hit(_pair("insufficient_funds"))
    assert not choose_c0_rule_hit(_pair("battle_started"))
    assert not choose_c0_rule_hit(_pair("blocked"))
    assert not choose_c0_rule_hit(_pair(None))

    assert classify_act_code("exit_required") == "deterministic_rejection"
    assert classify_act_code("target_required") == "not_sampled"
    assert classify_act_code("not_sold_here") == "not_sampled"
    assert classify_act_code("insufficient_funds") == "not_sampled"
    assert classify_act_code("blocked") == "needs_human_check"
    assert classify_act_code("map_changed") == "execution_or_interrupt"
    assert classify_act_code(None) == "no_code"
    assert classify_act_code("") == "no_code"


def test_c0_candidate_quotes_the_refusal(tmp_path: Path) -> None:
    path = tmp_path / "act.json"
    path.write_text(
        json.dumps({"content": {"code": "exit_required", "data": _REJECTED}}), encoding="utf-8"
    )
    pair = _pair("exit_required", file=str(path))
    trace = RunTrace(
        run_directory=str(tmp_path),
        run_id="run-1",
        file_count=1,
        events=[pair.call, pair.verdict, *pair.act_events],
        parse_failures=[],
    )
    spec = RunInput(
        baseline="synthetic",
        tier="short",
        sample_id="sample-1",
        time_index=1,
        directory=tmp_path,
    )

    candidates = build_choose_candidates(spec, "run-1", trace, [pair])

    assert [item.rule_id for item in candidates] == ["C0"]
    label = candidates[0].case.label
    assert isinstance(label, ChooseLabel)
    assert label.rule == "forbid"
    evidence = candidates[0].case.label_review.evidence
    assert evidence[0].phase == "post_call"
    assert "exit_required" in evidence[0].quote
    assert not candidates[0].needs_human_check

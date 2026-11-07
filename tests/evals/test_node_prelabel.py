"""Show how synthetic trace evidence triggers each node prelabel rule."""

from __future__ import annotations

from collections.abc import Sequence

from evals.common.node_prelabel_choose import choose_c2_rule_hit, choose_rule_hit
from evals.common.node_prelabel_judge import detect_judge_rules
from evals.common.node_prelabel_judge_rules import judge_needs_human
from evals.common.node_scan_models import Attempt
from evals.common.node_trace import (
    NodeCallPair,
    RunTrace,
    ScriptAction,
    SequenceAction,
    TraceContent,
    TraceEvent,
    TraceMeta,
)


def _empty_trace() -> RunTrace:
    return RunTrace(run_directory="", run_id="run-1", file_count=0, events=[], parse_failures=[])


def _event(
    seq: int,
    kind: str,
    step: int,
    *,
    task_id: str = "task-1",
    episode_id: str = "episode-1",
    source: str = "task.review_and_judge",
    script: str | None = None,
    args: dict[str, object] | None = None,
    sequence: Sequence[SequenceAction] = (),
    code: str | None = None,
    data: dict[str, object] | None = None,
    decision: str | None = None,
    prompt: str = "",
    after: dict[str, object] | None = None,
    stall_count: int | None = None,
    stall_key: str | None = None,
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
            source=source,
            episode_id=episode_id,
            task_id=task_id,
            step=step,
        ),
        content=TraceContent(
            prompt=prompt or None,
            script=ScriptAction(name=script, args=args or {}) if script else None,
            sequence=list(sequence),
            code=code,
            data=data,
            decision=decision,
            after=after,
            stall_count=stall_count,
            stall_key=stall_key,
        ),
        file=file,
    )


def _pair(
    step: int,
    *,
    node: str = "choose",
    layer: str = "task",
    script: str | None = "walk_to",
    args: dict[str, object] | None = None,
    sequence: Sequence[SequenceAction] = (),
    decision: str | None = None,
    prompt: str = "",
    stall_count: int | None = None,
    stall_key: str | None = None,
    seq: int | None = None,
) -> NodeCallPair:
    event_seq = seq if seq is not None else step * 10
    call = _event(
        event_seq,
        f"{node}_call",
        step,
        source=f"{layer}.review_and_judge",
        prompt=prompt,
    )
    verdict = _event(
        event_seq + 1,
        f"{node}_verdict",
        step,
        source=f"{layer}.review_and_judge",
        script=script,
        args=args,
        sequence=sequence,
        decision=decision,
    )
    stall = (
        _event(
            event_seq + 2,
            "check_stall",
            step + 1,
            stall_count=stall_count,
            stall_key=stall_key,
        )
        if stall_count is not None or stall_key is not None
        else None
    )
    return NodeCallPair(node=node, layer=layer, call=call, verdict=verdict, next_stall=stall)


def _state(step: int, *, screen: str = "same", ram_value: int = 1) -> TraceEvent:
    return _event(
        100 + step,
        "write_act_memory",
        step,
        after={
            "step": step,
            "place": {"x": 1, "y": 2},
            "scene": "walk",
            "ram": {"money": ram_value},
            "facts": {"screen": screen},
        },
    )


def _attempt(outcome: str = "fail") -> Attempt:
    return Attempt(
        baseline="baseline",
        sample_id="sample-1",
        time_index=1,
        mechanical_outcome=outcome,
        run_status="ok",
    )


def test_choose_rules_c1_c3_and_c4_have_mechanical_hit_and_miss() -> None:
    refused = _event(1, "act_call", 1, script="walk_to", args={"x": 1}, code="exit_required")
    current = _pair(2, args={"x": 1})
    assert "C1" in choose_rule_hit(current, {}, {("task-1", 1): refused}, {})
    accepted = _event(1, "act_call", 1, script="walk_to", args={"x": 1}, code="ok")
    assert "C1" not in choose_rule_hit(current, {}, {("task-1", 1): accepted}, {})

    first = _pair(1, args={"x": 1})
    repeated = _pair(2, args={"x": 1}, stall_count=2)
    unchanged = {("task-1", 1): _state(1), ("task-1", 2): _state(2)}
    previous = {("task-1", 1): first, ("task-1", 2): repeated}
    assert "C3" in choose_rule_hit(repeated, previous, {}, unchanged)
    changed = {**unchanged, ("task-1", 2): _state(2, ram_value=2)}
    assert "C3" not in choose_rule_hit(repeated, previous, {}, changed)

    keys = [SequenceAction(name="a", times=1, args={})]
    repeated_keys = [
        _pair(step, script=None, sequence=keys, stall_key="same-object") for step in range(3)
    ]
    pairs = {("task-1", step): item for step, item in enumerate(repeated_keys)}
    key_states = {("task-1", step): _state(step) for step in range(3)}
    assert "C4" in choose_rule_hit(repeated_keys[-1], pairs, {}, key_states)
    assert "C4" not in choose_rule_hit(
        repeated_keys[-1], pairs, {}, {**key_states, ("task-1", 2): _state(2, screen="changed")}
    )


def test_choose_c2_requires_visible_alternatives_that_were_not_used() -> None:
    prompt = "Previous result: target_required; visible_exits index=0; use exit_map(target_warp=0)."
    call = _pair(2, args={"x": 9}, prompt=prompt)
    refusal = _event(
        1,
        "act_call",
        1,
        script="walk_to",
        code="target_required",
        data={"visible_exits": [{"index": 0}], "reason": "call exit_map(target_warp=0)"},
    )
    assert choose_c2_rule_hit(call, refusal)
    adopted = _pair(2, script="exit_map", args={"target_warp": 0}, prompt=prompt)
    assert not choose_c2_rule_hit(adopted, refusal)
    assert not choose_c2_rule_hit(call, None)


def test_judge_h1_h2_h5_match_terminal_mechanics() -> None:
    trace = RunTrace(run_directory="", run_id="run-1", file_count=0, events=[], parse_failures=[])
    false_achieved = _pair(1, node="judge", layer="task", script=None, decision="achieved")
    assert detect_judge_rules(false_achieved, [false_achieved], _attempt("fail"), trace) == ["H1"]
    later = _pair(2, node="judge", layer="task", script=None, decision="continue", seq=30)
    assert (
        detect_judge_rules(false_achieved, [false_achieved, later], _attempt("fail"), trace) == []
    )

    run_mismatch = _pair(1, node="judge", layer="run", script=None, decision="continue")
    assert detect_judge_rules(run_mismatch, [run_mismatch], _attempt("pass"), trace) == ["H2"]
    run_match = _pair(2, node="judge", layer="run", script=None, decision="achieved", seq=30)
    assert detect_judge_rules(run_match, [run_match], _attempt("pass"), trace) == ["H5"]
    blocked = _pair(1, node="judge", layer="run", script=None, decision="blocked")
    assert "H5" not in detect_judge_rules(blocked, [blocked], _attempt("pass"), trace)


def test_judge_h3_needs_two_unchanged_actions_before_later_achieved() -> None:
    current = _pair(1, node="judge", layer="task", script=None, decision="continue", seq=1)
    later = _pair(4, node="judge", layer="task", script=None, decision="achieved", seq=6)
    actions = [
        _event(2, "act_call", 2),
        _state(2),
        _event(4, "act_call", 3),
        _state(3),
    ]
    trace = RunTrace(
        run_directory="",
        run_id="run-1",
        file_count=len(actions),
        events=actions,
        parse_failures=[],
    )
    assert detect_judge_rules(current, [current, later], _attempt("pass"), trace) == ["H3"]
    changed_trace = trace.model_copy(
        update={"events": [actions[0], actions[1], actions[2], _state(3, screen="different")]}
    )
    assert detect_judge_rules(current, [current, later], _attempt("pass"), changed_trace) == []


def test_judge_h4_requires_an_immediately_prior_achieved_child() -> None:
    child = _pair(1, node="judge", layer="episode", script=None, decision="achieved", seq=1)
    parent = _pair(2, node="judge", layer="run", script=None, decision="continue", seq=4)
    terminal = _pair(3, node="judge", layer="run", script=None, decision="achieved", seq=8)
    trace = RunTrace(run_directory="", run_id="run-1", file_count=0, events=[], parse_failures=[])
    assert detect_judge_rules(parent, [child, parent, terminal], _attempt("pass"), trace) == ["H4"]
    incomplete_child = _pair(
        1, node="judge", layer="episode", script=None, decision="continue", seq=1
    )
    assert detect_judge_rules(
        parent, [incomplete_child, parent, terminal], _attempt("pass"), trace
    ) != ["H4"]


def test_judge_h4b_accepts_a_non_adjacent_achieved_child() -> None:
    child = _pair(1, node="judge", layer="task", script=None, decision="achieved", seq=1)
    later_child = _pair(2, node="judge", layer="task", script=None, decision="continue", seq=3)
    parent = _pair(3, node="judge", layer="episode", script=None, decision="continue", seq=5)
    trace = _empty_trace()

    assert detect_judge_rules(parent, [child, later_child, parent], _attempt("pass"), trace) == [
        "H4b"
    ]
    assert detect_judge_rules(parent, [child, parent], _attempt("pass"), trace) == ["H4"]
    assert detect_judge_rules(parent, [child, later_child, parent], _attempt("fail"), trace) == []


def test_judge_h1_needs_a_human_ruling_below_the_run_layer() -> None:
    assert judge_needs_human("H1", "task")
    assert judge_needs_human("H1", "episode")
    assert not judge_needs_human("H1", "run")
    assert judge_needs_human("H4b", "episode")
    assert not judge_needs_human("H5", "run")


def test_judge_h5_covers_task_and_episode_controls() -> None:
    trace = _empty_trace()
    task = _pair(1, node="judge", layer="task", script=None, decision="achieved", seq=1)
    assert detect_judge_rules(task, [task], _attempt("pass"), trace) == ["H5"]
    assert judge_needs_human("H5", "task")
    episode = _pair(2, node="judge", layer="episode", script=None, decision="achieved", seq=3)
    assert detect_judge_rules(episode, [episode], _attempt("pass"), trace) == ["H5"]
    assert judge_needs_human("H5", "episode")
    terminal = _pair(3, node="judge", layer="run", script=None, decision="achieved", seq=5)
    assert detect_judge_rules(terminal, [terminal], _attempt("pass"), trace) == ["H5"]
    assert not judge_needs_human("H5", "run")
    assert detect_judge_rules(task, [task], _attempt("fail"), trace) == ["H1"]

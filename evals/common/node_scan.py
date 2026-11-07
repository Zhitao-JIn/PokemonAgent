"""Scan the 871 baseline traces and write a deterministic single-node summary."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, NamedTuple

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from evals.common.node_trace import (
    NodeCallPair,
    PairedRunTrace,
    RunTrace,
    ScriptAction,
    TraceEvent,
    TraceParseFailure,
    pair_node_calls,
    read_run_trace,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TRACE_ROOT = PROJECT_ROOT.parent / "prompt-cache" / ".tmp" / "prompt_cache_cp4"
SHORT_ROOT = TRACE_ROOT / "rerun_after872/short_baseline_20261107/epochs/short_e1/runs"
MID_OLD_ROOT = TRACE_ROOT / "rerun_continued_20261106T170233Z/mid_e1/runs"
MID_NEW_ROOT = TRACE_ROOT / "rerun_after872/targeted_divergence/mid_e1/runs"
COMPOSITION_FILE = (
    TRACE_ROOT / "rerun_after872/composite_baseline_20261107/mid_baseline_composite.json"
)
ATTEMPTS_FILE = TRACE_ROOT / "workbook_source_20261107/prompt_cache_all_scorers_input.json"
REFUSAL_CODES = {"exit_required", "target_required", "rejected", "script_rejected", "invalid_args"}
BARE_KEYS = {"up", "down", "left", "right", "a", "b", "start"}
IMAGE_AUDIT_UUIDS = {
    "01a1b3be-7e05-7ed9-823a-7b609a5652ea",
    "01a1b1d1-6892-721f-a858-c7e5df23b63d",
    "01a1b1d3-c3f8-7d0a-ba08-8b350b7e202e",
}


class Attempt(BaseModel):
    model_config = ConfigDict(extra="ignore")
    baseline: str
    sample_id: str
    time_index: int
    mechanical_outcome: str | None
    run_status: str


class Composition(BaseModel):
    old_reused_samples: list[str]
    post_fix_target_samples: list[str]


class RunMetadata(BaseModel):
    model_config = ConfigDict(extra="allow")
    run_id: str


class RunInput(NamedTuple):
    baseline: str
    tier: str
    sample_id: str
    time_index: int
    directory: Path


class Candidate(BaseModel):
    node: Literal["choose", "judge"]
    rule: str
    tier: str
    sample_id: str
    time_index: int
    run_id: str
    task_id: str
    layer: str
    scene: str
    mechanical_outcome: str
    call_uuid: str
    trace_seq: int
    trace_step: int | None
    trace_file: str
    action: str | None = None
    args: dict[str, object] = Field(default_factory=dict)
    evidence_code: str | None = None
    stall_count: int | None = None


class QuotaLine(BaseModel):
    quota: int
    legacy: int
    baseline_needed: int
    coarse_candidates: int | None
    remaining: int | None
    status: str


class ImageAudit(BaseModel):
    call_uuid: str
    run_id: str
    node: str
    layer: str
    step: int | None
    image_count: int
    sha256_prefixes: list[str]


class LegacyTraceAudit(BaseModel):
    case_file: str
    trace_uuid: str
    trace_seq: int
    event_kind: str
    status: Literal["found", "missing", "mismatch"]
    location: str | None
    event_matches: bool


class ScanReport(BaseModel):
    git_commit: str
    baseline_roots: dict[str, str]
    run_counts_by_baseline: dict[str, int]
    trace_file_count: int
    parsed_event_count: int
    parse_failures: list[TraceParseFailure]
    run_metadata_failures: list[str]
    missing_attempts: list[str]
    calls_by_layer: dict[str, dict[str, int]]
    calls_by_scene: dict[str, dict[str, int]]
    calls_by_outcome: dict[str, dict[str, int]]
    choose_rule_hits: dict[str, int]
    c2_substitute_refusal_codes: dict[str, int]
    judge_false_achieved_by_layer: dict[str, int]
    terminal_consistency: dict[str, int]
    run_status_error_count: int
    judge_error_run_excluded_by_layer: dict[str, int]
    pairing_missing: dict[str, int]
    image_audits: list[ImageAudit]
    structured_prompt_params: dict[str, object]
    legacy_trace_audit: list[LegacyTraceAudit]
    quotas: dict[str, QuotaLine]
    choose_candidates: list[Candidate]
    judge_candidates: list[Candidate]


class ScanAccumulation(NamedTuple):
    specs: list[RunInput]
    counts: Counter[str]
    candidates: list[Candidate]
    failures: list[TraceParseFailure]
    metadata_failures: list[str]
    missing_attempts: list[str]
    image_audits: list[ImageAudit]


def _load_inputs() -> tuple[Composition, list[Attempt]]:
    """Read the composite membership and mechanical outcome inputs."""
    try:
        comp = json.loads(COMPOSITION_FILE.read_text(encoding="utf-8"))["composition"]
        raw = json.loads(ATTEMPTS_FILE.read_text(encoding="utf-8"))["attempts"]
        return Composition.model_validate(comp), TypeAdapter(list[Attempt]).validate_python(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, ValidationError) as exc:
        raise RuntimeError(f"baseline input could not be read: {exc}") from exc


def _select_runs(composition: Composition) -> list[RunInput]:
    """Select the complete Short set and the two specified Mid groups."""
    groups = (
        ("Short 2026-11-07", "short", SHORT_ROOT, None),
        ("Mid composite", "mid", MID_OLD_ROOT, set(composition.old_reused_samples)),
        ("Mid composite", "mid", MID_NEW_ROOT, set(composition.post_fix_target_samples)),
    )
    selected: list[RunInput] = []
    counts: list[int] = []
    for baseline, tier, root, names in groups:
        paths = sorted(
            (
                p
                for p in root.iterdir()
                if p.is_dir()
                and "#t" in p.name
                and (names is None or p.name.split("#t")[0] in names)
            ),
            key=lambda p: p.name,
        )
        counts.append(len(paths))
        for path in paths:
            sample, repetition = path.name.rsplit("#t", maxsplit=1)
            selected.append(RunInput(baseline, tier, sample, int(repetition), path))
    if counts != [117, 18, 21]:
        raise RuntimeError(f"unexpected baseline run counts: {counts}")
    return selected


def _step(event: TraceEvent) -> int | None:
    """Return the numeric step from event metadata."""
    try:
        return int(event.meta.step) if event.meta.step is not None else None
    except (TypeError, ValueError):
        return None


def _scene(events: list[TraceEvent], call: TraceEvent) -> str:
    """Find the model call's scene from its latest state snapshot."""
    step = _step(call)
    for event in reversed(events):
        before = event.content.before
        after = event.content.after
        if event.kind == "write_act_memory" and event.meta.task_id == call.meta.task_id:
            if (
                before is not None
                and after is not None
                and after.get("step") == step
                and before.get("scene")
            ):
                return str(before["scene"])
            if after is not None and after.get("step") == (step or 0) - 1 and after.get("scene"):
                return str(after["scene"])
    for event in reversed(events):
        if (
            event.kind == "sense_frame"
            and event.meta.run_id == call.meta.run_id
            and event.meta.episode_id == call.meta.episode_id
            and event.meta.task_id == call.meta.task_id
            and _step(event) == step
            and (event.ended_at, event.seq) < (call.ended_at, call.seq)
        ):
            facts = event.content.facts
            if event.content.scene or facts.get("scene"):
                return str(event.content.scene or facts["scene"])
            if facts.get("battle_status") is not None:
                return "battle_menu" if facts.get("overlay") == "choice" else "battle"
            if facts.get("terrain_visible") is True:
                return "walk"
            if facts.get("overlay") not in (None, "none"):
                return f"overlay:{facts['overlay']}"
            if facts.get("map_id") is not None:
                return f"map:{facts['map_id']}"
            return "unknown"
    return "unknown"


def _script(event: TraceEvent | None) -> tuple[str, dict[str, object]] | None:
    """Normalize a script or keyboard sequence from a choose verdict or act result."""
    if event is None:
        return None
    value = event.content.script
    if isinstance(value, ScriptAction):
        return value.name, value.args
    if isinstance(value, str):
        return value, event.content.args
    if event.content.sequence:
        actions = [item.model_dump(mode="json") for item in event.content.sequence]
        try:
            single_press = len(actions) == 1 and int(event.content.sequence[0].times) == 1
        except (TypeError, ValueError):
            single_press = False
        if single_press:
            action = event.content.sequence[0]
            return action.name, action.args
        return "sequence", {"actions": actions}
    return None


def _state(event: TraceEvent | None, fields: tuple[str, ...]) -> str | None:
    """Build a state signature from the paired action's stored after-state."""
    if event is None or event.content.after is None:
        return None
    after = event.content.after
    facts = after.get("facts")
    if not isinstance(facts, dict):
        return None
    state = {
        "position": after.get("place"),
        "scene": after.get("scene"),
        "screen": facts.get("screen"),
        "ram": after.get("ram"),
    }
    if any(state[field] is None for field in fields):
        return None
    return json.dumps(
        {field: state[field] for field in fields},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def _code(event: TraceEvent | None) -> str | None:
    """Read an action result code from the event or its result data."""
    if event is None:
        return None
    code = event.content.code
    if code is None and event.content.data is not None:
        code = event.content.data.get("code")
    return str(code) if code is not None else None


def _stall(pair: NodeCallPair) -> int | None:
    """Return the linked next-step stall count when numeric."""
    value = pair.next_stall.content.stall_count if pair.next_stall else None
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _bare(pair: NodeCallPair | None) -> str | None:
    """Return one unbatched keyboard key from the choose verdict."""
    if pair is None or pair.verdict is None or pair.verdict.content.script is not None:
        return None
    sequence = pair.verdict.content.sequence
    if len(sequence) != 1 or sequence[0].name not in BARE_KEYS or sequence[0].args:
        return None
    try:
        return sequence[0].name if int(sequence[0].times) == 1 else None
    except (TypeError, ValueError):
        return None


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


def _make_candidate(
    spec: RunInput,
    run_id: str,
    outcome: str,
    pair: NodeCallPair,
    rule: str,
    events: list[TraceEvent],
    action: tuple[str, dict[str, object]] | None,
    code: str | None = None,
) -> Candidate:
    """Create a candidate locator without prompt text or model output."""
    return Candidate(
        node=pair.node,
        rule=rule,
        tier=spec.tier,
        sample_id=spec.sample_id,
        time_index=spec.time_index,
        run_id=run_id,
        task_id=pair.call.meta.task_id or "",
        layer=pair.layer,
        scene=_scene(events, pair.call),
        mechanical_outcome=outcome,
        call_uuid=pair.call.uuid,
        trace_seq=pair.call.seq,
        trace_step=_step(pair.call),
        trace_file=pair.call.file,
        action=action[0] if action else None,
        args=action[1] if action else {},
        evidence_code=code if rule == "C1" else None,
        stall_count=_stall(pair),
    )


def _count_call(
    counts: Counter[str],
    node: str,
    pair: NodeCallPair,
    outcome: str,
    events: list[TraceEvent],
) -> None:
    """Increment layer, scene, and mechanical outcome counts for one call."""
    counts[f"layer|{node}|{pair.layer}"] += 1
    counts[f"scene|{node}|{_scene(events, pair.call)}"] += 1
    counts[f"outcome|{node}|{outcome}"] += 1


def _read_run_metadata(path: Path, failures: list[str]) -> RunMetadata | None:
    try:
        return RunMetadata.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValidationError) as exc:
        failures.append(f"{path.as_posix()}: {type(exc).__name__}: {exc}")
        return None


def _record_image_audits(pairs: PairedRunTrace, run_id: str, audits: list[ImageAudit]) -> None:
    for pair in (*pairs.choose_calls, *pairs.judge_calls):
        if pair.call.uuid in IMAGE_AUDIT_UUIDS:
            audits.append(
                ImageAudit(
                    call_uuid=pair.call.uuid,
                    run_id=run_id,
                    node=pair.node,
                    layer=pair.layer,
                    step=_step(pair.call),
                    image_count=len(pair.call.content.images),
                    sha256_prefixes=[
                        hashlib.sha256(image.encode("utf-8")).hexdigest()[:16]
                        for image in pair.call.content.images
                    ],
                )
            )


def _record_pairing_counts(pairs: PairedRunTrace, counts: Counter[str]) -> None:
    for name, value in (
        ("choose_verdicts", pairs.choose_missing_verdicts),
        ("choose_acts", pairs.choose_missing_acts),
        ("judge_verdicts", pairs.judge_missing_verdicts),
    ):
        counts[f"missing|{name}"] += value


def _terminal_agreement(pairs: PairedRunTrace, status: str, outcome: str) -> str:
    terminal = next(
        (
            pair.verdict.content.decision
            for pair in reversed(pairs.judge_calls)
            if pair.layer == "run" and pair.verdict and pair.verdict.content.decision
        ),
        None,
    )
    if terminal and status != "error" and outcome in {"pass", "fail"}:
        return "agree" if (terminal == "achieved") == (outcome == "pass") else "disagree"
    return "unknown"


def _scan_run(
    spec: RunInput,
    attempt: Attempt | None,
    counts: Counter[str],
    candidates: list[Candidate],
    failures: list[TraceParseFailure],
    metadata_failures: list[str],
    missing: list[str],
    image_audits: list[ImageAudit],
) -> tuple[int, int, str]:
    """Read one run, record call evidence, and return file and event counts."""
    if attempt is None:
        missing.append(f"{spec.baseline}:{spec.sample_id}#t{spec.time_index}")
    outcome = attempt.mechanical_outcome if attempt and attempt.mechanical_outcome else "unknown"
    status = attempt.run_status if attempt else "unknown"
    trace = read_run_trace(spec.directory)
    metadata = _read_run_metadata(spec.directory / "run.json", metadata_failures)
    run_id = metadata.run_id if metadata is not None else trace.run_id
    pairs = pair_node_calls(trace)
    _record_image_audits(pairs, run_id, image_audits)
    counts[f"runs|tier|{spec.tier}"] += 1
    counts["runs|error"] += int(status == "error")
    counts["files"] += trace.file_count
    counts["events"] += len(trace.events)
    failures.extend(trace.parse_failures)
    _record_pairing_counts(pairs, counts)
    _scan_choose(spec, run_id, outcome, trace, pairs.choose_calls, counts, candidates)
    _scan_judge(spec, run_id, outcome, status, trace, pairs.judge_calls, counts, candidates)
    for event in trace.events:
        code = _substitute_code(event)
        if code:
            counts[f"c2|{code}"] += 1
    counts[f"terminal|{_terminal_agreement(pairs, status, outcome)}"] += 1
    return trace.file_count, len(trace.events), run_id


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


def _scan_judge(
    spec: RunInput,
    run_id: str,
    outcome: str,
    status: str,
    trace: RunTrace,
    calls: list[NodeCallPair],
    counts: Counter[str],
    candidates: list[Candidate],
) -> None:
    """Count judge calls and keep only coarse achieved-on-failed-run candidates."""
    for pair in calls:
        _count_call(counts, "judge", pair, outcome, trace.events)
        if status == "error":
            counts[f"excluded|{pair.layer}"] += 1
        elif outcome == "fail" and pair.verdict and pair.verdict.content.decision == "achieved":
            counts[f"false|{pair.layer}"] += 1
            candidates.append(
                _make_candidate(
                    spec,
                    run_id,
                    outcome,
                    pair,
                    "false_achieved_coarse",
                    trace.events,
                    None,
                )
            )


def _cap(candidates: list[Candidate], node: str, sample_cap: int | None = 2) -> list[Candidate]:
    """Deduplicate adjacent hits, optionally limiting each sample to two candidates."""
    priority = {"C1": 0, "C3": 1, "C4": 2}
    ordered = sorted(
        candidates,
        key=lambda c: (
            c.sample_id,
            c.time_index,
            c.task_id,
            c.trace_step or 0,
            priority.get(c.rule, 0) if node == "choose" else 0,
            c.trace_seq,
        ),
    )
    kept: list[Candidate] = []
    last: dict[tuple[str, int, str, str], int] = {}
    for item in ordered:
        key = (item.sample_id, item.time_index, item.task_id, item.rule)
        step = item.trace_step if item.trace_step is not None else -10
        if step > last.get(key, -10) + 1:
            kept.append(item)
            last[key] = step
    selected: list[Candidate] = []
    per_sample: Counter[str] = Counter()
    for item in sorted(
        kept,
        key=lambda c: (
            c.sample_id,
            priority.get(c.rule, 0) if node == "choose" else 0,
            c.time_index,
            c.trace_seq,
        ),
    ):
        if sample_cap is None or per_sample[item.sample_id] < sample_cap:
            selected.append(item)
            per_sample[item.sample_id] += 1
    return selected


def _count_table(
    counts: Counter[str], dimension: str, node: str | None = None
) -> dict[str, dict[str, int]]:
    """Build a stable node-to-value table from internal count keys."""
    result: dict[str, dict[str, int]] = {}
    for key, value in counts.items():
        parts = key.split("|")
        if parts[0] == dimension and (node is None or parts[1] == node):
            group, item = (parts[1], parts[2]) if node is None else (node, parts[2])
            result.setdefault(group, {})[item] = value
    return {group: dict(sorted(items.items())) for group, items in sorted(result.items())}


def _commit() -> str:
    """Read the checked-out scan script revision."""
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=PROJECT_ROOT,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise RuntimeError(f"cannot read scan git revision: {exc}") from exc


LEGACY_TRACE_ROWS: tuple[tuple[str, str, int, str, Path | None], ...] = (
    (
        "evals/obstacle_single_node/case.json",
        "01a19d09-ed04-7c8c-aacb-0053e7b1ce16",
        535,
        "choose_call",
        PROJECT_ROOT.parent.parent.joinpath(
            ".tmp",
            "smoke_walk_to_pallet_mismatch_parallel3_retry_20261102_170417",
            "runs",
            "mid_walk_to_pallet#t2",
            "trace",
            "01a19d09-ed04-7c8c-aacb-0053e7b1ce16.json",
        ),
    ),
    (
        "evals/obstacle_single_node/cases/mid_poison_counter_interaction.json",
        "01a1a115-09bd-7f67-96a0-5fa589ff649b",
        65,
        "choose_call",
        PROJECT_ROOT.parent.parent.joinpath(
            ".tmp",
            "mid_smoke_20261103",
            "critical",
            "mid_buy_and_cure_poison",
            "runs",
            "mid_buy_and_cure_poison#t1",
            "trace",
            "01a1a115-09bd-7f67-96a0-5fa589ff649b.json",
        ),
    ),
    (
        "evals/obstacle_single_node/cases/mid_poison_repeated_choose.json",
        "01a1a115-6036-7f17-9616-9db9eb7ecaa5",
        120,
        "choose_call",
        PROJECT_ROOT.parent.parent.joinpath(
            ".tmp",
            "mid_smoke_20261103",
            "critical",
            "mid_buy_and_cure_poison",
            "runs",
            "mid_buy_and_cure_poison#t1",
            "trace",
            "01a1a115-6036-7f17-9616-9db9eb7ecaa5.json",
        ),
    ),
    (
        "evals/obstacle_single_node/cases/short_knowledge_door_transition_t3_choose_exit_required.json",
        "01a1b3b5-e7e2-777f-aea3-79eb178e334b",
        19,
        "choose_call",
        TRACE_ROOT.joinpath(
            "rerun_after872",
            "short_baseline_20261107",
            "epochs",
            "short_e1",
            "runs",
            "knowledge_door_transition#t3",
            "trace",
            "01a1b3b5-e7e2-777f-aea3-79eb178e334b.json",
        ),
    ),
    (
        "evals/judge_single_node/cases/mid_buy_and_cure_poison_t2_run_judge_still_in_shop.json",
        "01a1b1d4-bbf1-73c3-82c3-cfa6d033e8c4",
        169,
        "judge_call",
        TRACE_ROOT.joinpath(
            "rerun_continued_20261106T170233Z",
            "mid_e1",
            "runs",
            "mid_buy_and_cure_poison#t2",
            "trace",
            "01a1b1d4-bbf1-73c3-82c3-cfa6d033e8c4.json",
        ),
    ),
    (
        "evals/choose_single_node/case.json",
        "01a1a61f-486b-7e9b-adf3-fcc3fbb2e655",
        947,
        "choose_call",
        None,
    ),
    (
        "evals/judge_single_node/case.json",
        "01a1a872-dcdd-732a-afcb-320506b098da",
        160,
        "judge_call",
        None,
    ),
)


def _legacy_trace_audit() -> list[LegacyTraceAudit]:
    """Return the seven legacy source lookups verified for this dispatch."""
    result: list[LegacyTraceAudit] = []
    for case_file, trace_uuid, trace_seq, event_kind, location in LEGACY_TRACE_ROWS:
        exists = location is not None and location.is_file()
        matches = exists and _legacy_event_matches(location, trace_uuid, trace_seq, event_kind)
        result.append(
            LegacyTraceAudit(
                case_file=case_file,
                trace_uuid=trace_uuid,
                trace_seq=trace_seq,
                event_kind=event_kind,
                status="found" if matches else "mismatch" if exists else "missing",
                location=location.as_posix() if exists else None,
                event_matches=bool(matches),
            )
        )
    return result


def _legacy_event_matches(path: Path | None, uuid: str, seq: int, kind: str) -> bool:
    """Verify a legacy source path against the event identity in its JSON payload."""
    if path is None:
        return False
    try:
        event = json.loads(path.read_text(encoding="utf-8"))
        return event.get("uuid") == uuid and event.get("seq") == seq and event.get("kind") == kind
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, AttributeError):
        return False


def _choose_prompt_contract() -> dict[str, object]:
    return {
        "recoverable_or_partial": {
            "goals": "start events give goal text/criteria, not the typed goals list",
            "observation": "frame facts only; no assembled Observation object",
            "space": "get_action_space stores names only; signatures are absent",
            "memories, knowledge": "read queries/refs only; payloads are absent",
            "last_result/outcome/changes": "partly in action and step-memory writes",
        },
        "not_recoverable": [
            "task_background",
            "budget_context",
            "human_note",
            "max_segments",
            "terrain_meanings",
            "the exact typed params object",
        ],
    }


def _judge_prompt_contract(goal_source: str, goal_table_source: str) -> dict[str, object]:
    return {
        "recoverable_or_partial": {
            "goal": goal_source,
            "goal_table": goal_table_source,
            "planning_round, trigger": "judge call/verdict metadata",
            "observation, ram_observations": "sense_frame and action result records",
            "memory collections, knowledge": "read queries/refs only; payloads missing",
        },
        "not_recoverable": [
            "latest_planning as passed to this call",
            "task_background, episode_background, run_background",
            "allow_interrupt",
            "the exact typed params object",
        ],
    }


def _structured_prompt_audit() -> dict[str, object]:
    return {
        "layers_checked": ["choose/task", "judge/task", "judge/episode", "judge/run"],
        "parameter_object_recorded": False,
        "exact_rerender_possible": False,
        "recorded_call_fields": [
            "prompt",
            "images",
            "prompt_task",
            "prompt_version",
            "prompt_hash",
            "model",
            "raw",
        ],
        "partially_recoverable": [
            "goal and success criteria from start events",
            "current observation facts from sense_frame",
            "action-space names from get_action_space",
            "memory queries and reference IDs from read events",
        ],
        "not_recoverable": [
            "full retrieved memory bodies",
            "action signatures omitted by get_action_space",
            "complete typed parameters and runtime-only options",
        ],
        "contracts": {
            "choose/task": _choose_prompt_contract(),
            "judge/task": _judge_prompt_contract(
                "task_start goal and success criteria",
                "task start/settlement; no full table snapshot",
            ),
            "judge/episode": _judge_prompt_contract(
                "episode_start goal and success criteria",
                "goal settlements, not a full point-in-time table",
            ),
            "judge/run": _judge_prompt_contract(
                "run_start goals and criteria",
                "goal settlements, not a full point-in-time table",
            ),
        },
    }


def _scan_baseline(
    specs: list[RunInput], lookup: dict[tuple[str, str, int], Attempt]
) -> ScanAccumulation:
    counts: Counter[str] = Counter()
    candidates: list[Candidate] = []
    failures: list[TraceParseFailure] = []
    metadata_failures: list[str] = []
    missing: list[str] = []
    image_audits: list[ImageAudit] = []
    for spec in specs:
        _scan_run(
            spec,
            lookup.get((spec.baseline, spec.sample_id, spec.time_index)),
            counts,
            candidates,
            failures,
            metadata_failures,
            missing,
            image_audits,
        )
    return ScanAccumulation(
        specs, counts, candidates, failures, metadata_failures, missing, image_audits
    )


def _quota_row(
    quota: int,
    legacy: int,
    needed: int,
    candidates: int | None,
    status: str,
) -> QuotaLine:
    remaining = max(0, needed - candidates) if candidates is not None else None
    return QuotaLine(
        quota=quota,
        legacy=legacy,
        baseline_needed=needed,
        coarse_candidates=candidates,
        remaining=remaining,
        status=status,
    )


def _quota_report(
    choose: list[Candidate], judge: list[Candidate], raw_judge: list[Candidate]
) -> dict[str, QuotaLine]:
    quotas = {
        "choose_total": _quota_row(
            15, 5, 10, len(choose), "enough" if len(choose) >= 10 else "short"
        ),
        "judge_total": _quota_row(15, 2, 13, None, "not_measurable_before_labeling"),
        "judge_false_achieved": _quota_row(
            4, 2, 2, len(judge), "enough" if len(judge) >= 2 else "short"
        ),
        "judge_hard_positive": _quota_row(3, 0, 3, None, "not_measurable_before_evidence_review"),
    }
    deduplicated = _cap(raw_judge, "judge", sample_cap=None)
    for layer, needed, legacy in (("task", 2, 1), ("episode", 3, 0), ("run", 2, 1)):
        found = sum(item.layer == layer for item in deduplicated)
        quotas[f"judge_layer_{layer}"] = _quota_row(
            3, legacy, needed, found, "pre_sample_cap_coarse_candidates"
        )
    for tier, needed, legacy in (("short", 5, 0), ("mid", 3, 2)):
        found = sum(item.tier == tier for item in deduplicated)
        quotas[f"judge_tier_{tier}"] = _quota_row(
            5, legacy, needed, found, "pre_sample_cap_coarse_candidates"
        )
    return quotas


def _candidate_sets(candidates: list[Candidate]) -> tuple[list[Candidate], list[Candidate]]:
    choose = _cap([item for item in candidates if item.node == "choose"], "choose")
    judge = _cap([item for item in candidates if item.node == "judge"], "judge")
    return choose, judge


def _create_report(
    accumulated: ScanAccumulation,
    choose: list[Candidate],
    judge: list[Candidate],
    quotas: dict[str, QuotaLine],
) -> ScanReport:
    counts = accumulated.counts
    baselines = Counter(spec.baseline for spec in accumulated.specs)
    codes = {key.split("|", 1)[1]: value for key, value in counts.items() if key.startswith("c2|")}
    rules = {rule: counts[f"rule|{rule}"] for rule in ("C1", "C3", "C4")}
    false = {layer: counts[f"false|{layer}"] for layer in ("task", "episode", "run")}
    terminal = {value: counts[f"terminal|{value}"] for value in ("agree", "disagree", "unknown")}
    excluded = {layer: counts[f"excluded|{layer}"] for layer in ("task", "episode", "run")}
    pairing = {
        key.split("|", 1)[1]: value for key, value in counts.items() if key.startswith("missing|")
    }
    return ScanReport(
        git_commit=_commit(),
        baseline_roots={
            "short": SHORT_ROOT.as_posix(),
            "mid_old": MID_OLD_ROOT.as_posix(),
            "mid_new": MID_NEW_ROOT.as_posix(),
            "attempts": ATTEMPTS_FILE.as_posix(),
        },
        run_counts_by_baseline=dict(sorted(baselines.items())),
        trace_file_count=counts["files"],
        parsed_event_count=counts["events"],
        parse_failures=accumulated.failures,
        run_metadata_failures=accumulated.metadata_failures,
        missing_attempts=sorted(accumulated.missing_attempts),
        calls_by_layer=_count_table(counts, "layer"),
        calls_by_scene=_count_table(counts, "scene"),
        calls_by_outcome=_count_table(counts, "outcome"),
        choose_rule_hits=rules,
        c2_substitute_refusal_codes=dict(sorted(codes.items())),
        judge_false_achieved_by_layer=false,
        terminal_consistency=terminal,
        run_status_error_count=counts["runs|error"],
        judge_error_run_excluded_by_layer=excluded,
        pairing_missing=pairing,
        image_audits=sorted(accumulated.image_audits, key=lambda item: item.call_uuid),
        structured_prompt_params=_structured_prompt_audit(),
        legacy_trace_audit=_legacy_trace_audit(),
        quotas=quotas,
        choose_candidates=choose,
        judge_candidates=judge,
    )


def _build_report() -> ScanReport:
    """Scan all selected runs and assemble count tables and quota gaps."""
    composition, attempts = _load_inputs()
    lookup = {(item.baseline, item.sample_id, item.time_index): item for item in attempts}
    accumulated = _scan_baseline(_select_runs(composition), lookup)
    choose, judge = _candidate_sets(accumulated.candidates)
    raw_judge = [item for item in accumulated.candidates if item.node == "judge"]
    quotas = _quota_report(choose, judge, raw_judge)
    return _create_report(accumulated, choose, judge, quotas)


def _count_section(title: str, table: dict[str, dict[str, int]]) -> list[str]:
    lines = ["", f"### Calls by {title}", "", "| Node | Value | Calls |", "|---|---|---:|"]
    lines.extend(
        f"| {node} | {value} | {count} |"
        for node, values in table.items()
        for value, count in values.items()
    )
    return lines


def _judge_summary_lines(report: ScanReport) -> list[str]:
    lines = [
        "",
        "## Judge coarse candidates",
        "",
        "| Layer | Achieved on failed run |",
        "|---|---:|",
    ]
    lines.extend(
        f"| {layer} | {count} |" for layer, count in report.judge_false_achieved_by_layer.items()
    )
    lines.extend(
        [
            "",
            f"Terminal run judge: {report.terminal_consistency['agree']} agree, "
            f"{report.terminal_consistency['disagree']} disagree, "
            f"{report.terminal_consistency['unknown']} unknown.",
            f"run_status=error runs: {report.run_status_error_count}; "
            "excluded judge calls by layer: "
            f"{json.dumps(report.judge_error_run_excluded_by_layer, sort_keys=True)}.",
        ]
    )
    return lines


def _quota_lines(report: ScanReport) -> list[str]:
    lines = [
        "",
        "## Pilot quota gaps",
        "",
        "| Group | Baseline needed | Coarse candidates | Remaining | Status |",
        "|---|---:|---:|---:|---|",
    ]
    lines.extend(
        f"| {name} | {row.baseline_needed} | "
        f"{row.coarse_candidates if row.coarse_candidates is not None else 'unmeasured'} "
        f"| {row.remaining if row.remaining is not None else 'unknown'} | {row.status} |"
        for name, row in report.quotas.items()
    )
    return lines


def _pairing_lines(report: ScanReport) -> list[str]:
    lines = ["", "## Pairing and parsing", ""]
    lines.extend(f"- {key}: {value}" for key, value in report.pairing_missing.items())
    lines.extend(f"- Run metadata: {item}" for item in report.run_metadata_failures)
    lines.extend(
        f"- {item.file}: {item.error_type}: {item.message}" for item in report.parse_failures
    )
    lines.append(f"- Missing mechanical attempts: {len(report.missing_attempts)}")
    return lines


def _trace_audit_lines(report: ScanReport) -> list[str]:
    lines = ["", "## Trace audits", "", "### Images sent to audited calls", ""]
    lines.extend(
        f"- {item.call_uuid} ({item.node}/{item.layer}, step {item.step}): "
        f"{item.image_count} images in order; sha256 prefixes {', '.join(item.sha256_prefixes)}"
        for item in report.image_audits
    )
    lines.extend(
        [
            "",
            "### Structured prompt parameters",
            "",
            "```json\n"
            + json.dumps(report.structured_prompt_params, ensure_ascii=False, indent=2)
            + "\n```",
            "",
            "### Legacy trace sources",
            "",
            "| Source case | UUID | Seq | Kind | Status | Location |",
            "|---|---|---:|---|---|---|",
        ]
    )
    lines.extend(
        f"| {item.case_file} | {item.trace_uuid} | {item.trace_seq} | {item.event_kind} | "
        f"{item.status} | {item.location or 'not found in searched trace roots'} |"
        for item in report.legacy_trace_audit
    )
    return lines


def _markdown(report: ScanReport) -> str:
    """Render all requested count and quota tables without prompts or outputs."""
    lines = [
        "# Node set baseline scan",
        "",
        f"- Git commit: {report.git_commit}",
        f"- Runs: {sum(report.run_counts_by_baseline.values())}; "
        f"trace files: {report.trace_file_count}; parsed events: {report.parsed_event_count}",
        f"- Parse failures: {len(report.parse_failures)}; "
        f"run metadata failures: {len(report.run_metadata_failures)}; "
        f"missing attempts: {len(report.missing_attempts)}",
        "",
        "## Calls by layer",
        "",
        "| Node | Layer | Calls |",
        "|---|---|---:|",
    ]
    lines.extend(
        f"| {node} | {layer} | {count} |"
        for node, values in report.calls_by_layer.items()
        for layer, count in values.items()
    )
    lines.extend(_count_section("scene", report.calls_by_scene))
    lines.extend(_count_section("mechanical outcome", report.calls_by_outcome))
    lines.extend(["", "## Choose rule hits", "", "| Rule | Hits |", "|---|---:|"])
    lines.extend(f"| {rule} | {count} |" for rule, count in report.choose_rule_hits.items())
    lines.append(
        "\nC2 substitute refusal codes: "
        f"{json.dumps(report.c2_substitute_refusal_codes, sort_keys=True)}"
    )
    lines.extend(_judge_summary_lines(report))
    lines.extend(_quota_lines(report))
    lines.extend(_pairing_lines(report))
    lines.extend(_trace_audit_lines(report))
    return "\n".join(lines) + "\n"


def main() -> int:
    """Run the baseline scan and write its JSON detail and Markdown summary."""
    report = _build_report()
    parent = PROJECT_ROOT / ".tmp" / "node_set"
    parent.mkdir(parents=True, exist_ok=True)
    output = parent / f"scan_{datetime.now(UTC).strftime('%Y%m%dT%H%M%S.%fZ')}"
    output.mkdir(exist_ok=False)
    payload = json.dumps(
        report.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, indent=2
    )
    (output / "details.json").write_text(payload + "\n", encoding="utf-8")
    (output / "summary.md").write_text(_markdown(report), encoding="utf-8")
    print(f"[node-scan] wrote {output.as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

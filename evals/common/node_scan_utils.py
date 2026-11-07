"""Shared deterministic helpers used by the node scan roles."""

from __future__ import annotations

import json
import subprocess
from collections import Counter

from .node_scan_config import BARE_KEYS, PROJECT_ROOT
from .node_scan_models import Candidate, RunInput
from .node_trace import NodeCallPair, PairedRunTrace, ScriptAction, TraceEvent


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


def _record_pairing_counts(pairs: PairedRunTrace, counts: Counter[str]) -> None:
    for name, value in (
        ("choose_verdicts", pairs.choose_missing_verdicts),
        ("choose_acts", pairs.choose_missing_acts),
        ("judge_verdicts", pairs.judge_missing_verdicts),
    ):
        counts[f"missing|{name}"] += value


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

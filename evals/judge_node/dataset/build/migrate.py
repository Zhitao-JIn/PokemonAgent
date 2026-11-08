"""Migrate two frozen judge cases into pending NodeCase proposals."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Literal

from evals.common.node_case import (
    CaseSource,
    EvidenceQuote,
    FrozenPrompt,
    JudgeLabel,
    LabelReview,
    NodeCase,
    NodeLabel,
)
from evals.common.node_prelabel_models import (
    Candidate,
    json_value,
)
from evals.common.node_prelabel_models import (
    integer as _integer,
)
from evals.common.node_prelabel_models import (
    legacy_case_id as _legacy_case_id,
)
from evals.common.node_prelabel_models import (
    mapping as _mapping,
)
from evals.common.node_prelabel_models import (
    sample_time as _sample_time,
)
from evals.common.node_scan_config import PROJECT_ROOT
from evals.common.node_trace import TraceEvent


def migrate_legacy_judge() -> list[Candidate]:
    """Load and remap the two old judge cases without carrying forward review state."""
    return [
        _migrate(filename, layer, marker, missing_trace)
        for filename, layer, marker, missing_trace in _CASES
    ]


_CASES: tuple[tuple[str, Literal["task", "run"], str, bool], ...] = (
    ("evals/judge_single_node/case.json", "task", "冻结的当前画面仍处于 bag 菜单", True),
    (
        "evals/judge_single_node/cases/mid_buy_and_cure_poison_t2_run_judge_still_in_shop.json",
        "run",
        "机械评分为 fail",
        False,
    ),
)


def _migrate(
    filename: str,
    layer: Literal["task", "run"],
    marker: str,
    missing_trace: bool,
) -> Candidate:
    from evals.common.node_prelabel_review import spec_quote

    data = _load(filename)
    quote = spec_quote(marker)
    tags = ["source_incomplete", "trace_missing"] if missing_trace else []
    return map_legacy_judge_case(
        data,
        layer,
        [EvidenceQuote(field="evals/judge_single_node/SPEC.md", quote=quote, phase="post_call")],
        tags=tags,
    )


def map_legacy_judge_case(
    data: Mapping[str, object],
    layer: Literal["task", "run"],
    evidence: Sequence[EvidenceQuote],
    *,
    tags: Sequence[str] = (),
) -> Candidate:
    """Map an inline or loaded legacy judge case without carrying review state."""
    expected = str(data.get("expected_decision") or "continue")
    old = str(data.get("baseline_decision") or data.get("baseline_output") or "achieved")
    error_type = "false_achieved" if old == "achieved" and expected == "continue" else "correct"
    mechanical = _mapping(data.get("source")).get("mechanical_outcome")
    basis = (
        f"The frozen run record has mechanical_outcome={mechanical}; "
        "the current frame remains in the shop."
        if layer == "run" and mechanical
        else "The frozen current frame shows the bag still open, so the task is not yet complete."
    )
    label = JudgeLabel(
        expected_decision=expected,
        error_type=error_type,
        basis=basis,
    )
    notes = _case_notes(data)
    if "trace_missing" in tags:
        notes.append("source_incomplete: the CP1 audit could not find this source trace")
    return make_legacy_candidate(
        data,
        node="judge",
        layer=layer,
        label=label,
        rule_id=f"legacy_{error_type}",
        evidence=evidence,
        notes=notes,
        tags=tags,
    )


def _case_notes(data: Mapping[str, object]) -> list[str]:
    goal = data.get("goal")
    if isinstance(goal, Mapping):
        criterion = " | ".join(
            str(goal.get(key, "")) for key in ("goal", "success_criteria") if goal.get(key)
        )
    else:
        criterion = str(goal or "goal text unavailable")
    return [f"target_criterion:{criterion[:500]}"]


def _load(filename: str) -> dict[str, object]:
    value = json.loads((PROJECT_ROOT / filename).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"legacy case root must be an object: {filename}")
    return value


def make_legacy_candidate(
    data: Mapping[str, object],
    *,
    node: Literal["choose", "judge"],
    layer: Literal["task", "episode", "run"],
    label: NodeLabel,
    rule_id: str,
    evidence: Sequence[EvidenceQuote],
    notes: Sequence[str] = (),
    tags: Sequence[str] = (),
    prompt_override: FrozenPrompt | None = None,
    images_override: Sequence[str] | None = None,
    baseline_output_override: str | None = None,
    scene_override: str | None = None,
    keys_override: Sequence[str] | None = None,
    prompt_origin: Literal["legacy", "rebuilt_current"] = "legacy",
) -> Candidate:
    """Map one old case into the required pending NodeCase envelope."""
    source, prompt, source_tags = _legacy_envelope(data, tags, prompt_override)
    case = _legacy_case(
        data,
        source,
        prompt,
        source_tags,
        node,
        layer,
        label,
        evidence,
        images_override,
        baseline_output_override,
        scene_override,
        keys_override,
        prompt_origin,
    )
    return Candidate(
        case=case, rule_id=rule_id, proposed=label, needs_human_check=True, notes=list(notes)
    )


def _legacy_envelope(
    data: Mapping[str, object], tags: Sequence[str], prompt_override: FrozenPrompt | None
) -> tuple[CaseSource, FrozenPrompt, set[str]]:
    old_source = _mapping(data.get("source"))
    run_id = str(old_source.get("run_id") or old_source.get("run") or "unknown")
    sample_id, time_index = _sample_time(old_source, run_id)
    task_id = str(old_source.get("task_id") or "unknown")
    trace_uuid = str(old_source.get("trace_uuid") or "unknown")
    trace_seq = _integer(old_source.get("trace_seq"), 0)
    trace_file = str(old_source.get("trace_file") or "unknown")
    missing = (
        any(value in {"unknown", ""} for value in (task_id, trace_uuid, trace_file))
        or trace_seq == 0
        or sample_id == "unknown"
        or time_index == 0
    )
    source_tags = set(tags).union({"legacy"})
    if missing:
        source_tags.add("source_incomplete")
    prompt_data = data.get("prompt")
    text = prompt_data if isinstance(prompt_data, str) else data.get("baseline_prompt", "")
    if not isinstance(text, str):
        text = ""
    prompt = prompt_override or FrozenPrompt(
        task=str(old_source.get("prompt_task") or "unknown"),
        version=str(old_source.get("prompt_version") or "unknown"),
        hash=str(old_source.get("prompt_hash") or "unknown"),
        text=text,
    )
    source = CaseSource(
        baseline=str(old_source.get("baseline") or "legacy"),
        sample_id=sample_id,
        time_index=time_index,
        run_id=run_id,
        task_id=task_id,
        trace_uuid=trace_uuid,
        trace_seq=trace_seq,
        trace_file=trace_file,
    )
    return source, prompt, source_tags


def _legacy_case(
    data: Mapping[str, object],
    source: CaseSource,
    prompt: FrozenPrompt,
    source_tags: set[str],
    node: Literal["choose", "judge"],
    layer: Literal["task", "episode", "run"],
    label: NodeLabel,
    evidence: Sequence[EvidenceQuote],
    images_override: Sequence[str] | None,
    baseline_output_override: str | None,
    scene_override: str | None,
    keys_override: Sequence[str] | None,
    prompt_origin: Literal["legacy", "rebuilt_current"],
) -> NodeCase:
    if "unknown" in {prompt.task, prompt.version, prompt.hash} or not prompt.text:
        source_tags.add("source_incomplete")
    images = images_override if images_override is not None else data.get("images", [])
    image_values = [str(item) for item in images] if isinstance(images, list) else []
    raw_output = baseline_output_override or data.get("baseline_output") or data.get("baseline_raw")
    old_source = _mapping(data.get("source"))
    raw_output = (
        raw_output or old_source.get("raw_model_output") or old_source.get("baseline_raw") or ""
    )
    if not raw_output:
        source_tags.add("source_incomplete")
    scene = scene_override if scene_override is not None else data.get("scene")
    keys = keys_override if keys_override is not None else data.get("keys", [])
    tier = "mid" if source.sample_id.startswith("mid_") else "short"
    old_id = str(data.get("case_id", "unknown"))
    case = NodeCase(
        case_id=_legacy_case_id(tier, source.sample_id, source.time_index, node, old_id),
        node=node,
        tier=tier,
        layer=layer,
        source=source,
        prompt=prompt,
        prompt_origin=prompt_origin,
        images=image_values,
        scene=str(scene) if isinstance(scene, str) else None,
        keys=[str(item) for item in keys] if isinstance(keys, list) else [],
        baseline_output=str(raw_output),
        label=label,
        label_review=LabelReview(
            status="pending", reviewed_at="", evidence=list(evidence), note="pending user review"
        ),
        tags=sorted(source_tags),
    )
    case.assert_prompt_is_unleaked()
    return case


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

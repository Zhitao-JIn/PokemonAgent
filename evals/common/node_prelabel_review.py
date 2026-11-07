"""Build pending cases and deterministic review artifacts from trace evidence."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path

from evals.judge_node.dataset.build.migrate import make_legacy_candidate, trace_quote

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
from .node_prelabel_models import Candidate, json_value, note_value
from .node_prelabel_models import (
    case_id as _case_id,
)
from .node_scan_config import PROJECT_ROOT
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


__all__ = [
    "make_legacy_candidate",
    "make_trace_candidate",
    "spec_quote",
    "trace_quote",
    "write_candidate_bundle",
]


def write_candidate_bundle(
    output_directory: Path,
    choose_candidates: Sequence[Candidate],
    judge_candidates: Sequence[Candidate],
    *,
    gap_lines: Sequence[str],
    audit_lines: Sequence[str],
    act_code_lines: Sequence[str],
) -> None:
    """Write deterministic JSONL proposals, review pages, quotas, and the code table."""
    output_directory.mkdir(parents=True, exist_ok=True)
    choose = sorted(choose_candidates, key=lambda item: item.case.case_id)
    judge = sorted(judge_candidates, key=lambda item: item.case.case_id)
    all_candidates = [*choose, *judge]
    _write_jsonl(output_directory / "choose.jsonl", choose)
    _write_jsonl(output_directory / "judge.jsonl", judge)
    (output_directory / "review.md").write_text(
        _review_markdown(all_candidates, gap_lines, audit_lines), encoding="utf-8"
    )
    result = {"decisions": {item.case.case_id: None for item in all_candidates}, "notes": {}}
    _write_json(output_directory / "review_result.template.json", result)
    (output_directory / "gaps.md").write_text(
        "# Candidate gaps\n\n" + "\n".join(gap_lines) + "\n", encoding="utf-8"
    )
    (output_directory / "act_codes.md").write_text(
        "\n".join(act_code_lines) + "\n", encoding="utf-8"
    )


def _review_markdown(
    candidates: Sequence[Candidate], gap_lines: Sequence[str], audit_lines: Sequence[str]
) -> str:
    counts = Counter(
        (
            item.case.node,
            item.case.tier,
            item.case.layer,
            item.rule_id,
            item.case.prompt_origin,
        )
        for item in candidates
    )
    lines = [
        "# Node set CP3 review",
        "",
        "## Summary",
        "",
        "| Node | Tier | Layer | Rule | Prompt origin | Count |",
        "|---|---|---|---|---|---:|",
    ]
    for key, count in sorted(counts.items()):
        lines.append("| " + " | ".join((*key, str(count))) + " |")
    lines.extend(
        ["", "## Quotas and gaps", "", *gap_lines, "", "## Source audits", "", *audit_lines, ""]
    )
    for item in sorted(candidates, key=lambda candidate: candidate.case.case_id):
        lines.extend(_candidate_review_lines(item))
    return "\n".join(lines)


def _candidate_review_lines(item: Candidate) -> list[str]:
    case = item.case
    source = case.source
    lines = [
        f"## {case.case_id}",
        "",
        (
            f"- 定位：run=`{source.run_id}`、task=`{source.task_id}`、"
            f"t=`{source.time_index}`、step=`{note_value(item.notes, 'trace_step:')}`、"
            f"trace_uuid=`{source.trace_uuid}`、seq=`{source.trace_seq}`"
        ),
        f"- 候选：{case.node} / {case.layer} / {case.tier} / {item.rule_id} / {case.prompt_origin}",
        f"- 建议标签：`{json_value(item.proposed.model_dump(mode='json'))}`",
        f"- needs_human_check：{str(item.needs_human_check).lower()}",
        "- 证据：",
    ]
    lines.extend(
        f"  - `{evidence.field}` ({evidence.phase})：> {evidence.quote}"
        for evidence in case.label_review.evidence
    )
    lines.extend(_review_note_lines(item.notes))
    lines.extend(["", "[ ] confirmed  [ ] rejected", "备注：", ""])
    return lines


def _review_note_lines(notes: Sequence[str]) -> list[str]:
    lines = []
    for note in notes:
        if note.startswith("target_criterion:"):
            lines.append(f"- 目标判据文本：{note.removeprefix('target_criterion:')}")
        elif note.startswith("same_frame:"):
            lines.append(f"- 同帧状态字段：{note.removeprefix('same_frame:')}")
        else:
            lines.append(f"- 备注：{note}")
    return lines


def _write_jsonl(path: Path, candidates: Sequence[Candidate]) -> None:
    contents = "".join(json_value(item.model_dump(mode="json")) + "\n" for item in candidates)
    path.write_text(contents, encoding="utf-8")


def _write_json(path: Path, value: object) -> None:
    path.write_text(json_value(value) + "\n", encoding="utf-8")


def spec_quote(marker: str) -> str:
    path = PROJECT_ROOT / "evals/judge_single_node/SPEC.md"
    line = next(
        (item.strip() for item in path.read_text(encoding="utf-8").splitlines() if marker in item),
        "",
    )
    if not line:
        raise ValueError(f"judge legacy evidence not found: {marker}")
    return line

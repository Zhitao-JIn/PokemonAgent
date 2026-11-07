"""Write the candidate bundle, the new-only review page, and the reviewer template."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from .node_prelabel_models import Candidate, json_value, note_value


def write_candidate_bundle(
    output_directory: Path,
    new_choose: Sequence[Candidate],
    new_judge: Sequence[Candidate],
    *,
    carried_choose: Sequence[Candidate],
    carried_judge: Sequence[Candidate],
    rejected_count: int,
    gap_lines: Sequence[str],
    audit_lines: Sequence[str],
    act_code_lines: Sequence[str],
) -> None:
    """Write JSONL bundles, the new-only review page, gaps, and the code table."""
    output_directory.mkdir(parents=True, exist_ok=True)
    _write_jsonl(output_directory / "choose.jsonl", [*carried_choose, *new_choose])
    _write_jsonl(output_directory / "judge.jsonl", [*carried_judge, *new_judge])
    (output_directory / "review.md").write_text(
        _review_markdown(
            [*new_choose, *new_judge],
            [*carried_choose, *carried_judge],
            rejected_count,
            gap_lines,
            audit_lines,
        ),
        encoding="utf-8",
    )
    result = {
        "decisions": {item.case.case_id: None for item in [*new_choose, *new_judge]},
        "notes": {},
    }
    _write_json(output_directory / "review_result.template.json", result)
    (output_directory / "gaps.md").write_text(
        "# Candidate gaps\n\n" + "\n".join(gap_lines) + "\n", encoding="utf-8"
    )
    (output_directory / "act_codes.md").write_text(
        "\n".join(act_code_lines) + "\n", encoding="utf-8"
    )


def _review_markdown(
    new_candidates: Sequence[Candidate],
    carried: Sequence[Candidate],
    rejected_count: int,
    gap_lines: Sequence[str],
    audit_lines: Sequence[str],
) -> str:
    counts = Counter(
        (
            item.case.node,
            item.case.tier,
            item.case.layer,
            item.rule_id,
            item.case.prompt_origin,
        )
        for item in new_candidates
    )
    lines = [
        "# Node set CP3 review (875b)",
        "",
        "## 沿用上轮审阅结果",
        "",
        f"上轮 confirmed 的 {len(carried)} 条原样沿用（case_id 与内容不变，本页不重复列出）：",
        "",
        *[f"- `{item.case.case_id}`" for item in sorted(carried, key=_by_case_id)],
        "",
        f"上轮 rejected 的 {rejected_count} 条已在选择阶段排除，不会再次出现。",
        "",
        f"## Summary（仅新增 {len(new_candidates)} 条）",
        "",
        "| Node | Tier | Layer | Rule | Prompt origin | Count |",
        "|---|---|---|---|---|---:|",
    ]
    for key, count in sorted(counts.items()):
        lines.append("| " + " | ".join((*key, str(count))) + " |")
    lines.extend(
        ["", "## Quotas and gaps", "", *gap_lines, "", "## Source audits", "", *audit_lines, ""]
    )
    for item in sorted(new_candidates, key=_by_case_id):
        lines.extend(_candidate_review_lines(item))
    return "\n".join(lines)


def _by_case_id(item: Candidate) -> str:
    return item.case.case_id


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
    ordered = sorted(candidates, key=_by_case_id)
    contents = "".join(json_value(item.model_dump(mode="json")) + "\n" for item in ordered)
    path.write_text(contents, encoding="utf-8")


def _write_json(path: Path, value: object) -> None:
    path.write_text(json_value(value) + "\n", encoding="utf-8")


__all__ = ["write_candidate_bundle"]

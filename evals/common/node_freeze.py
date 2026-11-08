"""Freeze reviewed node candidates into a versioned pilot dataset and its manifest."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from evals.common.node_case import NodeCase
from evals.common.node_scan_config import PROJECT_ROOT

VERSION = "v20261107_pilot"
REVIEWED_AT = "2026-11-08"
CANDIDATES_DIR = PROJECT_ROOT / ".tmp/node_set/candidates"
REVIEW_RESULT = PROJECT_ROOT / ".tmp/node_set/review_result.json"
BASELINE_DIRS = (
    ".worktrees/prompt-cache/.tmp/prompt_cache_cp4/rerun_after872/short_baseline_20261107",
    ".worktrees/prompt-cache/.tmp/prompt_cache_cp4/rerun_continued_20261106T170233Z/mid_e1",
    ".worktrees/prompt-cache/.tmp/prompt_cache_cp4/rerun_after872/targeted_divergence/mid_e1",
)
EXCLUSION_KEYWORDS = (
    ("fails_new_rules", "fails_new_rules"),
    ("target_required", "target_required_is_normal_probe"),
    ("not_sold_here", "info_not_in_prompt"),
    ("insufficient_funds", "info_not_in_prompt"),
    ("去重", "duplicate"),
    ("重复", "duplicate"),
    ("同族", "duplicate"),
    ("判对", "judge_was_correct"),
    ("原判 continue 更合理", "label_not_supported"),
    ("不能判必错", "not_definitely_wrong"),
    ("并非必错", "not_definitely_wrong"),
    ("证据未显示原判", "evidence_missing_original_decision"),
)
CHOOSE_TARGET = 15
JUDGE_TOTAL = 15
JUDGE_PER_LAYER = 3
JUDGE_PER_TIER = 5
JUDGE_FALSE_ACHIEVED = 4
JUDGE_HARD_POSITIVE = 3


def load_candidates(node: str, candidates_dir: Path = CANDIDATES_DIR) -> dict[str, dict[str, Any]]:
    """Read one candidate JSONL into a case_id-keyed mapping of candidate rows."""
    rows: dict[str, dict[str, Any]] = {}
    for line in (candidates_dir / f"{node}.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        rows[row["case"]["case_id"]] = row
    return rows


def freeze_node(
    node: str,
    dataset_dir: Path,
    candidates_dir: Path = CANDIDATES_DIR,
    review_path: Path = REVIEW_RESULT,
) -> dict[str, Any]:
    """Write confirmed cases under dataset_dir/VERSION and return the manifest it wrote."""
    review = json.loads(review_path.read_text(encoding="utf-8"))
    decisions: dict[str, str] = review["decisions"]
    notes: dict[str, str] = review.get("notes", {})
    rows = load_candidates(node, candidates_dir)
    confirmed = sorted(k for k, v in decisions.items() if v == "confirmed" and f"_{node}_" in k)
    missing = [case_id for case_id in confirmed if case_id not in rows]
    if missing:
        raise ValueError(f"confirmed case_id missing from {node} candidates: {missing}")
    root = dataset_dir / VERSION
    cases = [_freeze_case(rows[case_id], notes.get(case_id, "")) for case_id in confirmed]
    _write_cases(root, cases)
    rule_ids = [str(rows[case_id].get("rule_id", "")) for case_id in confirmed]
    rejected = sorted(k for k, v in decisions.items() if v == "rejected" and f"_{node}_" in k)
    manifest = build_manifest(node, cases, rule_ids, [notes.get(k, "") for k in rejected])
    (root / "manifest.json").write_text(_dump(manifest), encoding="utf-8")
    return manifest


def _freeze_case(row: dict[str, Any], note: str) -> NodeCase:
    """Return the candidate case with confirmed review state, validated and leak-checked."""
    data = json.loads(json.dumps(row["case"]))
    data["label_review"]["status"] = "confirmed"
    data["label_review"]["reviewed_at"] = REVIEWED_AT
    data["label_review"]["note"] = note
    case = NodeCase.model_validate(data)
    case.assert_prompt_is_unleaked()
    return case


def _write_cases(root: Path, cases: list[NodeCase]) -> None:
    """Write one JSON file per case; refuse to mix with files of a previous freeze."""
    cases_dir = root / "cases"
    cases_dir.mkdir(parents=True, exist_ok=True)
    keep = {f"{case.case_id}.json" for case in cases}
    for stale in cases_dir.glob("*.json"):
        if stale.name not in keep:
            raise FileExistsError(f"stale case file in frozen dataset: {stale}")
    for case in cases:
        (cases_dir / f"{case.case_id}.json").write_text(
            _dump(case.model_dump(mode="json")), encoding="utf-8"
        )


def build_manifest(
    node: str,
    cases: list[NodeCase],
    rule_ids: list[str],
    rejected_notes: list[str],
) -> dict[str, Any]:
    """Summarise sources, distributions, exclusions and quota gaps of the frozen cases."""
    reasons = _count(_exclusion_reason(note) for note in rejected_notes)
    return {
        "version": VERSION,
        "node": node,
        "frozen_at": REVIEWED_AT,
        "baselines": {
            "directories": list(BASELINE_DIRS),
            "cases_by_baseline": _count(case.source.baseline for case in cases),
            "distinct_trace_files": len({case.source.trace_file for case in cases}),
        },
        "count": len(cases),
        "prompt_origin": _count(case.prompt_origin for case in cases),
        "prompt_version": _count(f"{case.prompt.task}:{case.prompt.version}" for case in cases),
        "tier": _count(case.tier for case in cases),
        "layer": _count(case.layer for case in cases),
        "rule_hits": _count(rule_ids),
        "exclusions": {"rejected": len(rejected_notes), "reasons": reasons},
        "gaps": _choose_gaps(cases) if node == "choose" else _judge_gaps(cases),
    }


def _exclusion_reason(note: str) -> str:
    """Map a reviewer note to a stable exclusion category."""
    for keyword, reason in EXCLUSION_KEYWORDS:
        if keyword in note:
            return reason
    return "other"


def _choose_gaps(cases: list[NodeCase]) -> list[str]:
    """List choose quota shortfalls; empty when the target is met."""
    if len(cases) < CHOOSE_TARGET:
        return [f"total: target {CHOOSE_TARGET}, frozen {len(cases)}"]
    return []


def _judge_gaps(cases: list[NodeCase]) -> list[str]:
    """List judge quota shortfalls against the pilot targets."""
    layers = _count(case.layer for case in cases)
    tiers = _count(case.tier for case in cases)
    errors = _count(getattr(case.label, "error_type", "") for case in cases)
    checks = [("total", len(cases), JUDGE_TOTAL)]
    checks += [
        (f"layer {k}", layers.get(k, 0), JUDGE_PER_LAYER) for k in ("task", "episode", "run")
    ]
    checks += [("false_achieved", errors.get("false_achieved", 0), JUDGE_FALSE_ACHIEVED)]
    checks += [("hard_positive", errors.get("hard_positive", 0), JUDGE_HARD_POSITIVE)]
    checks += [(f"tier {k}", tiers.get(k, 0), JUDGE_PER_TIER) for k in ("short", "mid")]
    return [f"{name}: target {want}, frozen {got}" for name, got, want in checks if got < want]


def _count(values: Iterable[str]) -> dict[str, int]:
    """Count values into a key-sorted dict for deterministic JSON."""
    return dict(sorted(Counter(values).items()))


def _dump(value: object) -> str:
    """Serialise JSON deterministically with sorted keys and a trailing newline."""
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


__all__ = ["VERSION", "build_manifest", "freeze_node", "load_candidates"]

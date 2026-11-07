"""Classify act_call result codes and render the C0 evidence table."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping

from .node_scan_utils import _code
from .node_trace import RunTrace, TraceEvent

DETERMINISTIC_CODES = frozenset(
    {"exit_required", "target_required", "not_sold_here", "insufficient_funds"}
)
"""Codes that reject one action in one state identically on every attempt."""

HUMAN_CHECK_CODES = frozenset({"blocked"})
"""Codes whose determinism the executor could not settle without a human ruling."""

NO_CODE_VALUES = frozenset({"", "None"})
"""Placeholders for act_call events that recorded no result code at all."""

UNOBSERVED_REFUSALS = ("rejected", "script_rejected", "invalid_args", "no_target", "wrong_scene")
"""Refusal vocabulary absent from these baselines; treated as deterministic when observed."""

_CODE_NOTES = {
    "ok": "action executed successfully",
    "adjacent_to_target": "walk_to reached a cell adjacent to the NPC target",
    "battle_started": "random encounter interrupted the script",
    "map_changed": "the script crossed into another map",
    "budget_exhausted": "the script consumed its own step budget",
    "still_talking": "dialog did not finish within the press budget",
    "left_scene": "rollback found the scene already left",
    "exit_required": "target is a door; exit_map must run first",
    "target_required": "exit_map(-1) needs a warp target when exits are plural",
    "not_sold_here": "this shop never sells the requested item",
    "insufficient_funds": "the same money can never pay the same price",
}


def classify_act_code(code: str | None) -> str:
    """Classify one act_call result code for the C0 sample gate."""
    value = code if code is not None else "None"
    if value in NO_CODE_VALUES:
        return "no_code"
    if value in DETERMINISTIC_CODES:
        return "deterministic_rejection"
    if value in HUMAN_CHECK_CODES:
        return "needs_human_check"
    return "execution_or_interrupt"


def count_act_codes(trace: RunTrace) -> Counter[str]:
    """Count act_call result codes, splitting blocked results that already moved."""
    counts: Counter[str] = Counter()
    for event in trace.events:
        if event.kind != "act_call":
            continue
        code = _code(event) or ""
        counts[code] += 1
        if code == "blocked" and _steps_used(event) > 0:
            counts["blocked:partial"] += 1
    return counts


def act_code_lines(counts: Mapping[str, int], run_count: int) -> list[str]:
    """Render the deterministic act_call code classification table."""
    total = sum(value for key, value in counts.items() if ":" not in key)
    lines = [
        "# act_call code classification",
        "",
        f"- Baseline runs scanned: {run_count}.",
        f"- act_call events: {total}.",
        "- Only deterministic rejections enter C0 samples; needs_human_check codes are listed "
        "for a human ruling and are not sampled.",
        "",
        "| code | count | class | note |",
        "|---|---:|---|---|",
    ]
    for code in sorted(counts, key=lambda item: (-counts[item], item)):
        if ":" in code:
            continue
        lines.append(_act_code_row(code, counts[code], counts))
    lines.extend(_unobserved_lines(counts))
    return lines


def _act_code_row(code: str, count: int, counts: Mapping[str, int]) -> str:
    label = "<none>" if code == "" else code
    class_name = classify_act_code(code)
    return f"| `{label}` | {count} | {class_name} | {_act_code_note(code, counts)} |"


def _act_code_note(code: str, counts: Mapping[str, int]) -> str:
    if code in NO_CODE_VALUES:
        return "no result code recorded; unusable as rejection evidence"
    if code == "blocked":
        return (
            "no_route_in_observed_terrain; "
            f"{counts.get('blocked:partial', 0)} of {counts.get('blocked', 0)} results already "
            "moved before stopping, so partial execution is possible"
        )
    return _CODE_NOTES.get(code, "not analysed in this baseline; defaulted to needs_human_check")


def _unobserved_lines(counts: Mapping[str, int]) -> list[str]:
    missing = [code for code in UNOBSERVED_REFUSALS if code not in counts]
    if not missing:
        return []
    return ["", "- Not observed in these baselines: " + ", ".join(f"`{code}`" for code in missing)]


def _steps_used(event: TraceEvent) -> int:
    """Read how many steps a script consumed before it stopped."""
    data = event.content.data or {}
    try:
        return int(data.get("steps_used") or 0)
    except (TypeError, ValueError):
        return 0


__all__ = [
    "DETERMINISTIC_CODES",
    "HUMAN_CHECK_CODES",
    "act_code_lines",
    "classify_act_code",
    "count_act_codes",
]

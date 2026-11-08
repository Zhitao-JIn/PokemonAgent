"""Audit sampled image payloads, legacy sources, and prompt reconstructability."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .node_scan_config import IMAGE_AUDIT_UUIDS, PROJECT_ROOT, TRACE_ROOT
from .node_scan_models import ImageAudit, LegacyTraceAudit
from .node_scan_utils import _step
from .node_trace import PairedRunTrace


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

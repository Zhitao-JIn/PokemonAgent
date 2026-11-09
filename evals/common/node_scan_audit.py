"""Audit sampled image payloads and prompt reconstructability."""

from __future__ import annotations

import hashlib

from .node_scan_config import IMAGE_AUDIT_UUIDS
from .node_scan_models import ImageAudit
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

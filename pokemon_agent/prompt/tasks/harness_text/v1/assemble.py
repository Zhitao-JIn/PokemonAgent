"""按类型化素材渲染机械结算与判定文案。"""

import json
from pathlib import Path
from types import MappingProxyType

from ...interfaces.assembly import Compose
from .params import (
    EpisodeFallbackInput,
    EpisodeFallbackText,
    ErrorReasonInput,
    HarnessTextParams,
    JudgeReasonInput,
    MechanicalText,
    ReasonText,
    RunFallbackInput,
    RunFallbackText,
    TaskFallbackInput,
    TaskFallbackText,
    TaskMechanicalInput,
)

_LABELS = MappingProxyType(
    json.loads(Path(__file__).with_name("prompt.md").read_text(encoding="utf-8"))
)


def _task(value: TaskFallbackInput) -> TaskFallbackText:
    fact = _LABELS["task_summary"].format(
        count=value.act_count, reason=_LABELS[f"stop_{value.cause}"]
    )
    summary = fact + (_LABELS["task_scene"].format(scene=value.scene) if value.scene else "")
    keys = [_LABELS["summary_failed"], _LABELS["task_count_key"].format(count=value.act_count)]
    if value.scene:
        keys.append(_LABELS["last_scene_key"])
    return TaskFallbackText(
        kind=value.kind,
        summary=summary,
        fact_text=fact,
        quality_rationale=_LABELS["task_quality"],
        headline=_LABELS["task_headline"],
        keys=keys,
    )


def _episode(value: EpisodeFallbackInput) -> EpisodeFallbackText:
    count = len(value.tasks)
    summary = _LABELS["episode_summary"].format(
        termination=value.termination, count=count, acts=value.act_count
    )
    details = _LABELS["detail_separator"].join(
        _LABELS["episode_detail"].format(id=t.task_id, termination=t.termination, steps=t.steps)
        for t in value.tasks
    )
    if details:
        summary += _LABELS["episode_details"].format(details=details)
    keys = [
        _LABELS["summary_failed"],
        _LABELS["episode_tasks_key"].format(count=count)[:12],
        _LABELS["episode_acts_key"].format(count=value.act_count)[:12],
    ]
    if value.tasks:
        keys.append(_LABELS["termination_key"].format(termination=value.tasks[-1].termination)[:12])
    return EpisodeFallbackText(
        kind=value.kind,
        summary=summary,
        quality_rationale=_LABELS["episode_quality"],
        headline=_LABELS["episode_headline"].format(count=count),
        keys=keys[:5],
    )


def _run(value: RunFallbackInput) -> RunFallbackText:
    count = len(value.episodes)
    summary = _LABELS["run_summary"].format(count=count)
    details = _LABELS["detail_separator"].join(
        _LABELS["run_detail"].format(id=e.episode_id, termination=e.termination, tasks=e.tasks)
        for e in value.episodes
    )
    summary += _LABELS["run_details"].format(details=details) if details else _LABELS["run_empty"]
    keys = [_LABELS["summary_failed"], _LABELS["run_episodes_key"].format(count=count)[:12]]
    if value.episodes:
        keys.append(
            _LABELS["termination_key"].format(termination=value.episodes[-1].termination)[:12]
        )
    return RunFallbackText(
        kind=value.kind,
        summary=summary,
        quality_rationale=_LABELS["run_quality"],
        headline=_LABELS["run_headline"].format(count=count),
        keys=keys[:5],
    )


def _judge(value: JudgeReasonInput) -> ReasonText:
    if (
        value.termination in {"goal_done", "interrupted", "blocked"}
        and value.verdict_reason is not None
    ):
        return ReasonText(kind=value.kind, reason=value.verdict_reason)
    said = (
        value.verdict_reason
        if value.verdict_reason is not None
        else _LABELS[f"not_asked_{value.layer}"]
    )
    if value.overturn_note is not None and value.verdict_reason is not None:
        said = _LABELS["overturned"].format(
            note=value.overturn_note or _LABELS["no_overturn_reason"], verdict=value.verdict_reason
        )
    if value.termination is not None:
        said = _LABELS["mechanical_judge"].format(termination=value.termination, said=said)
    return ReasonText(kind=value.kind, reason=said)


def assemble(params: HarnessTextParams, compose: Compose) -> str:
    """返回与输入种类一致的类型化文案结果。"""
    value = params.value
    if isinstance(value, TaskFallbackInput):
        result = _task(value)
    elif isinstance(value, EpisodeFallbackInput):
        result = _episode(value)
    elif isinstance(value, RunFallbackInput):
        result = _run(value)
    elif isinstance(value, TaskMechanicalInput):
        result = MechanicalText(
            kind=value.kind,
            reason=_LABELS["mechanical_reason"].format(
                goal=value.goal, termination=value.termination, steps=value.steps
            ),
            quality_rationale=_LABELS["mechanical_quality"],
        )
    elif isinstance(value, JudgeReasonInput):
        result = _judge(value)
    else:
        assert isinstance(value, ErrorReasonInput)
        result = ReasonText(kind=value.kind, reason=_LABELS[f"{value.context}_error"])
    return result.model_dump_json()

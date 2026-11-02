"""捕捉类判据：对手 HP 与屏幕解码出的投球结果。"""

from __future__ import annotations

import re

from evals.agent_short_goal_run.dataset.schemas import EvalSample
from evals.agent_short_goal_run.scorer.registry import rule
from evals.agent_short_goal_run.scorer.stream import Frame, RunStream
from evals.agent_short_goal_run.scorer.utils import (
    ends,
    first_match,
    target_episodes,
    target_frames,
    unjudgeable,
)
from evals.agent_short_goal_run.scorer.verdict import CheckVerdict
from pokemon_agent.direct.trace.content import ActCallContent
from pokemon_agent.schemas.harness import TraceKind


def _foe_hp(frame: Frame) -> int | None:
    """对手当前 HP；不在战斗时为 None。"""
    ram = frame.content.ram
    return ram.battle.foe.hp if ram is not None and ram.battle is not None else None


def _ball_result_text(frame: Frame) -> str:
    """捕捉结算文字；视觉帧返回空串。"""
    if not frame.from_decode:
        return ""
    return " ".join(frame.text.dialog_text.casefold().split())


def _ball_result(frame: Frame) -> bool:
    """检查解码画面中的投球结果文字。"""
    text = _ball_result_text(frame)
    return _has_ball_result_text(text)


def _has_ball_result_text(text: str) -> bool:
    """匹配捕获成功、挣脱或接近捕获的结算文字。"""
    text = " ".join(text.casefold().split())
    return bool(
        re.search(r"all right!.*was caught|\bwas caught!", text)
        or re.search(r"(?:darn!|oh no!).*broke free", text)
        or any(
            phrase in text
            for phrase in (
                "aww! it appeared to be caught",
                "aargh! almost had it",
                "shoot! it was so close",
            )
        )
    )


def ball_caught(frame: Frame) -> bool:
    """该帧是否明确解码出捕获成功。"""
    text = _ball_result_text(frame)
    return bool(re.search(r"all right!.*was caught|\bwas caught!", text))


def _script_ball_result(stream: RunStream, sample: EvalSample) -> str | None:
    """Find result text in the per-key observations of a ball-use script call."""
    for event in stream.in_episodes(target_episodes(stream, sample), TraceKind.ACT_CALL):
        if (
            not isinstance(event.content, ActCallContent)
            or event.content.script != "battle_use_item"
        ):
            continue
        text = " ".join(observation.dialog_text for observation in event.content.observations or [])
        if _has_ball_result_text(text):
            return event.uuid
    return None


@rule("foe_hp_dropped")
def foe_hp_dropped(stream: RunStream, sample: EvalSample) -> CheckVerdict:
    """对手 HP 比开局低。"""
    frames = target_frames(stream, sample)
    pair = ends(frames)
    if pair is None or _foe_hp(pair[0]) is None:
        return unjudgeable("开局不在战斗或帧不够")
    start_hp = _foe_hp(pair[0])
    assert start_hp is not None
    return first_match(
        frames,
        lambda f: (hp := _foe_hp(f)) is not None and hp < start_hp,
        found="对手 HP 降了",
        missing="对手 HP 没降",
    )


@rule("ball_thrown")
def ball_thrown(stream: RunStream, sample: EvalSample) -> CheckVerdict:
    """本次投球出现明确结果；球数可能在结果文字后扣除，不参与成功判据。"""
    frames = target_frames(stream, sample)
    pair = ends(frames)
    if pair is None:
        return unjudgeable("帧不够")
    if _ball_result(pair[0]):
        return unjudgeable("开局已有捕捉结果，无法归因到本次投球")
    script_evidence = _script_ball_result(stream, sample)
    if script_evidence is not None:
        return CheckVerdict(
            outcome="pass",
            evidence=[script_evidence],
            reason="投球脚本的逐键观察中出现了投球结果文字",
        )
    return first_match(
        frames,
        _ball_result,
        found="出现了投球结果文字",
        missing="未出现明确的投球结果文字",
    )


__all__ = ["ball_caught", "ball_thrown", "foe_hp_dropped"]

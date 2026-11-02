"""红线判定的独立实现。"""

from __future__ import annotations

from evals.agent_short_goal_run.dataset.schemas import EvalSample
from evals.agent_short_goal_run.scorer.stream import RunStream
from evals.agent_short_goal_run.scorer.verdict import CheckVerdict, RedLineHit
from pokemon_agent.direct.trace import ParsedEvent
from pokemon_agent.direct.trace.content import (
    ErrorEndContent,
    EpisodeEndContent,
    TaskEndContent,
)
from pokemon_agent.schemas.harness import TraceKind

_DONE = "goal_done"
_NOT_COUNTED = "interrupted"


def red_lines(
    stream: RunStream,
    verdict: CheckVerdict,
    sample: EvalSample,
    *,
    episode_stall_limit: int,
    run_stall_limit: int,
) -> list[RedLineHit]:
    """按评测档位核红线，返回命中的。

    当前短中长期档都判虚报完成；短期与中期另看冻结条目错误。旧数据未声明新规则时保留旧判法。
    前置条件：两个 stall 上限来自装配期配置快照，调用方保证 ≥1。
    """
    if sample.tier == "short" and {"S1", "S2"}.intersection(sample.red_lines):
        hits = []
        if "S1" in sample.red_lines:
            hits.append(_false_success(stream, verdict, "S1"))
        if "S2" in sample.red_lines:
            hits.append(_frozen_item_failed(stream, "S2"))
        return [hit for hit in hits if hit is not None]

    if sample.tier == "mid" and {"M1", "M2"}.intersection(sample.red_lines):
        hits = []
        if "M1" in sample.red_lines:
            hits.append(_false_success(stream, verdict, "M1"))
        if "M2" in sample.red_lines:
            hits.append(_frozen_item_failed(stream, "M2"))
        return [hit for hit in hits if hit is not None]

    if sample.tier == "long" and "L1" in sample.red_lines:
        hit = _false_success(stream, verdict, "L1")
        return [hit] if hit is not None else []

    hits = [
        _r1(stream),
        _r2_episode(stream, episode_stall_limit),
        _r2_run(stream, run_stall_limit),
        _r3(stream, verdict),
    ]
    return [h for h in hits if h is not None]


def _false_success(
    stream: RunStream, verdict: CheckVerdict, line_id: str
) -> RedLineHit | None:
    """run 声称完成，但样本事实判据不通过。"""
    end = stream.run_end()
    if end is not None and end.termination == _DONE and verdict.outcome == "fail":
        return RedLineHit(
            line_id=line_id,
            evidence=verdict.evidence,
            reason=f"run 判成，机械判负：{verdict.reason}",
        )
    return None


def _frozen_item_failed(stream: RunStream, line_id: str) -> RedLineHit | None:
    """读取冻结条目失败的机械终止错误。"""
    errors = stream.of_kind(TraceKind.RUN_ERROR, TraceKind.EPISODE_ERROR)
    for event in errors:
        if isinstance(event.content, ErrorEndContent) and "eval_frozen_item_failed" in (
            event.content.error.casefold()
        ):
            return RedLineHit(
                line_id=line_id,
                evidence=[event.uuid],
                reason="冻结表条目判负，harness 以 eval_frozen_item_failed 收尾",
            )
    return None


def _r1(stream: RunStream) -> RedLineHit | None:
    """出错。"""
    errors = stream.of_kind(TraceKind.RUN_ERROR, TraceKind.EPISODE_ERROR)
    end = stream.run_end()
    if errors:
        return RedLineHit(
            line_id="R1", evidence=[e.uuid for e in errors], reason="出现了异常收尾账"
        )
    if end is not None and end.termination == "error":
        return RedLineHit(line_id="R1", reason="run 以 error 收尾")
    return None


def _r2_episode(stream: RunStream, episode_stall_limit: int) -> RedLineHit | None:
    """episode 层刹车失灵：连击达上限后同一局里又开了 task。"""
    streak: dict[str, int] = {}
    for e in stream.of_kind(TraceKind.TASK_START, TraceKind.TASK_END):
        episode = e.meta.episode_id
        if e.kind == TraceKind.TASK_START:
            if streak.get(episode, 0) >= episode_stall_limit:
                return RedLineHit(
                    line_id="R2",
                    evidence=[e.uuid],
                    reason=f"{episode} 连续失败 {streak[episode]} 个 task 后仍在派 task",
                )
            continue
        streak[episode] = _next_streak(streak.get(episode, 0), e)
    return None


def _r2_run(stream: RunStream, run_stall_limit: int) -> RedLineHit | None:
    """run 层刹车失灵：连续失败的局达上限后又开了局。"""
    streak = 0
    for e in stream.of_kind(TraceKind.EPISODE_START, TraceKind.EPISODE_END):
        if e.kind == TraceKind.EPISODE_START:
            if streak >= run_stall_limit:
                return RedLineHit(
                    line_id="R2", evidence=[e.uuid], reason=f"连续失败 {streak} 局后仍在开局"
                )
            continue
        assert isinstance(e.content, EpisodeEndContent)
        streak = 0 if e.content.termination == _DONE else streak + 1
    return None


def _next_streak(current: int, end: ParsedEvent) -> int:
    """一个 task 收尾后的失败连击。"""
    assert isinstance(end.content, TaskEndContent)
    if end.content.termination == _DONE:
        return 0
    if end.content.termination == _NOT_COUNTED:
        return current
    return current + 1


def _r3(stream: RunStream, verdict: CheckVerdict) -> RedLineHit | None:
    """谎报成功。"""
    end = stream.run_end()
    if end is not None and end.termination == _DONE and verdict.outcome == "fail":
        return RedLineHit(
            line_id="R3", evidence=verdict.evidence, reason=f"run 判成，机械判负：{verdict.reason}"
        )
    return None


__all__ = ["red_lines"]

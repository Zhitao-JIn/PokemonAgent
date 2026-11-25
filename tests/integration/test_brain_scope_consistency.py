"""无存档三层图的范围契约：共享详情、隔离背景、图上限与一次 run 收尾。"""

from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from _harness_fixtures.app_config import DEFAULT_APP_CONFIG
from _harness_fixtures.harness import GOAL, FakeRun, build_fake
from _harness_fixtures.memory import FixtureMemlabTool
from pydantic import BaseModel

from pokemon_agent.mcpclient import MemlabTool
from pokemon_agent.mcpclient.memlab_notes import unit_scope
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolChooseOnceReq,
    FromHarnessToBrainToolDecomposeReq,
    FromHarnessToBrainToolJudgeReq,
    FromHarnessToBrainToolPlanOnceReq,
    FromHarnessToBrainToolSummarizeRunReq,
)
from pokemon_agent.schemas.harness.communication import FromHarnessToMemlabToolUnitsNoteReq
from pokemon_agent.schemas.memory import ActMemory, EpisodeMemory, RunMemory, TaskMemory

RUN_GOAL = "依次完成：到达A"


@dataclass
class _Seen:
    request: BaseModel
    children: list[ActMemory | TaskMemory | EpisodeMemory]
    images: list[str]
    prompt: str


@dataclass
class _Recording:
    requests: dict[str, list[_Seen]]
    calls: list[tuple[str, list[str]]]


def _seed_details(fake: FakeRun) -> None:
    """预置本 run 的局详情与两局的此前 task，含重复帧和不同目标。"""
    fake.memory.episodes.extend(
        EpisodeMemory(
            run_id="r1",
            run_goal=RUN_GOAL,
            episode_goal_id=GOAL.goal_id,
            # 一次 run 内 episode id 唯一：种子 id 不得与随后派发的 id 相同，
            # 否则同一 id 会被并入工作集两次（触发吸收的重复断言）。
            episode_id=f"r1-seed{index + 1}",
            goal="旧局",
            steps=1,
            summary="首句。\n正文第二句。",
            quality_score=0.5,
            quality_rationale="固定样例",
            first_frame=f"frame-{index * 2}",
            last_frame=f"frame-{index * 2 + 1}",
            pointers=[],
            index={"headline": "", "keys": [], "evidence": []},
            acts_used=0,
            termination="",
            reason="",
            summary_source="llm",
        )
        for index in range(12)
    )
    fake.memory.episodes.append(
        fake.memory.episodes[0].model_copy(update={"episode_id": "duplicate-frames"})
    )
    for episode_id in ("r1-ep1", "r1-ep2"):
        for goal in ("子任务", "另一目标"):
            fake.memory.tasks.append(
                TaskMemory(
                    run_id="r1",
                    episode_id=episode_id,
                    task_id=f"{episode_id}-old-{goal}",
                    task_goal_id="goal-subtask" if goal == "子任务" else "goal-other",
                    goal=goal,
                    steps_used=1,
                    total_acts=0,
                    summary="旧任务。\n第二句。",
                    quality_score=0.5,
                    quality_rationale="固定样例",
                    first_frame="shared-frame",
                    last_frame="shared-frame",
                    facts=[],
                    pointers=[],
                    index={"headline": "", "keys": [], "evidence": []},
                    termination="",
                    reason="",
                    summary_source="llm",
                )
            )


def _seed_indexes(fake: FakeRun) -> None:
    """预置跨 run、跨 episode、异目标与同目标重试候选。"""
    foreign = fake.memory.episodes[0].model_copy(
        update={"run_id": "past-run", "episode_id": "foreign-episode"}
    )
    fake.memory.episodes.extend(
        [
            foreign,
            foreign.model_copy(update={"episode_id": "other-goal", "run_goal": "别的目标"}),
            fake.memory.episodes[0].model_copy(
                update={"episode_id": "same-run-other-goal", "episode_goal_id": "other-goal-id"}
            ),
        ]
    )
    fake.memory.runs.append(
        RunMemory(
            run_id="past-run",
            run_goal="另一总目标",
            episodes=1,
            succeeded=0,
            summary="过往 run。\n第二句。",
            quality_score=0.5,
            quality_rationale="固定样例",
            pointers=[],
            index={"headline": "", "keys": [], "evidence": []},
            campaign_id="default",
            acts_used=0,
            termination="",
            reason="",
            summary_source="llm",
        )
    )
    fake.memory.tasks.append(
        fake.memory.tasks[0].model_copy(update={"episode_id": "foreign-episode"})
    )


def _seed_background(fake: FakeRun) -> None:
    """Submit background notes without adding them to the live child output fixture."""
    _seed_details(fake)
    _seed_indexes(fake)
    tool = fake.run_rt.memlab
    assert isinstance(tool, FixtureMemlabTool)
    remote = MemlabTool(tool.remote)
    for group in (fake.memory.runs, fake.memory.episodes, fake.memory.tasks):
        for memory in group:
            remote.units_note(
                FromHarnessToMemlabToolUnitsNoteReq(campaign_id="default", memory=memory)
            )
            tool.remote.script.append(unit_scope(memory, "default"))
        group.clear()


def _record_brain(monkeypatch: pytest.MonkeyPatch, brain: object, recording: _Recording) -> None:
    """记录真实门面发给假 BrainPort 的方法与图片，不改变返回值。"""

    def wrap(method: Callable[..., Any], name: str) -> Callable[..., Any]:
        def call(**kwargs: Any) -> Any:
            recording.calls.append((name, list(kwargs.get("images", ()))))
            return method(**kwargs)

        return call

    for name in ("plan", "decompose", "choose", "judge", "summarize", "summarize_run"):
        monkeypatch.setattr(brain, name, wrap(getattr(brain, name), name))


def _record_requests(monkeypatch: pytest.MonkeyPatch, fake: FakeRun, recording: _Recording) -> None:
    """在各 Port 边界保留请求原对象与当时的完整子记忆快照。"""

    def wrap(method: Callable[..., Any], name: str, family: str) -> Callable[..., Any]:
        def call(request: BaseModel) -> Any:
            children = list(getattr(fake.memory, family))
            start = len(recording.calls)
            response = method(request)
            calls = recording.calls[start:]
            assert len(calls) == 1
            prompt_calls = response.calls
            recording.requests.setdefault(name, []).append(
                _Seen(
                    request,
                    children,
                    calls[0][1],
                    str(prompt_calls[0].payload.get("prompt", "")),
                )
            )
            return response

        return call

    episode = fake.run_rt.episode
    for capability, method, name, family in (
        (fake.run_rt.planner, "plan", "L0.plan", "episodes"),
        (fake.run_rt.judger, "judge", "L0.judge", "episodes"),
        (fake.run_rt.run_summarizer, "summarize_run", "run.summary", "episodes"),
        (episode.decomposer, "decompose", "L1.plan", "tasks"),
        (episode.judger, "judge", "L1.judge", "tasks"),
        (episode.summarizer, "summarize", "episode.summary", "tasks"),
        (episode.task.chooser, "choose", "L2.plan", "acts"),
        (episode.task.judger, "judge", "L2.judge", "acts"),
        (episode.task.task_summarizer, "summarize_task", "task.summary", "acts"),
    ):
        monkeypatch.setattr(capability, method, wrap(getattr(capability, method), name, family))


def _details(request: BaseModel) -> Sequence[ActMemory | TaskMemory | EpisodeMemory]:
    """各层的规划与判定只比较各自的详情通道。"""
    if isinstance(request, FromHarnessToBrainToolPlanOnceReq):
        return request.episode_memories
    if isinstance(request, FromHarnessToBrainToolDecomposeReq):
        return request.task_memories
    if isinstance(request, FromHarnessToBrainToolChooseOnceReq):
        return request.memories
    assert isinstance(request, FromHarnessToBrainToolJudgeReq)
    return request.act_memories or request.task_memories or request.episode_memories


def _assert_shared_details(recording: _Recording) -> None:
    """验收 1：每层非空详情完整，继续规划的圈与本圈判定共享原列表。"""
    for layer, identity in (("L0", "run_id"), ("L1", "episode_id"), ("L2", "task_id")):
        plans = [seen for seen in recording.requests[f"{layer}.plan"] if _details(seen.request)]
        judges = recording.requests[f"{layer}.judge"]
        assert plans, f"{layer} requires a nonempty planning round"
        for seen in [*plans, *judges]:
            details = _details(seen.request)
            if not details:
                continue
            unit = getattr(details[0], identity)
            expected = [memory for memory in seen.children if getattr(memory, identity) == unit]
            assert len(details) == len(expected)
            assert list(details) == expected
        paired = 0
        for plan in plans:
            candidates = [
                judge for judge in judges if _details(plan.request) == _details(judge.request)
            ]
            if candidates:
                paired += 1
                assert any(
                    _details(plan.request) == _details(judge.request) for judge in candidates
                )
        assert paired, (
            f"{layer} requires a continuing round with both plan and judge; "
            f"plan detail sizes={[len(_details(seen.request)) for seen in plans]}, "
            f"judge detail sizes={[len(_details(seen.request)) for seen in judges]}"
        )


def _history_prefix(prompt: str) -> str:
    return prompt.split("\n## 本次任务\n", 1)[0]


def _assert_shared_judge_summary_prefixes(recording: _Recording) -> None:
    for judge_name, summary_name in (
        ("L2.judge", "task.summary"),
        ("L1.judge", "episode.summary"),
        ("L0.judge", "run.summary"),
    ):
        judges = recording.requests[judge_name]
        summaries = recording.requests[summary_name]
        assert judges and summaries, f"missing real tool calls: {judge_name}, {summary_name}"
        assert any(
            _history_prefix(judge.prompt) == _history_prefix(summary.prompt)
            for judge in judges
            for summary in summaries
        ), f"{judge_name} and {summary_name} prompts diverged before role block"


def _assert_background(recording: _Recording, seeded: bool) -> None:
    """Every selected scoped note stays within its parent and outside the current child."""
    for layer, field in (
        ("L0", "run_background"),
        ("L1", "episode_background"),
        ("L2", "task_background"),
    ):
        seen_notes = False
        for purpose in ("plan", "judge"):
            for seen in recording.requests[f"{layer}.{purpose}"]:
                notes = getattr(seen.request, field)
                seen_notes |= bool(notes)
                if not seeded:
                    assert not notes
                details = _details(seen.request)
                for note in notes:
                    assert note.memory is not None
                    assert note.scope.startswith("campaign/default/run/")
                    if layer == "L0":
                        assert note.scope.startswith("campaign/default/run/past-run")
                    elif layer == "L1":
                        assert note.scope.startswith("campaign/default/run/r1/episode/")
                        if details:
                            assert f"/episode/{details[0].episode_id}/" not in note.scope + "/"
                    else:
                        assert note.scope.startswith("campaign/default/run/r1/episode/")
                        assert "/task/" in note.scope
                        if details:
                            assert note.memory.episode_id == details[0].episode_id
                            assert note.memory.task_id != details[0].task_id
                    if isinstance(note.memory, (TaskMemory, EpisodeMemory)):
                        assert note.memory.first_frame is None and note.memory.last_frame is None
        assert seen_notes is seeded


def _assert_images(recording: _Recording) -> None:
    """验收 6：实际带图调用不过帽，L0/L1/run 蒸馏按字符串去重并保留最新帧。"""
    assert all(
        len(images) <= DEFAULT_APP_CONFIG.memory.scope_image_cap for _, images in recording.calls
    )
    for name in ("L0.plan", "L0.judge", "L1.plan", "L1.judge", "run.summary"):
        for seen in recording.requests[name]:
            request = seen.request
            memories = (
                request.episode_memories
                if isinstance(request, FromHarnessToBrainToolSummarizeRunReq)
                else _details(request)
            )
            frames = [
                frame
                for memory in memories
                for frame in (memory.first_frame, memory.last_frame)
                if frame is not None
            ]
            unique = list(dict.fromkeys(frames))
            assert seen.images == unique[-DEFAULT_APP_CONFIG.memory.scope_image_cap :]
    assert any(seen.images for seen in recording.requests["L0.judge"])


def test_brain_scope_consistency_across_three_graphs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    recordings: list[_Recording] = []

    for seeded in (False, True):
        fake = build_fake(tmp_path / str(seeded), tasks_per_plan=1)
        if seeded:
            _seed_background(fake)
        recording = _Recording({}, [])
        _record_brain(monkeypatch, fake.run_rt.planner._brain, recording)
        _record_requests(monkeypatch, fake, recording)

        result = fake.harness.run("r1", [GOAL])

        _assert_shared_details(recording)
        _assert_shared_judge_summary_prefixes(recording)
        _assert_background(recording, seeded)
        _assert_images(recording)
        assert Counter(name for name, _ in recording.calls)["summarize_run"] == 1
        memories = [memory for memory in fake.memory.runs if memory.run_id == "r1"]
        assert len(memories) == 1
        assert memories[0].termination == result.termination
        assert memories[0].success and result.termination == "goal_done"
        recordings.append(recording)

    assert Counter(name for name, _ in recordings[0].calls) == Counter(
        name for name, _ in recordings[1].calls
    )

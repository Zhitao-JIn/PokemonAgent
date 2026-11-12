"""结算携带记忆的三段路：`summarize_*` 交出来、`close_*` 装进去、`t*_end` 渲出来。

**为什么要钉这三段**：父层只认结算里的那一条（spec 4.3 的 `carried`）。
任何一段断了都不会报错——`memory` 悄悄变成 None，父层退回"按 id 补读"，
于是"每圈全量 index+expand"这个本任务要消掉的东西会以一种看不出来的方式回来。
所以这里从写入方一直钉到账面：返回值、`TaskOutput` / `EpisodeOutput`、渲染正文。
"""

from __future__ import annotations

from pathlib import Path

from _harness_fixtures.harness import build_fake
from langgraph.runtime import Runtime

from pokemon_agent.brain import EpisodeSummary, Goal
from pokemon_agent.direct.trace import render
from pokemon_agent.harness.episode.episode_done.close_episode import close_episode
from pokemon_agent.harness.episode.episode_done.summarize_episode import summarize_episode
from pokemon_agent.harness.episode.episode_state import (
    EpisodeContext,
    EpisodeRunState,
)
from pokemon_agent.harness.task.task_done.close_task import close_task
from pokemon_agent.harness.task.task_done.summarize_task import summarize_task
from pokemon_agent.harness.task.task_state import TaskContext, TaskState
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolSummarizeResp,
    FromHarnessToBrainToolSummarizeTaskResp,
    FromHarnessToMemoryToolMemorizedRecord,
    FromHarnessToMemoryToolMemorizeResp,
    ModelCall,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendEpisodeEndReq,
    FromHarnessToTraceToolAppendTaskEndReq,
)
from pokemon_agent.schemas.harness.domain import (
    EpisodeOutput,
    TaskOutput,
    Termination,
    TraceKind,
)
from pokemon_agent.schemas.memory import ActMemory, EpisodeMemory, TaskMemory
from pokemon_agent.world import TaskScene

# ---- 素材 ----


def _snapshot(step: int) -> ActMemory.Observation:
    return ActMemory.Observation.model_validate(
        {
            "step": step,
            "scene": TaskScene.WALK.value,
            "facts": {},
            "place": {"map_id": 12, "x": 13, "y": 8},
        }
    )


def _act() -> ActMemory:
    return ActMemory(
        before=_snapshot(0),
        action="up",
        after=_snapshot(1),
        step=0,
        run_id="r1",
        episode_id="e1",
        task_id="t1",
        task_goal_id="g1",
        observations=[],
        outcome=None,
        before_frame=None,
        after_frame=None,
    )


def _task_memory() -> TaskMemory:
    return TaskMemory(
        run_id="r1",
        episode_id="e1",
        task_goal_id="g1",
        task_id="t1",
        goal="向东走出常青市",
        termination="goal_done",
        reason="换到了 1 号道路",
        steps_used=1,
        total_acts=0,
        summary="向东走一步，地图变成 12",
        quality_score=0.8,
        quality_rationale="路径可复用",
        facts=[],
        pointers=["0-1"],
        index={"headline": "向东出城", "keys": ["east"], "evidence": []},
        markdown="# 向东\n\n到了 1 号道路。",
        summary_source="llm",
    )


def _episode_memory() -> EpisodeMemory:
    return EpisodeMemory(
        episode_id="e1",
        run_id="r1",
        run_goal="走完第一个道馆",
        episode_goal_id="g1",
        goal="向东走出常青市",
        steps=1,
        acts_used=1,
        termination="goal_done",
        reason="达成了",
        summary="本局按计划走出常青市",
        quality_score=0.7,
        quality_rationale="目标明确",
        pointers=["t1"],
        index={"headline": "出城", "keys": ["east"], "evidence": []},
        markdown="# 本局\n\n走出常青市。",
        summary_source="llm",
    )


def _summary() -> EpisodeSummary:
    return EpisodeSummary(
        summary="总结", reason="本局按计划收场", quality_score=0.5, quality_rationale="理由"
    )


def _goal() -> Goal:
    return Goal(goal_id="g1", goal="向东走出常青市", success_criteria="换图", max_steps=3)


def _task_state(**overrides: object) -> TaskState:
    fields: dict[str, object] = {
        "run_id": "r1",
        "episode_id": "e1",
        "goal": _goal(),
        "task_id": "t1",
        "total_acts": 0,
        "task_ctx": TaskContext(working_set=[_act()]),
        "termination": Termination.GOAL_DONE,
        "step": 1,
    }
    fields.update(overrides)
    return TaskState(**fields)  # type: ignore[arg-type]


def _episode_state(**overrides: object) -> EpisodeRunState:
    fields: dict[str, object] = {
        "run_id": "r1",
        "run_goal": "走完第一个道馆",
        "episode_id": "e1",
        "goal": _goal(),
        "ep_ctx": EpisodeContext(working_set=[_task_memory()]),
        "termination": Termination.STALLED,
        "step": 1,
        "total_acts": 1,
    }
    fields.update(overrides)
    return EpisodeRunState(**fields)  # type: ignore[arg-type]


# ---- 假件：两个模型口 + 一个"库里已有这条"的记忆口 ----


class _TaskSummarizer:
    def __init__(self, memory: TaskMemory) -> None:
        self._memory = memory

    def summarize_task(self, _req):
        return FromHarnessToBrainToolSummarizeTaskResp(
            summary=_summary(),
            memory=self._memory,
            calls=[ModelCall(payload={"ok": True, "started_at": 0.0, "ended_at": 0.0})],
        )


class _Summarizer:
    def __init__(self, memory: EpisodeMemory) -> None:
        self._memory = memory

    def summarize(self, _req):
        return FromHarnessToBrainToolSummarizeResp(
            summary=_summary(),
            episode_memory=self._memory,
            calls=[ModelCall(payload={"ok": True, "started_at": 0.0, "ended_at": 0.0})],
        )


class _ExistingMemory:
    """`memorize` 一律报 existing：库里已有同 id 的一条，这次什么都没写进去。"""

    def memorize(self, req):
        return FromHarnessToMemoryToolMemorizeResp(
            existing=[
                FromHarnessToMemoryToolMemorizedRecord(kind=record.kind, uuid="u-existing")
                for record in req.records
            ]
        )


# ---- summarize_* ----


def test_summarize_task_hands_out_the_memory_it_just_wrote(tmp_path: Path) -> None:
    fake = build_fake(tmp_path)
    task_rt = fake.run_rt.episode.task
    memory = _task_memory()
    task_rt.task_summarizer = _TaskSummarizer(memory)

    result = summarize_task(_task_state(), Runtime(context=task_rt))

    assert result["reason"] == memory.reason
    assert result["memory"] is memory
    assert fake.memory.tasks[-1].task_id == "t1", "携带的那条必须真的写进了库"


def test_summarize_task_hands_out_nothing_when_the_store_already_had_it(tmp_path: Path) -> None:
    fake = build_fake(tmp_path)
    task_rt = fake.run_rt.episode.task
    task_rt.task_summarizer = _TaskSummarizer(_task_memory())
    task_rt.memory = _ExistingMemory()

    result = summarize_task(_task_state(), Runtime(context=task_rt))

    # 没写进去就不许说"这是刚写的那条"——父层按 id 补读（spec D8）。
    assert result["memory"] is None


def test_summarize_episode_hands_out_the_memory_it_just_wrote(tmp_path: Path) -> None:
    fake = build_fake(tmp_path)
    episode_rt = fake.run_rt.episode
    memory = _episode_memory()
    episode_rt.summarizer = _Summarizer(memory)

    result = summarize_episode(_episode_state(), Runtime(context=episode_rt))

    assert result["reason"] == "本局按计划收场"
    assert result["memory"] is memory
    assert fake.memory.episodes[-1].episode_id == "e1", "携带的那条必须真的写进了库"


def test_summarize_episode_hands_out_nothing_when_the_store_already_had_it(
    tmp_path: Path,
) -> None:
    fake = build_fake(tmp_path)
    episode_rt = fake.run_rt.episode
    episode_rt.summarizer = _Summarizer(_episode_memory())
    episode_rt.memory = _ExistingMemory()

    result = summarize_episode(_episode_state(), Runtime(context=episode_rt))

    assert result["memory"] is None


# ---- close_* ----


def test_close_task_carries_the_memory_into_the_settlement(tmp_path: Path) -> None:
    fake = build_fake(tmp_path)
    memory = _task_memory()

    output = close_task(_task_state(memory=memory), Runtime(context=fake.run_rt.episode.task))[
        "output"
    ]

    assert output.memory is memory
    assert output.model_dump()["memory"]["task_id"] == "t1", "结算序列化要带上它（不设 exclude）"


def test_close_episode_carries_the_memory_into_the_settlement(tmp_path: Path) -> None:
    fake = build_fake(tmp_path)
    memory = _episode_memory()

    output = close_episode(_episode_state(memory=memory), Runtime(context=fake.run_rt.episode))[
        "output"
    ]

    assert output.memory is memory
    assert output.model_dump()["memory"]["episode_id"] == "e1"


# ---- 渲染 ----


def _task_end(outcome: TaskOutput):
    return render.task_end(
        FromHarnessToTraceToolAppendTaskEndReq(
            kind=TraceKind.TASK_END,
            meta={"source": "close_task", "episode_id": "e1", "task_id": "t1", "step": 2},
            outcome_task=outcome,
        )
    )


def _episode_end(outcome: EpisodeOutput):
    return render.episode_end(
        FromHarnessToTraceToolAppendEpisodeEndReq(
            kind=TraceKind.EPISODE_END,
            meta={"source": "close_episode", "episode_id": "e1", "task_id": "", "step": 2},
            outcome_episode=outcome,
        )
    )


def test_task_end_renders_memory_in_the_write_account_shape() -> None:
    memory = _task_memory()

    content = _task_end(
        TaskOutput(
            task_goal_id="g1",
            task_id="t1",
            termination=Termination.GOAL_DONE,
            steps_used=1,
            memory=memory,
        )
    ).content

    # 与 write_task_memory 同形：正文各字段在场、来源章与代表帧不在。
    assert content["memory"]["summary"] == memory.summary
    assert content["memory"]["markdown"] == memory.markdown
    assert "goal" not in content["memory"]
    assert "first_frame" not in content["memory"]


def test_task_end_omits_the_key_when_the_settlement_carries_nothing() -> None:
    content = _task_end(
        TaskOutput(
            task_goal_id="g1",
            task_id="t1",
            termination=Termination.ERROR,
            steps_used=0,
        )
    ).content

    assert "memory" not in content, "没有就是省略，不写空值哨兵（同 frame / ram 的口径）"


def test_episode_end_renders_memory_in_the_write_account_shape() -> None:
    memory = _episode_memory()

    content = _episode_end(
        EpisodeOutput(
            episode_id="e1",
            episode_goal_id="g1",
            termination=Termination.GOAL_DONE,
            tasks_used=1,
            acts_used=1,
            memory=memory,
        )
    ).content

    assert content["memory"]["summary"] == memory.summary
    assert content["memory"]["markdown"] == memory.markdown
    assert "goal" not in content["memory"]
    assert "last_frame" not in content["memory"]


def test_episode_end_omits_the_key_when_the_settlement_carries_nothing() -> None:
    content = _episode_end(
        EpisodeOutput(
            episode_id="e1",
            episode_goal_id="g1",
            termination=Termination.ERROR,
            tasks_used=0,
            acts_used=0,
        )
    ).content

    assert "memory" not in content

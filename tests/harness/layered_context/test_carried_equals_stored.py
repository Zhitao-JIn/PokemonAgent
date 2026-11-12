"""T-EQ：**结算携带的那条记忆，与从库里读回来的那条逐字段相等、同序**。

这是整个吸收机制的地基：父层信任"结算里带来的就是刚写进去的那一条"，
所以这条等式一旦破了，父层的工作集就是另一份东西——而它不会报错，只会慢慢偏。

用**真实** `MemoryCapability` + 真 MCP 内存传输（`memory_server_context`），
写 act / task / episode 三种记录，各自走真实落盘与真实读回：
task 读回是 `TaskMemory.model_validate(payload)`、episode 是
`EpisodeMemory(**payload, markdown=content)`（episode 的 `markdown` 存的是正文列，
不在 payload 里）。任何字段不等就把差异字段贴出来，不做"归一化"。
"""

from __future__ import annotations

from pathlib import Path

from _doubles.memory_server import memory_server_context

from pokemon_agent.harness.memory_reads import read_working_set
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolMemorizeRecord,
    FromHarnessToMemoryToolMemorizeReq,
)
from pokemon_agent.schemas.memory import ActMemory, EpisodeMemory, TaskMemory
from pokemon_agent.world import TaskScene


def _snapshot(step: int) -> ActMemory.Observation:
    return ActMemory.Observation.model_validate(
        {
            "step": step,
            "scene": TaskScene.WALK.value,
            "facts": {},
            "place": {"map_id": 12, "x": 13, "y": 8},
        }
    )


def _act(step: int) -> ActMemory:
    return ActMemory(
        before=_snapshot(step),
        action="up",
        after=_snapshot(step + 1),
        step=step,
        run_id="r1",
        episode_id="e1",
        task_id="t1",
        task_goal_id="g1",
        observations=[],
        outcome=None,
        before_frame=None,
        after_frame=None,
    )


def _task(task_id: str, total_acts: int) -> TaskMemory:
    return TaskMemory(
        run_id="r1",
        episode_id="e1",
        task_goal_id="g1",
        task_id=task_id,
        goal="向东走出常青市",
        termination="goal_done",
        reason="换到了 1 号道路",
        steps_used=2,
        total_acts=total_acts,
        summary="向东走了两步，地图变成 12",
        quality_score=0.8,
        quality_rationale="路径可复用",
        facts=[],
        pointers=[f"{total_acts}-{total_acts + 2}"],
        index={"headline": "向东出城", "keys": ["east"], "evidence": []},
        markdown="# 向东\n\n到了 1 号道路。",
        summary_source="llm",
    )


def _episode() -> EpisodeMemory:
    return EpisodeMemory(
        episode_id="e1",
        run_id="r1",
        run_goal="走完第一个道馆",
        episode_goal_id="g1",
        goal="向东走出常青市",
        steps=2,
        acts_used=2,
        termination="goal_done",
        reason="达成了",
        summary="本局按计划走出常青市",
        quality_score=0.7,
        quality_rationale="目标明确",
        pointers=["t1", "t2"],
        index={"headline": "出城", "keys": ["east"], "evidence": []},
        markdown="# 本局\n\n走出常青市。",
        summary_source="llm",
    )


def _memorize(memory, kind: str, payload: dict) -> None:
    memory.memorize(
        FromHarnessToMemoryToolMemorizeReq(
            records=[FromHarnessToMemoryToolMemorizeRecord(kind=kind, payload=payload)]
        )
    )


def _assert_same_fields(carried, stored, label: str) -> None:
    left = carried.model_dump(mode="json")
    right = stored.model_dump(mode="json")
    diff = {
        field: (left.get(field), right.get(field))
        for field in set(left) | set(right)
        if left.get(field) != right.get(field)
    }
    assert not diff, f"{label} 携带对象与读回对象不一致：{diff}"


def test_carried_memories_equal_what_the_store_reads_back(tmp_path: Path) -> None:
    """act / task / episode 三种记录：携带 == 读回，且顺序按记忆服务的行序。"""
    early_task, late_task = _task("t0", 0), _task("t5", 5)
    acts = [_act(step=10), _act(step=11)]
    episode = _episode()

    with memory_server_context(tmp_path / "server") as (_, memory):
        for entry in acts:
            _memorize(memory, "act", entry.model_dump())
        # 故意先写 total_acts 大的那条：读回必须按 total_acts 升序，与写入序无关。
        for entry in (late_task, early_task):
            _memorize(memory, "task", entry.model_dump())
        _memorize(memory, "episode", episode.model_dump())

        stored_acts = [
            ActMemory.model_validate(item.payload)
            for item in read_working_set(memory, {"task_id": "t1"}, run_id="r1")
        ]
        stored_tasks = [
            TaskMemory.model_validate(item.payload)
            for item in read_working_set(memory, {"episode_id": "e1"}, run_id="r1")
        ]
        stored_episodes = [
            EpisodeMemory(**item.payload, markdown=item.content)
            for item in read_working_set(memory, {"run_id": "r1"}, run_id="r1")
        ]

    assert [entry.step for entry in stored_acts] == [10, 11]
    for carried, stored in zip(acts, stored_acts, strict=True):
        _assert_same_fields(carried, stored, f"ActMemory(step={carried.step})")

    assert [entry.task_id for entry in stored_tasks] == ["t0", "t5"]
    for carried, stored in zip([early_task, late_task], stored_tasks, strict=True):
        _assert_same_fields(carried, stored, f"TaskMemory({carried.task_id})")

    (stored_episode,) = stored_episodes
    _assert_same_fields(episode, stored_episode, "EpisodeMemory")

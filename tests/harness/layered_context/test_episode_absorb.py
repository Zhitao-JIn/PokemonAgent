"""T-CARRY / T-CATCHUP / T-DUP：父层吸收的是**刚结算的那一条**，且只并一次。

- **T-CARRY**：整局回归（多 task、其中一个跑挂、场景中途改变）。正常结算的 task 必须走
  `origin=carried`——出现 `store_catchup` 就说明结算对象在节点边界把 `memory` 弄丢了。
- **T-CATCHUP**：结算没带记忆（异常收场 / 空章 / `memorize` 报 `existing`）时按 id 补读，
  且同一次结算只并入一次。
- **T-DUP**：同一条记忆被并第二次就地炸（`merge_memory` 的键断言），不静默跳过。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from _doubles.memory_server import memory_server_context
from _harness_fixtures.harness import build_fake, every
from langgraph.runtime import Runtime

from pokemon_agent.brain import Goal
from pokemon_agent.harness.episode import compile_episode_graph
from pokemon_agent.harness.episode.episode_entry import begin_episode
from pokemon_agent.harness.episode.episode_state import EpisodeContext, EpisodeRunState
from pokemon_agent.harness.episode.perceive.absorb_task import absorb_task
from pokemon_agent.harness.memory_reads import read_working_set
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolMemorizeRecord,
    FromHarnessToMemoryToolMemorizeReq,
)
from pokemon_agent.schemas.harness.domain import EpisodeInput, TaskOutput, Termination
from pokemon_agent.schemas.memory import TaskMemory
from pokemon_agent.world import TaskScene


def _task_memory(
    task_id: str,
    total_acts: int,
    termination: str = "goal_done",
    run_id: str = "r1",
) -> TaskMemory:
    return TaskMemory(
        run_id=run_id,
        episode_id="r1-ep1",
        task_goal_id=f"g-{task_id}",
        task_id=task_id,
        goal="子任务",
        termination=termination,
        steps_used=2,
        total_acts=total_acts,
        summary=f"{task_id} 的总结",
        quality_score=0.5,
        quality_rationale="q",
        facts=[],
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
        reason="",
        summary_source="llm",
    )


def _store(memory, item: TaskMemory) -> None:
    memory.memorize(
        FromHarnessToMemoryToolMemorizeReq(
            records=[FromHarnessToMemoryToolMemorizeRecord(kind="task", payload=item.model_dump())]
        )
    )


def _state(pending: TaskOutput | None) -> EpisodeRunState:
    return EpisodeRunState(
        run_id="r1",
        run_goal="走完第一个道馆",
        episode_id="r1-ep1",
        goal=Goal(goal_id="g1", goal="到达A", success_criteria="在A", max_steps=6),
        ep_ctx=EpisodeContext(working_loaded=True),
        pending_task=pending,
    )


def _output(task_id: str, memory: TaskMemory | None, termination: Termination) -> TaskOutput:
    return TaskOutput(
        task_goal_id=f"g-{task_id}",
        task_id=task_id,
        termination=termination,
        steps_used=2,
        memory=memory,
    )


def _absorbed_events(trace) -> list[dict]:
    return [
        json.loads(event.content)
        for event in trace.read_events({})
        if event.kind == "absorb_working_set"
    ]


def test_carry_settlements_without_memory_fall_back_to_the_store_once(tmp_path: Path) -> None:
    """T-CATCHUP：结算没带记忆 → 按 id 补读一条；同一次结算只并一次、只记一条账。"""
    fake = build_fake(tmp_path)
    runtime = fake.run_rt.episode
    item = _task_memory("t1", 0)
    _store(fake.memory, item)
    state = _state(_output("t1", None, Termination.GOAL_DONE))

    first = absorb_task(state, Runtime(context=runtime))

    assert [memory.task_id for memory in first["ep_ctx"].working_set] == ["t1"]
    assert first["pending_task"] is None
    (event,) = _absorbed_events(fake.trace)
    assert event["query"] == "absorb origin=store_catchup"
    assert event["refs"] == ["(r1-ep1, t1)"]

    # 同一次结算再调一次：pending 已清空 → 空增量，不重复记账。
    assert absorb_task(state.model_copy(update=first), Runtime(context=runtime)) == {}
    assert len(_absorbed_events(fake.trace)) == 1


def test_catchup_reads_the_task_from_the_current_run(tmp_path: Path) -> None:
    fake = build_fake(tmp_path)
    current = _task_memory("t1", 3)
    with memory_server_context(tmp_path / "server") as (_capability, memory):
        _store(memory, _task_memory("t1", 2, run_id="r2"))
        _store(memory, current)
        fake.run_rt.episode.memory = memory
        updates = absorb_task(
            _state(_output("t1", None, Termination.GOAL_DONE)),
            Runtime(context=fake.run_rt.episode),
        )

    assert [item.model_dump() for item in updates["ep_ctx"].working_set] == [current.model_dump()]


def test_absorbing_the_same_task_twice_is_refused(tmp_path: Path) -> None:
    """T-DUP：重复吸收是 bug，就地炸——不静默跳过。"""
    fake = build_fake(tmp_path)
    item = _task_memory("t1", 0)
    state = EpisodeRunState(
        run_id="r1",
        run_goal="g",
        episode_id="r1-ep1",
        goal=Goal(goal_id="g1", goal="到达A", success_criteria="在A", max_steps=6),
        ep_ctx=EpisodeContext(working_set=[item], working_loaded=True),
        pending_task=_output("t1", item, Termination.GOAL_DONE),
    )

    with pytest.raises(AssertionError, match="两次"):
        absorb_task(state, Runtime(context=fake.run_rt.episode))


def test_a_whole_episode_carries_every_normal_task_and_absorbs_each_once(tmp_path: Path) -> None:
    """T-CARRY：整局回归——正常 task 全部 `carried`，跑挂的那个走 `store_catchup`。"""
    fake = build_fake(tmp_path, episode=every(3), task=every(2), fail_on_press=3)
    # 场景中途改变：知识只查一次，不该因此重查（D6）；这里同时验证它不影响吸收来源。
    original = fake.game.perceive_task
    frames = {"n": 0}

    def flip_scene():
        frames["n"] += 1
        response = original()
        scene = TaskScene.WALK if frames["n"] <= 3 else TaskScene.SHOP
        return response.model_copy(
            update={"observation": response.observation.model_copy(update={"scene": scene})}
        )

    fake.game.perceive_task = flip_scene

    deps = fake.run_rt.episode
    episode_input = EpisodeInput(
        run_id="r1",
        run_goal="走完第一个道馆",
        episode_id="r1-ep1",
        goal=Goal(goal_id="g1", goal="到达A", success_criteria="在A", max_steps=4),
    )
    state = begin_episode(deps, episode_input)
    graph = compile_episode_graph()
    for chunk in graph.stream(
        state,
        {"recursion_limit": deps.config.loop.episode_recursion_limit},
        context=deps,
        stream_mode="updates",
    ):
        for _node, update in chunk.items():
            state = state.model_copy(update=update)

    events = fake.trace.read_events({})
    dispatched = [
        json.loads(event.meta)["task_id"] for event in events if event.kind == "task_start"
    ]
    failed = {
        json.loads(event.meta)["task_id"]
        for event in events
        if event.kind == "task_end" and json.loads(event.content)["termination"] == "error"
    }
    absorptions = _absorbed_events(fake.trace)

    assert len(absorptions) == len(dispatched) >= 3, "每个派出的 task 恰好吸收一次"
    assert len(failed) == 1, f"本局应恰好有一个跑挂的 task，实为 {failed}"
    for event in absorptions:
        (ref,) = event["refs"]
        task_id = ref.removeprefix("(r1-ep1, ").removesuffix(")")
        if task_id in failed:
            assert event["query"] == "absorb origin=store_catchup"
        else:
            assert event["query"] == "absorb origin=carried", (
                f"{task_id} 是正常结算，携带记忆却在节点边界丢了——查 LangGraph 的 state 合并"
            )

    stored = [
        TaskMemory.model_validate(item.payload)
        for item in read_working_set(fake.memory, {"episode_id": "r1-ep1"}, run_id="r1")
    ]
    assert state.ep_ctx.working_set == stored

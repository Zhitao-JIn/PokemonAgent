"""T-CARRY / T-CATCHUP / T-DUP（run 层）：吸收的是刚结算的那一局，且只并一次。

- **T-CARRY**：整次 run 的图回归（多局、其中一局异常收场）。正常局必须走
  `origin=carried`——出现 `store_catchup` 就说明结算对象在节点边界把 `memory` 弄丢了。
- **T-CATCHUP**：结算没带记忆时按 `episode_id` 补读，且同一次结算只并入一次。
- **T-DUP**：同一局被并第二次就地炸（`merge_memory` 的键断言）。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from _harness_fixtures.harness import build_fake, every
from langgraph.runtime import Runtime

from pokemon_agent.brain import Goal
from pokemon_agent.harness.memory_reads import read_working_set
from pokemon_agent.harness.run import compile_run_graph
from pokemon_agent.harness.run.perceive.absorb_episode import absorb_episode
from pokemon_agent.harness.run.run_entry import default_run_goal, initial_plan
from pokemon_agent.harness.run.run_state import PlanContext, RunState
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolMemorizeRecord,
    FromHarnessToMemoryToolMemorizeReq,
)
from pokemon_agent.schemas.harness.domain import EpisodeOutput, Termination
from pokemon_agent.schemas.memory import DEFAULT_CAMPAIGN_ID, EpisodeMemory


def _episode_memory(episode_id: str) -> EpisodeMemory:
    return EpisodeMemory(
        run_id="r1",
        run_goal="走完第一个道馆",
        episode_goal_id=f"g-{episode_id}",
        episode_id=episode_id,
        goal="到达A",
        steps=1,
        acts_used=2,
        termination="goal_done",
        summary=f"{episode_id} 的总结",
        quality_score=0.5,
        quality_rationale="q",
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
        markdown=f"# {episode_id}",
        reason="",
        summary_source="llm",
    )


def _output(episode_id: str, memory: EpisodeMemory | None) -> EpisodeOutput:
    return EpisodeOutput(
        episode_id=episode_id,
        episode_goal_id=f"g-{episode_id}",
        termination=Termination.GOAL_DONE if memory is not None else Termination.ERROR,
        tasks_used=1,
        acts_used=2,
        memory=memory,
    )


def _store(memory, item: EpisodeMemory) -> None:
    memory.memorize(
        FromHarnessToMemoryToolMemorizeReq(
            records=[
                FromHarnessToMemoryToolMemorizeRecord(kind="episode", payload=item.model_dump())
            ]
        )
    )


def _state(pending: EpisodeOutput | None) -> RunState:
    return RunState(
        run_id="r1",
        campaign_id=DEFAULT_CAMPAIGN_ID,
        run_goal=Goal(goal="走完第一个道馆", success_criteria="拿到徽章"),
        goals=[],
        plan_ctx=PlanContext(working_loaded=True),
        pending_episode=pending,
    )


def _absorptions(trace) -> list[dict]:
    """只取 run 层的吸收账——同一份 trace 里还有 episode / task 层的吸收账。"""
    return [
        json.loads(event.content)
        for event in trace.read_events({})
        if event.kind == "absorb_working_set"
        and json.loads(event.meta).get("source") == "run.absorb_episode"
    ]


def test_catchup_reads_a_settlement_without_memory_once(tmp_path: Path) -> None:
    """T-CATCHUP：`memory=None` 的结算按 id 补读一条；再调一次是空增量、不重复记账。"""
    fake = build_fake(tmp_path)
    runtime = fake.run_rt
    item = _episode_memory("r1-ep1")
    _store(fake.memory, item)
    state = _state(_output("r1-ep1", None))

    first = absorb_episode(state, Runtime(context=runtime))

    assert [memory.episode_id for memory in first["plan_ctx"].working_set] == ["r1-ep1"]
    assert first["pending_episode"] is None
    (event,) = _absorptions(fake.trace)
    assert event["query"] == "absorb origin=store_catchup"
    assert event["refs"] == ["r1-ep1"]

    assert absorb_episode(state.model_copy(update=first), Runtime(context=runtime)) == {}
    assert len(_absorptions(fake.trace)) == 1


def test_absorbing_the_same_episode_twice_is_refused(tmp_path: Path) -> None:
    """T-DUP：重复吸收是 bug，就地炸。"""
    fake = build_fake(tmp_path)
    item = _episode_memory("r1-ep1")
    state = _state(_output("r1-ep1", item)).model_copy(
        update={"plan_ctx": PlanContext(working_set=[item], working_loaded=True)}
    )

    with pytest.raises(AssertionError, match="两次"):
        absorb_episode(state, Runtime(context=fake.run_rt))


def test_a_whole_run_carries_every_normal_episode_and_absorbs_each_once(tmp_path: Path) -> None:
    """T-CARRY：整次 run——正常局全部 `carried`，异常局走 `store_catchup`。"""
    fake = build_fake(tmp_path, run=every(3), fail_on_decompose=2)
    deps = fake.run_rt
    goals = [
        Goal(goal_id=f"g{number}", goal="到达A", success_criteria="在A", max_steps=2)
        for number in (1, 2, 3)
    ]
    state = RunState(
        run_id="r1",
        campaign_id=DEFAULT_CAMPAIGN_ID,
        run_goal=default_run_goal(goals),
        goals=initial_plan(goals),
    )

    graph = compile_run_graph()
    for chunk in graph.stream(
        state,
        {"recursion_limit": deps.config.loop.run_recursion_limit},
        context=deps,
        stream_mode="updates",
    ):
        for _node, update in chunk.items():
            state = state.model_copy(update=update)

    episodes = [output.episode_id for output in state.episode_outputs]
    failed = {output.episode_id for output in state.episode_outputs if not output.success}
    absorptions = _absorptions(fake.trace)

    assert len(episodes) == 3, f"本局应派三局，实为 {episodes}"
    assert len(failed) == 1, f"应恰好有一局异常收场，实为 {failed}"
    assert len(absorptions) == len(episodes), "每局恰好吸收一次（钩子与单元合起来）"
    for event in absorptions:
        (episode_id,) = event["refs"]
        expected = "store_catchup" if episode_id in failed else "carried"
        assert event["query"] == f"absorb origin={expected}", (
            f"{episode_id} 的来源应为 {expected}——正常局出现 store_catchup 就是节点边界丢了记忆"
        )

    stored = [
        EpisodeMemory(**item.payload, markdown=item.content)
        for item in read_working_set(fake.memory, {"run_id": "r1"}, run_id="r1")
    ]
    assert state.plan_ctx.working_set == stored

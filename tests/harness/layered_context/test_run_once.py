"""T-ONCE（run 层）：三路装载各只在本 run 首圈发生一次。

与另两层同一条判据：数**调用次数**，并在每一圈把 `plan_ctx.working_set` 与
"当场重新读一次库"的结果逐条对拍（spec I3）。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from _harness_fixtures.harness import build_fake
from langgraph.runtime import Runtime

from pokemon_agent.brain import Goal
from pokemon_agent.harness.memory_reads import read_working_set
from pokemon_agent.harness.run.perceive import perceive
from pokemon_agent.harness.run.run_state import RunState
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolMemorizeRecord,
    FromHarnessToMemoryToolMemorizeReq,
)
from pokemon_agent.schemas.harness.domain import EpisodeOutput, Termination
from pokemon_agent.schemas.memory import EpisodeMemory


class _CountingMemory:
    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self.index_scopes: list[dict[str, str]] = []
        self.expand_ids: list[list[str]] = []
        self.recall_queries: list[str] = []

    def memorize(self, req):
        return self._inner.memorize(req)

    def index(self, req):
        self.index_scopes.append(req.scope)
        return self._inner.index(req)

    def expand(self, req):
        self.expand_ids.append(list(req.ids))
        return self._inner.expand(req)

    def recall(self, req):
        self.recall_queries.append(req.query)
        return self._inner.recall(req)


class _CountingSelector:
    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self.calls = 0

    def select_expansion(self, req):
        self.calls += 1
        return self._inner.select_expansion(req)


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
        termination=Termination.GOAL_DONE if memory else Termination.ERROR,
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


def _state() -> RunState:
    return RunState(
        run_id="r1",
        run_goal=Goal(goal="走完第一个道馆", success_criteria="拿到徽章"),
        goals=[],
        step=0,
        total_acts=0,
    )


def test_run_loaders_run_once_and_the_working_set_matches_a_full_read(tmp_path: Path) -> None:
    fake = build_fake(tmp_path)
    runtime = fake.run_rt
    memory = _CountingMemory(fake.memory)
    selector = _CountingSelector(runtime.selector)
    runtime.memory, runtime.selector = memory, selector
    session = Runtime(context=runtime)

    def advance(state: RunState) -> RunState:
        state = state.model_copy(update=perceive(state, session))
        reread = [
            EpisodeMemory(**item.payload, markdown=item.content)
            for item in read_working_set(fake.memory, {"run_id": "r1"}, run_id="r1")
        ]
        assert state.plan_ctx.working_set == reread, "工作集与全量重读不一致（同序同元素）"
        return state

    # 第 1 圈：三路装载。
    state = advance(_state())
    assert state.plan_ctx.working_loaded
    assert state.plan_ctx.background_loaded
    assert state.plan_ctx.knowledge_loaded
    assert state.plan_ctx.working_set == []

    # 第 2、3 圈：carried 各并入一条（到达序）。
    for number, episode_id in enumerate(("r1-ep1", "r1-ep2"), start=1):
        memory_item = _episode_memory(episode_id)
        _store(fake.memory, memory_item)
        state = advance(
            state.model_copy(
                update={
                    "step": number,
                    "pending_episode": _output(episode_id, memory_item),
                }
            )
        )
    assert [item.episode_id for item in state.plan_ctx.working_set] == ["r1-ep1", "r1-ep2"]

    # 第 4 圈：结算没带记忆 → store_catchup 补读一条（且只补这一条）。
    late = _episode_memory("r1-ep3")
    _store(fake.memory, late)
    state = advance(
        state.model_copy(update={"step": 3, "pending_episode": _output("r1-ep3", None)})
    )
    assert [item.episode_id for item in state.plan_ctx.working_set] == [
        "r1-ep1",
        "r1-ep2",
        "r1-ep3",
    ]

    # 三路装载各只一次：首圈工作集 index、首圈背景 index，外加第 4 圈的那次补读。
    assert memory.index_scopes == [
        {"run_id": "r1"},
        {"campaign_id": state.campaign_id},
        {"run_id": "r1"},
    ]
    assert memory.expand_ids[0] == [] and len(memory.expand_ids) == 2
    assert len(memory.recall_queries) == 1
    assert "目标：走完第一个道馆" in memory.recall_queries[0]
    assert selector.calls == 0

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
from pokemon_agent.harness.run.perceive import perceive
from pokemon_agent.harness.run.run_state import RunState
from pokemon_agent.schemas.harness.domain import EpisodeOutput, Termination
from pokemon_agent.schemas.memory import EpisodeMemory


class _CountingMemory:
    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self.recall_queries: list[str] = []




    def recall(self, req):
        self.recall_queries.append(req.query)
        return self._inner.recall(req)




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
    runtime.memory = memory
    session = Runtime(context=runtime)

    def advance(state: RunState) -> RunState:
        state = state.model_copy(update=perceive(state, session))
        carried = [out.memory for out in state.episode_outputs if out.memory is not None]
        assert state.plan_ctx.working_set == carried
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
        state = advance(
            state.model_copy(
                update={
                    "step": number,
                    "pending_episode": _output(episode_id, memory_item),
                }
            )
        )
    assert [item.episode_id for item in state.plan_ctx.working_set] == ["r1-ep1", "r1-ep2"]

    # 第 4 圈：结算没带记忆 → 只记缺失。
    late = _episode_memory("r1-ep3")
    state = advance(
        state.model_copy(update={"step": 3, "pending_episode": _output("r1-ep3", None)})
    )
    assert [item.episode_id for item in state.plan_ctx.working_set] == [
        "r1-ep1",
        "r1-ep2",
    ]

    # 背景与知识各装载一次。
    assert len(memory.recall_queries) == 1
    assert "目标：走完第一个道馆" in memory.recall_queries[0]

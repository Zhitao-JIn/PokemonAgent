"""T-ONCE（episode 层）：三路装载各只在本局首圈发生一次。

**为什么值得单独钉**：CP3 取消的是"每圈把工作集 / 背景树 / 知识重查一遍"。
守卫写错不会报错——只会让每圈多查几次、结果看起来还对。所以这里数的是
**调用次数**（`index` / `expand` / `recall` / `selector`），并在**每一圈**把
`ep_ctx.working_set` 与"当场重新读一次库"的结果逐条对拍（spec I3：同序同元素）。

另外两件事一起钉住（spec D6）：**场景变了**与**有 task 失败**都不再触发知识重查。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from _harness_fixtures.harness import build_fake
from langgraph.runtime import Runtime

from pokemon_agent.brain import Goal
from pokemon_agent.harness.episode.episode_state import EpisodeContext, EpisodeRunState
from pokemon_agent.harness.episode.perceive import perceive
from pokemon_agent.harness.memory_reads import read_working_set
from pokemon_agent.schemas.harness import (
    FromHarnessToGameToolPerceiveTaskResp,
    FromHarnessToMemoryToolMemorizeRecord,
    FromHarnessToMemoryToolMemorizeReq,
)
from pokemon_agent.schemas.harness.domain import TaskOutput, Termination
from pokemon_agent.schemas.memory import TaskMemory
from pokemon_agent.world import Facts, FrameObservation, TaskScene


class _CountingMemory:
    """记账原样转发，只数三种读口的调用。"""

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


class _ShopGame:
    """把取帧换成商店场景——只用来验证"场景变了也不重查知识"。"""

    def perceive_task(self) -> FromHarnessToGameToolPerceiveTaskResp:
        return FromHarnessToGameToolPerceiveTaskResp(
            observation=FrameObservation(
                step=0,
                facts=Facts(overlay=Facts.Overlay.NONE, screen="shop"),
                scene=TaskScene.SHOP,
            ),
            frame_png="F",
        )


def _task_memory(task_id: str, total_acts: int, termination: str = "goal_done") -> TaskMemory:
    return TaskMemory(
        run_id="r1",
        episode_id="e1",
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


def _output(memory: TaskMemory | None, *, task_id: str, termination: Termination) -> TaskOutput:
    return TaskOutput(
        task_goal_id=f"g-{task_id}",
        task_id=task_id,
        termination=termination,
        steps_used=2,
        memory=memory,
    )


def _store(memory, item: TaskMemory) -> None:
    memory.memorize(
        FromHarnessToMemoryToolMemorizeReq(
            records=[FromHarnessToMemoryToolMemorizeRecord(kind="task", payload=item.model_dump())]
        )
    )


def _state() -> EpisodeRunState:
    return EpisodeRunState(
        run_id="r1",
        run_goal="走完第一个道馆",
        episode_id="e1",
        goal=Goal(goal_id="g1", goal="到达A", success_criteria="在A", max_steps=6),
        ep_ctx=EpisodeContext(),
        step=0,
        total_acts=0,
    )


def test_three_loaders_run_once_and_scene_or_failure_never_requeries(tmp_path: Path) -> None:
    fake = build_fake(tmp_path)
    runtime = fake.run_rt.episode
    memory = _CountingMemory(fake.memory)
    selector = _CountingSelector(runtime.selector)
    runtime.memory, runtime.selector = memory, selector
    session = Runtime(context=runtime)

    def advance(state: EpisodeRunState) -> EpisodeRunState:
        """跑一圈 perceive，并把这一圈的工作集与"当场重读库"对拍。"""
        state = state.model_copy(update=perceive(state, session))
        reread = [
            TaskMemory.model_validate(item.payload)
            for item in read_working_set(fake.memory, {"episode_id": "e1"}, run_id="r1")
        ]
        assert state.ep_ctx.working_set == reread, "工作集与全量重读不一致（同序同元素）"
        return state

    # 第 1 圈：三路装载。
    state = advance(_state())
    assert state.ep_ctx.working_loaded
    assert state.ep_ctx.background_loaded
    assert state.ep_ctx.knowledge_loaded
    assert state.ep_ctx.working_set == []

    # 第 2 圈：carried 并入一条。
    first = _task_memory("t1", 0)
    _store(fake.memory, first)
    state = advance(
        state.model_copy(
            update={
                "step": 1,
                "pending_task": _output(first, task_id="t1", termination=Termination.GOAL_DONE),
            }
        )
    )
    assert [item.task_id for item in state.ep_ctx.working_set] == ["t1"]

    # 第 3 圈：场景变了 —— 知识不重查、读账不再出现。
    runtime.game = _ShopGame()
    second = _task_memory("t2", 4)
    _store(fake.memory, second)
    state = advance(
        state.model_copy(
            update={
                "step": 2,
                "pending_task": _output(second, task_id="t2", termination=Termination.GOAL_DONE),
            }
        )
    )
    assert [item.task_id for item in state.ep_ctx.working_set] == ["t1", "t2"]

    # 第 4 圈：上个 task 失败（结算没带记忆）—— 仍然不重查知识。
    third = _task_memory("t3", 8, termination="error")
    _store(fake.memory, third)
    state = advance(
        state.model_copy(
            update={
                "step": 3,
                "pending_task": _output(None, task_id="t3", termination=Termination.ERROR),
            }
        )
    )
    assert [item.task_id for item in state.ep_ctx.working_set] == ["t1", "t2", "t3"]

    # 三路装载各只发生一次：首圈工作集 index、首圈背景 index、一次 recall。
    # 第三条 index 不是装载——那是第 4 圈 `store_catchup` 按 id 补读（结算没带记忆）。
    assert memory.index_scopes == [
        {"episode_id": "e1"},
        {"run_id": "r1"},
        {"episode_id": "e1"},
    ]
    assert memory.expand_ids[0] == [] and len(memory.expand_ids) == 2
    assert len(memory.recall_queries) == 1, "场景变化与 task 失败都不该重查知识"
    assert "目标：到达A" in memory.recall_queries[0]
    assert selector.calls == 0

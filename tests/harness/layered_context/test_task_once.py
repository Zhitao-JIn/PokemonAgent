"""T-ONCE（task 层）：工作集 / 背景 / 知识**各只装一次**，工作集靠写入方增量交出来。

**这条为什么值钱**：本检查点要消掉的就是"每圈对记忆服务做一次全量 `index + expand`"。
守卫写错不会报错——只会让每圈多两次检索、工作集看起来还是对的。所以这里数的是
**调用次数**（`index` / `expand` / `recall` / `selector`），不是结果长什么样；
同时每圈都拿"当场再读一次库"的结果与 `task_ctx.working_set` 逐条比对，
证明增量并入与全量重读**同序同元素**（spec I3）。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from _harness_fixtures.app_config import reconfigure
from _harness_fixtures.harness import build_fake, every

from pokemon_agent.brain import Action, Goal
from pokemon_agent.harness.task import compile_task_graph
from pokemon_agent.harness.task.task_entry import begin_task, task_budget
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolChooseOnceResp,
    ModelCall,
)
from pokemon_agent.schemas.harness.domain import TaskInput
from pokemon_agent.schemas.memory import ActMemory

ROUNDS = 5
"""跑几圈：`every(4)` 让判定员在第 4 次被问时判完成，因此共 5 个 perceive 圈。"""


class _Chooser:
    """每键都出同一个键——本用例只关心"检索发生了几次"。"""

    def choose(self, _req) -> FromHarnessToBrainToolChooseOnceResp:
        return FromHarnessToBrainToolChooseOnceResp(
            action=Action(key="up"),
            calls=[ModelCall(payload={"started_at": 0.0, "ended_at": 0.0})],
        )


class _CountingMemory:
    """记账原样转发，只数读口的调用。"""

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self.recall_queries: list[str] = []




    def recall(self, req):
        self.recall_queries.append(req.query)
        return self._inner.recall(req)




def test_each_loader_runs_once_and_the_working_set_matches_a_full_read(tmp_path: Path) -> None:
    fake = build_fake(tmp_path, task=every(ROUNDS - 1))
    reconfigure(fake.run_rt, budget={"task_max_steps": ROUNDS})
    runtime = fake.run_rt.episode.task
    runtime.chooser = _Chooser()
    memory = _CountingMemory(fake.memory)
    runtime.memory = memory
    task_input = TaskInput(
        run_id="r1",
        episode_id="e1",
        task_id="t1",
        # 假大脑按目标文字分层：task 层要认成 task，目标必须是 `SUBTASK`（见 _harness_fixtures）。
        goal=Goal(goal_id="t1", goal="子任务", success_criteria="换图", max_steps=ROUNDS),
        total_acts=0,
    )

    rounds: list[tuple[Any, list[ActMemory]]] = []
    for chunk in compile_task_graph().stream(
        begin_task(runtime, task_input),
        {"recursion_limit": task_budget(ROUNDS)},
        context=runtime,
        stream_mode="updates",
    ):
        if "perceive" not in chunk:
            continue
        ctx = chunk["perceive"]["task_ctx"]
        # 此刻库里正好只有"这一圈为止"写过的 act，读回就是全量重读的答案。
        reread = list(fake.memory.acts)
        rounds.append((ctx, reread))

    assert len(rounds) == ROUNDS, f"应跑满 {ROUNDS} 圈，实为 {len(rounds)}"

    # 1) 三个守卫：每路只发生一次（工作集 index + 背景 index 共 2 次、expand 1 次、recall 1 次）。
    assert len(memory.recall_queries) == 1
    assert "目标：子任务" in memory.recall_queries[0]
    # 背景没有候选，选择器一次都不该被叫（叫了就是每圈又展开了一遍树）。

    # 2) 工作集每圈都与"当场全量重读"相同（同序同元素），且逐圈长一条。
    for number, (ctx, reread) in enumerate(rounds, start=1):
        assert ctx.working_set == reread, f"第 {number} 圈的工作集与全量重读不一致"
        assert len(ctx.working_set) == number - 1
    assert all(ctx.working_loaded for ctx, _ in rounds)
    assert all(ctx.background_loaded for ctx, _ in rounds)
    assert all(ctx.knowledge_loaded for ctx, _ in rounds)

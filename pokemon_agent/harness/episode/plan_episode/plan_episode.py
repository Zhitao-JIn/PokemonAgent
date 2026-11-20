"""L1 原子采纳任务表规划；已有待办仍可修订，无待办交 judge。

`loop.eval_freeze_episode_plan` 打开时整段拆解退场（`_frozen`）：不调 decomposer、
不写拆解账、不占拆解轮数，只按 `begin_episode` 装好的表逐条派发；任一条判负抛出
`EVAL_FROZEN_ITEM_FAILED`，表跑光则以 `DECOMPOSITIONS_EXHAUSTED` 异常结束。
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime
from pydantic import BaseModel

from pokemon_agent.brain import Goal
from pokemon_agent.brain.interface import Decomposition
from pokemon_agent.errors import BudgetExhausted, MaxRetriesExceeded
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolDecomposeReq,
    FromHarnessToBrainToolDecomposeResp,
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendCallExhaustedReq,
    FromHarnessToTraceToolAppendCallReq,
    FromHarnessToTraceToolAppendDecomposeVerdictReq,
)
from pokemon_agent.schemas.harness.communication.FromHarnessToTraceToolAppendNoteReadReq import (
    FromHarnessToTraceToolAppendNoteReadReq,
)
from pokemon_agent.schemas.harness.domain import EntryStatus, PlanEntry, Termination

from ...budget_nodes import stopped_updates
from ...planning import apply_planning
from ...planning_budgets import episode_budgets, shared_budgets
from ..episode_runtime import EpisodeRuntime
from ..episode_state import EpisodeRunState, current_goal, current_knowledge


class Elicited(BaseModel):
    """一次逻辑拆解的结果与已用轮数；内部模型重试不增加轮数。"""

    response: FromHarnessToBrainToolDecomposeResp | None = None
    note: str
    used: int
    termination: Termination | None = None


def plan_episode(state: EpisodeRunState, runtime: Runtime[EpisodeRuntime]) -> dict[str, Any]:
    """消费本次完整请求并返回结果；失败保留调用账，输入不被修改。"""
    deps = runtime.context
    if deps.config.loop.eval_freeze_episode_plan:
        return _frozen(state, deps)
    meta = {
        "source": "plan_episode",
        "episode_id": state.episode_id,
        "task_id": "",
        "step": state.step + 1,  # 账面步号 = 圈号（0928 定稿）
    }

    # 步骤 1：要一版；请求失败沿异常路径交给上层收尾。
    result = _elicit(deps, state, meta)
    if result.termination is not None:
        return {
            **stopped_updates(state, deps, "episode", "plan_episode", result.termination),
            "decompositions_used": result.used,
        }
    resp, note = result.response, result.note
    assert resp is not None

    return _adopt(deps, state, meta, resp.decomposition, result.used, note)


def _frozen(state: EpisodeRunState, deps: EpisodeRuntime) -> dict[str, Any]:
    """冻结的任务表：只按表序派发，不调 decomposer、不写拆解账、不占拆解轮数。

    前置条件：任务表非空（`begin_episode` 在开关打开时已断言）。
    后置条件：只可能是两种结果之一——任一条判负时抛机械终止异常，或"有 PENDING，交给 `act`"；
    耗尽类终止也会抛异常进入上层 summary。本函数从不改表，冻结层没有修订、重开与重试。
    """
    assert state.tasks, "eval_freeze_episode_plan needs a non-empty task table"
    if any(_is_judged_failed(entry) for entry in state.tasks):
        return stopped_updates(
            state, deps, "episode", "plan_episode", Termination.EVAL_FROZEN_ITEM_FAILED
        )
    if not any(entry.status is EntryStatus.PENDING for entry in state.tasks):
        return stopped_updates(
            state, deps, "episode", "plan_episode", Termination.DECOMPOSITIONS_EXHAUSTED
        )
    return {"judge_trigger": "normal"}


def _is_judged_failed(entry: PlanEntry) -> bool:
    """这一条是不是已经判负（冻结表里出现即为样本失败）。"""
    return entry.status in (EntryStatus.FAILED, EntryStatus.ABANDONED)


def _adopt(
    deps: EpisodeRuntime,
    state: EpisodeRunState,
    meta: dict[str, object],
    proposal: Decomposition,
    used: int,
    note: str,
) -> dict[str, Any]:
    """整版采纳后分配逻辑身份，记录修订与最终顺序。"""
    # 步骤 2：编 task_id 与版次，记结论，追加进表。
    tasks = _to_tasks(proposal, state.goal.goal_id, len(state.tasks))
    version = max((entry.round for entry in state.tasks), default=0) + 1
    entries = [PlanEntry(goal=goal, round=version) for goal in tasks]
    table, order = apply_planning(state.tasks, entries, proposal, state.execution_order)
    deps.trace.append(
        FromHarnessToTraceToolAppendDecomposeVerdictReq(
            kind=TraceKind.DECOMPOSE_VERDICT,
            meta=meta,
            tasks=tasks,
            planning=proposal,
            planning_round=used,
            execution_order=order,
            why=proposal.why,
            human_note=note,
        )
    )
    return {
        "tasks": table,
        "execution_order": order,
        "latest_planning": proposal,
        "judge_trigger": "no_pending" if not order else "normal",
        "decompositions_used": used,
    }


def _read_note(deps: EpisodeRuntime, state: EpisodeRunState, meta: dict[str, object]) -> str:
    """Read once and record a visible note before it enters the request."""
    note = deps.note_view.read("episode", state.run_id, state.episode_id)
    if note is None:
        return ""
    deps.trace.append(
        FromHarnessToTraceToolAppendNoteReadReq(
            kind=TraceKind.NOTE_READ,
            meta=meta,
            note_id=note.note_id,
            scope=note.scope,
            layer="episode",
        )
    )
    return note.text


def _elicit(deps: EpisodeRuntime, state: EpisodeRunState, meta: dict[str, object]) -> Elicited:
    """Ask for one decomposition if there is a planning round left."""
    used = state.decompositions_used + 1
    if used > deps.config.budget.episode_max_tasks:
        return Elicited(note="", used=used - 1, termination=Termination.DECOMPOSITIONS_EXHAUSTED)
    note = _read_note(deps, state, meta)
    req = _request(deps, state, note)
    return Elicited(response=_ask(deps, meta, req), note=note, used=used)


def _request(
    deps: EpisodeRuntime, state: EpisodeRunState, note: str
) -> FromHarnessToBrainToolDecomposeReq:
    """只装本轮素材；校验后绑定 state 的详情原列表，与判定共享只读输入。"""
    req = FromHarnessToBrainToolDecomposeReq(
        budget_context=episode_budgets(
            deps.config.budget,
            advice=state.goal.max_steps,
            tasks=state.step,
        )
        + shared_budgets(
            deps.config.budget,
            action_limit=state.actions_budget,
            actions=state.total_acts,
            remaining_s=state.remaining_s,
        ),
        remaining_planning_rounds=deps.config.budget.episode_max_tasks - state.decompositions_used,
        execution_order=state.execution_order,
        goal=current_goal(state),
        observation=state.ep_ctx.observation,
        task_memories=state.ep_ctx.working_set,
        task_table=state.tasks,
        episode_background=state.ep_ctx.background,
        knowledge=current_knowledge(state),
        max_tasks=min(
            deps.config.loop.episode_max_tasks_per_plan,
            deps.config.budget.episode_max_tasks - state.step,
        ),
        last_judge=state.last_judge,
        human_note=note,
    )
    req.task_memories = state.ep_ctx.working_set
    return req


def _ask(
    deps: EpisodeRuntime, meta: dict[str, object], req: FromHarnessToBrainToolDecomposeReq
) -> FromHarnessToBrainToolDecomposeResp:
    """问一次 decomposer 并记 `decompose_call`；耗尽时记整条账 + `call_exhausted` 后上抛。"""
    try:
        resp = deps.decomposer.decompose(req)
    except BudgetExhausted as exc:
        if exc.calls:
            deps.trace.append(
                FromHarnessToTraceToolAppendCallReq(
                    kind=TraceKind.DECOMPOSE_CALL,
                    meta=meta,
                    calls=list(exc.calls),
                )
            )
        raise
    except MaxRetriesExceeded as exc:
        deps.trace.append(
            FromHarnessToTraceToolAppendCallReq(
                kind=TraceKind.DECOMPOSE_CALL, meta=meta, calls=list(exc.calls)
            )
        )
        deps.trace.append(
            FromHarnessToTraceToolAppendCallExhaustedReq(
                kind=TraceKind.CALL_EXHAUSTED, meta=meta, link="decompose"
            )
        )
        raise
    deps.trace.append(
        FromHarnessToTraceToolAppendCallReq(
            kind=TraceKind.DECOMPOSE_CALL, meta=meta, calls=resp.calls
        )
    )
    return resp


def _to_tasks(decomposition: Decomposition, goal_id: str, existing: int) -> list[Goal]:
    """模型方言 → `Task`：身份按 `{goal_id}-t{n}` 编，`n` 接着表里已有的条数往下数。"""
    return [
        Goal(
            goal_id=f"{goal_id}-t{existing + offset + 1}",
            goal=planned.goal,
            success_criteria=planned.success_criteria,
            max_steps=planned.max_steps,
        )
        for offset, planned in enumerate(decomposition.tasks)
    ]


__all__ = ["plan_episode"]

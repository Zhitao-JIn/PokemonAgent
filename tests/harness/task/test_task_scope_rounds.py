"""真实 task 图中，按键与脚本一轮都只留一条 ActMemory。"""

from pathlib import Path

import pytest
from _harness_fixtures.app_config import reconfigure
from _harness_fixtures.harness import build_fake

from pokemon_agent.brain import Action, Goal, ScriptCall
from pokemon_agent.harness.task import compile_task_graph
from pokemon_agent.harness.task.task_entry import run_task
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolChooseOnceReq,
    FromHarnessToBrainToolChooseOnceResp,
    FromHarnessToGameToolExecuteReq,
    FromHarnessToGameToolExecuteResp,
    FromHarnessToGameToolGetActionSpaceReq,
    FromHarnessToGameToolGetActionSpaceResp,
    ModelCall,
)
from pokemon_agent.schemas.harness.domain import TaskInput, Termination
from pokemon_agent.world import ActionEntry, ActionSpace


class _Chooser:
    def __init__(self, action: Action) -> None:
        self.action = action

    def choose(
        self, req: FromHarnessToBrainToolChooseOnceReq
    ) -> FromHarnessToBrainToolChooseOnceResp:
        return FromHarnessToBrainToolChooseOnceResp(
            action=self.action, calls=[ModelCall(payload={"started_at": 0.0, "ended_at": 0.0})]
        )


@pytest.mark.parametrize("script", [False, True])
def test_one_round_produces_one_act_memory_even_for_scripts(tmp_path: Path, script: bool) -> None:
    fake = build_fake(tmp_path)
    reconfigure(fake.run_rt, budget={"task_max_steps": 1})
    runtime = fake.run_rt.episode.task
    summary_requests = []
    original_summarize = runtime.task_summarizer.summarize_task

    def record_summary(req):
        summary_requests.append(req)
        return original_summarize(req)

    runtime.task_summarizer.summarize_task = record_summary
    action = Action(script=ScriptCall(name="advance_dialog")) if script else Action(key="up")
    runtime.chooser = _Chooser(action)

    def space(
        req: FromHarnessToGameToolGetActionSpaceReq,
    ) -> FromHarnessToGameToolGetActionSpaceResp:
        return FromHarnessToGameToolGetActionSpaceResp(
            action_space=ActionSpace(
                names=["up"], entries=[ActionEntry(kind="script", name="advance_dialog")]
            )
        )

    def execute(req: FromHarnessToGameToolExecuteReq) -> FromHarnessToGameToolExecuteResp:
        return FromHarnessToGameToolExecuteResp(
            settled=None if req.action.script else True,
            report={
                "content": [{"type": "text", "text": "script complete"}],
                "isError": False,
                "structuredContent": {
                    "ok": True,
                    "code": "ok",
                    "data": {
                        "ok": True,
                        "code": "ok",
                        "presses": 5,
                        "calls": [],
                        "observations": [],
                    },
                    "error": None,
                },
            }
            if req.action.script
            else None,
        )

    runtime.game.get_action_space = space
    runtime.game.execute = execute
    task_input = TaskInput(
        task_id=(Goal(goal_id="t1", goal="子任务", success_criteria="c", max_steps=1)).goal_id,
        run_id="r1",
        episode_id="e1",
        total_acts=0,
        goal=Goal(goal_id="t1", goal="子任务", success_criteria="c", max_steps=1),
    )
    output = run_task(runtime, compile_task_graph(), task_input=task_input)
    writes = [event for event in fake.trace.read_events({}) if event.kind == "write_act_memory"]

    assert len(fake.memory.acts) == len(writes) == 1
    assert fake.memory.acts[0].task_id == "t1"
    assert fake.memory.acts[0].before_frame and fake.memory.acts[0].after_frame
    assert len(fake.memory.tasks) == 1
    assert fake.memory.tasks[0].summary_source == "llm"
    assert fake.memory.tasks[0].termination == Termination.ERROR.value
    assert not any(event.kind == "task_summary_fallback" for event in fake.trace.read_events({}))
    if script:
        assert "script:advance_dialog" in fake.memory.acts[0].action
        assert fake.memory.acts[0].outcome is not None
        assert fake.memory.acts[0].outcome.content == [{"type": "text", "text": "script complete"}]
    assert output.termination is Termination.ERROR
    assert output.steps_used == 1
    assert len(summary_requests) == 1
    assert summary_requests[0].termination is Termination.ERROR
    assert "BudgetExhausted" not in summary_requests[0].judge_reason
    assert any(
        "BudgetExhausted" in event.content
        for event in fake.trace.read_events({})
        if event.kind == "task_error"
    )

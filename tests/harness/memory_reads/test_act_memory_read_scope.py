"""ActMemory 工作集只读本 task，并同步缩小读账 refs。"""

from types import SimpleNamespace

from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY
from langgraph.runtime import Runtime

from pokemon_agent.brain import Goal
from pokemon_agent.harness.task.perceive.retrieve_act_memories import read_task_working_set
from pokemon_agent.harness.task.task_state import TaskState
from pokemon_agent.prompt import PromptGateway
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolExpandResp,
    FromHarnessToMemoryToolRecallItem,
)
from pokemon_agent.schemas.memory import ActMemory


def test_act_memory_read_uses_task_scope_and_task_scoped_refs() -> None:
    observation = ActMemory.Observation(facts={"overlay": "none"}, step=1, scene="")
    memory = ActMemory(
        before=observation,
        after=observation,
        action="up",
        step=1,
        run_id="r1",
        episode_id="e1",
        task_id="t1",
        observations=[],
        outcome=None,
        task_goal_id="",
        before_frame=None,
        after_frame=None,
    )

    class Memory:
        def index(self, req):
            assert req.scope == {"task_id": "t1"}
            return SimpleNamespace(rows=[SimpleNamespace(id="act-1", run_id="r1")])

        def expand(self, _req):
            return FromHarnessToMemoryToolExpandResp(
                items=[
                    FromHarnessToMemoryToolRecallItem(
                        kind="act",
                        uuid="act-1",
                        content="up",
                        payload=memory.model_dump(),
                    )
                ],
                missing=[],
            )

    class Trace:
        def __init__(self) -> None:
            self.events = []

        def append(self, req):
            self.events.append(req)

    trace = Trace()
    state = TaskState(
        run_id="r1",
        episode_id="e1",
        task_id="t1",
        goal=Goal(goal_id="t1", goal="g", success_criteria="c", max_steps=2),
        total_acts=0,
    )

    result = read_task_working_set(
        state,
        Runtime(
            context=SimpleNamespace(
                prompt_renderer=PromptGateway(DEFAULT_PROMPT_REGISTRY), memory=Memory(), trace=trace
            )
        ),
    )

    assert result["task_ctx"].working_set == [memory]
    assert trace.events[0].query == "task_id=t1"
    assert trace.events[0].refs == ["(e1, 1)"]

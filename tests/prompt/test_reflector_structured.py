"""无模型和网关依赖的记忆组装，保留快照及全部来源字段。"""

import json
from pathlib import Path

import pytest

from pokemon_agent.brain import Action, ActionSegment, Brain, BrainPort
from pokemon_agent.direct.brain_tool import Reflector
from pokemon_agent.schemas.harness import FromHarnessToBrainToolReflectReq
from pokemon_agent.schemas.memory import SNAPSHOT_BLIND, ActMemory
from pokemon_agent.world import FrameObservation

CASES = sorted((Path(__file__).parent / "golden/decide_action").glob("*.req.json"))


@pytest.mark.parametrize("path", CASES, ids=lambda path: path.stem)
def test_reflector_preserves_the_full_record_without_a_brain(path: Path) -> None:
    observation = FrameObservation.model_validate(json.loads(path.read_bytes())["request"]["obs"])
    observation.facts.knowledge = "检索知识"
    after = observation.model_copy(update={"step": observation.step + 1})
    req = FromHarnessToBrainToolReflectReq(
        before=observation,
        after=after,
        action=Action(sequence=[ActionSegment(name="up")]),
        episode_id="ep",
        step=7,
        run_id="run",
        task_id="task",
        task_goal_id="task-goal",
        before_frame="data:image/png;base64,YmVmb3Jl",
        after_frame="data:image/png;base64,YWZ0ZXI=",
        outcome={
            "content": [{"type": "text", "text": "原样结果"}],
            "isError": False,
            "structuredContent": {"code": "ok", "ok": True, "summary": "原样结果"},
        },
    )
    original = req.model_dump_json()
    expected_snapshots = []
    for obs in (observation, after):
        raw = obs.model_dump(mode="json")
        raw["facts"] = {
            key: value for key, value in raw["facts"].items() if key not in SNAPSHOT_BLIND
        }
        expected_snapshots.append(ActMemory.Observation.model_validate(raw).model_dump(mode="json"))
    reflector = Reflector()

    result = reflector.reflect(req).entry.model_dump(mode="json")
    for name, expected in zip(("before", "after"), expected_snapshots, strict=True):
        result[name].pop("facing_object")
        expected.pop("facing_object")

    assert result == {
        "before": expected_snapshots[0],
        "after": expected_snapshots[1],
        "action": "up",
        "outcome": {
            "content": [{"type": "text", "text": "原样结果"}],
            "isError": False,
            "structuredContent": {"code": "ok", "ok": True, "summary": "原样结果"},
        },
        "observations": [],
        "step": 7,
        "episode_id": "ep",
        "task_id": "task",
        "task_goal_id": "task-goal",
        "run_id": "run",
        "before_frame": "data:image/png;base64,YmVmb3Jl",
        "after_frame": "data:image/png;base64,YWZ0ZXI=",
    }
    assert req.model_dump_json() == original
    assert vars(reflector) == {}
    assert not hasattr(Brain, "reflect")
    assert not hasattr(BrainPort, "reflect")

"""结构化脚本结局驱动停摆签名。"""

from pokemon_agent.brain import Action, ActionSegment, ScriptCall
from pokemon_agent.harness.task.perceive.detect_stall import compute_stall
from pokemon_agent.schemas.memory import ActMemory
from pokemon_agent.world import Facts, FrameObservation, TaskScene


def test_failed_scripts_with_the_same_code_keep_the_same_signature() -> None:
    obs = FrameObservation(step=0, scene=TaskScene.WALK)
    first = Action(script=ScriptCall(name="walk_to", args={"x": 1, "y": 2}))
    second = Action(script=ScriptCall(name="walk_to", args={"x": 4, "y": 5}))
    failed = ActMemory.CallToolResult(
        content=[],
        structured_content={
            "ok": False,
            "code": "blocked",
            "data": {"ok": False, "code": "blocked"},
        },
    )

    key, count = compute_stall(obs, first, None, 0, failed)
    next_key, next_count = compute_stall(obs, second, key, count, failed)

    assert next_key == key and next_count == 2


def test_successful_scripts_with_different_summaries_have_different_signatures() -> None:
    obs = FrameObservation(step=0, scene=TaskScene.WALK)
    action = Action(script=ScriptCall(name="walk_to", args={"x": 1, "y": 2}))
    first = ActMemory.CallToolResult(
        content=[],
        structured_content={
            "ok": True,
            "code": "ok",
            "data": {"ok": True, "code": "ok", "summary": "HP 20"},
        },
    )
    second = ActMemory.CallToolResult(
        content=[],
        structured_content={
            "ok": True,
            "code": "ok",
            "data": {"ok": True, "code": "ok", "summary": "HP 10"},
        },
    )

    key, count = compute_stall(obs, action, None, 0, first)
    next_key, next_count = compute_stall(obs, action, key, count, second)
    same_key, same_count = compute_stall(obs, action, next_key, next_count, second)

    assert next_key != key and next_count == 1
    assert same_key == next_key and same_count == 2


def test_task_scene_changes_reset_the_stall_count() -> None:
    action = Action(sequence=[ActionSegment(name="a")])
    walk = FrameObservation(step=0, scene=TaskScene.WALK, facts=Facts(overlay=Facts.Overlay.NONE))
    shop = FrameObservation(step=1, scene=TaskScene.SHOP, facts=Facts(overlay=Facts.Overlay.NONE))

    key, count = compute_stall(walk, action, None, 0)
    next_key, next_count = compute_stall(shop, action, key, count)

    assert next_key != key
    assert next_count == 1

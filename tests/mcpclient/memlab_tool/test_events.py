"""ActMemory ↔ 模块事件：坐标、去图、往返与紧凑文本的用法示范。"""

from __future__ import annotations

import pytest

from pokemon_agent.mcpclient.memlab_events import (
    ScopeValueInvalid,
    act_text,
    act_to_event,
    event_to_act,
    scope_path,
    scope_values,
)
from pokemon_agent.schemas.memory import ActMemory

FRAME = "data:image/png;base64,AAAA"
WHEN = "2026-11-23T10:00:00+00:00"


def _observation(
    step: int, *, map_id: int, x: int, dialog: str, money: int
) -> ActMemory.Observation:
    return ActMemory.Observation.model_validate(
        {
            "step": step,
            "place": {"map_id": map_id, "x": x, "y": 2},
            "scene": "overworld",
            "facts": {
                "facing": "up",
                "overlay": "dialog" if dialog else "none",
                "dialog_text": dialog,
                "options": ["是", "否"] if dialog else [],
                "screen": "SCREEN-TEXT-MUST-NOT-LEAK",
            },
            "ram": {"in_battle": False, "money": money, "bag": [], "party": []},
        }
    )


def _act(step: int = 4, task_id: str = "r1-ep1-task1") -> ActMemory:
    return ActMemory(
        before=_observation(step, map_id=0, x=5, dialog="欢迎光临\n要买东西吗？", money=3000),
        action="a",
        after=_observation(step + 1, map_id=37, x=1, dialog="", money=2800),
        observations=[],
        outcome=None,
        step=step,
        episode_id="r1-ep1",
        task_id=task_id,
        task_goal_id="tg1",
        run_id="r1",
        before_frame=FRAME,
        after_frame=FRAME,
    )


def test_act_event_sits_in_its_task_leaf_with_step_as_seq() -> None:
    act = _act(step=4)

    event = act_to_event(act, "default", WHEN)

    assert event.id == "act:r1:r1-ep1:4"
    assert event.scope == "campaign/default/run/r1/episode/r1-ep1/task/r1-ep1-task1"
    assert (event.seq, event.kind, event.occurred_at) == (4, "act", WHEN)


def test_act_event_payload_drops_both_frames() -> None:
    event = act_to_event(_act(), "default", WHEN)

    assert "before_frame" not in event.payload
    assert "after_frame" not in event.payload
    assert FRAME not in event.model_dump_json()


@pytest.mark.parametrize("step", [0, 1, 7, 42, 1000])
def test_event_to_act_restores_everything_but_frames(step: int) -> None:
    act = _act(step=step)

    back = event_to_act(act_to_event(act, "default", WHEN))

    assert back == act.model_copy(update={"before_frame": None, "after_frame": None})


def test_act_text_is_compact_and_lists_changes_without_screen_text() -> None:
    text = act_text(_act())

    assert text.splitlines()[0] == "动作：a"
    assert "地点：map 0 (5,2) → map 37 (1,2)" in text
    assert "对话：欢迎光临 / 要买东西吗？" in text
    assert "变化：0 → 37" in text
    assert "变化：3000 → 2800" in text
    assert "SCREEN-TEXT-MUST-NOT-LEAK" not in text


def test_scope_path_and_scope_values_invert_each_other() -> None:
    scope = scope_path("default", "r1", "r1-ep1")

    assert scope == "campaign/default/run/r1/episode/r1-ep1"
    assert scope_values(scope) == ["default", "r1", "r1-ep1"]


@pytest.mark.parametrize("bad", ["a/b", "has space", ""])
def test_scope_path_rejects_values_with_slash_space_or_empty(bad: str) -> None:
    with pytest.raises(ScopeValueInvalid):
        scope_path("default", bad)


def test_scope_values_rejects_paths_off_the_declared_levels() -> None:
    with pytest.raises(ScopeValueInvalid):
        scope_values("run/r1/campaign/default")

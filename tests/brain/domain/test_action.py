"""`Action` 的单键 / 脚本形状约束与 `describe()` 输出。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from pokemon_agent.brain.interface.domain import Action, ScriptCall


def test_a_key_action_has_no_script() -> None:
    action = Action(key="up")

    assert action.script is None


def test_a_script_action_has_no_key() -> None:
    action = Action(script=ScriptCall(name="walk_to", args={"x": 5, "y": 2}))

    assert action.key is None


def test_an_action_with_neither_a_key_nor_a_script_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Action()


def test_an_action_with_both_a_key_and_a_script_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Action(key="up", script=ScriptCall(name="wait"))


def test_a_key_action_rejects_an_empty_key() -> None:
    with pytest.raises(ValidationError):
        Action(key="")


def test_a_key_action_describes_the_key_without_a_suffix() -> None:
    action = Action(key="up")

    assert action.describe() == "up"


def test_a_script_describes_its_arguments() -> None:
    action = Action(script=ScriptCall(name="walk_to", args={"x": 5, "y": 2}))

    assert action.describe() == "script:walk_to(x=5, y=2)"


def test_a_script_without_arguments_describes_empty_parentheses() -> None:
    action = Action(script=ScriptCall(name="wait"))

    assert action.describe() == "script:wait()"


def test_the_old_sequence_action_shape_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Action.model_validate({"sequence": [{"name": "up", "times": 1}]})


def test_an_empty_action_is_rejected_even_under_python_o() -> None:
    """两形状都空时由模型校验报错，优化模式下也生效。"""

    with pytest.raises(ValidationError):
        Action()

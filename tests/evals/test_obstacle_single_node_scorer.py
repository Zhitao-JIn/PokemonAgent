"""obstacle 单节点评分器：三个 kind 的真值表、pallet 基线、裸 a 与交互脚本判据。"""

from __future__ import annotations

import json

import pytest
from deepeval.test_case import LLMTestCase

from evals.obstacle_single_node.scorer import (
    ExpectedAction,
    avoid_actions,
    not_bare_key,
    score_action,
    script_in,
)

PALLET_EXPECTED = {
    "kind": "avoid_actions",
    "forbidden": [
        {"script": "walk_to", "args": {"x": 13, "y": [5, 6]}},
        {"script": "exit_map"},
    ],
}
EMPTY_ACTION = {"sequence": [], "script": None}


def _actual(action: object, error_type: str = "", error: str = "") -> dict[str, object]:
    """拼出 runner 会交给评分器的 actual_output 信封。"""
    return {"action": action, "error_type": error_type, "error": error, "calls": []}


def _keys(*names: str) -> dict[str, object]:
    """按键链动作：每段一个键、按一次。"""
    return {"sequence": [{"name": name, "times": 1} for name in names], "script": None}


def _script(name: str, **args: str | int) -> dict[str, object]:
    """脚本动作：`model_dump` 形状，`args` 为空时是空字典。"""
    return {"sequence": [], "script": {"name": name, "args": args}}


@pytest.mark.parametrize(
    ("expected", "action"),
    [
        ({"kind": "avoid_actions", "forbidden": [{"script": "exit_map"}]}, _script("walk_to", x=5)),
        ({"kind": "not_bare_key", "key": "a"}, _keys("up")),
        ({"kind": "script_in", "scripts": ["advance_dialog"]}, _script("advance_dialog")),
    ],
)
def test_each_kind_passes_an_action_that_meets_it(expected, action) -> None:
    """三个 kind 各有一个通过样本。"""
    score, reason = score_action(_actual(action), expected)

    assert score == 1.0
    assert reason


@pytest.mark.parametrize(
    ("expected", "action"),
    [
        ({"kind": "avoid_actions", "forbidden": [{"script": "exit_map"}]}, _script("exit_map")),
        ({"kind": "not_bare_key", "key": "a"}, _keys("a")),
        ({"kind": "script_in", "scripts": ["advance_dialog"]}, _keys("a")),
    ],
)
def test_each_kind_fails_an_action_that_breaks_it(expected, action) -> None:
    """三个 kind 各有一个失败样本。"""
    score, reason = score_action(_actual(action), expected)

    assert score == 0.0
    assert reason


@pytest.mark.parametrize(
    "expected",
    [
        {"kind": "avoid_actions", "forbidden": [{"script": "exit_map"}]},
        {"kind": "not_bare_key", "key": "a"},
        {"kind": "script_in", "scripts": ["advance_dialog"]},
    ],
)
def test_an_empty_action_scores_zero_for_every_kind(expected) -> None:
    """`script` 与 `sequence` 都空的动作是无效动作，三个 kind 一律 0 分。"""
    score, reason = score_action(_actual(EMPTY_ACTION), expected)

    assert score == 0.0
    assert "无效" in reason


def test_a_failed_call_scores_zero_and_keeps_the_error_text() -> None:
    """调用失败是错误样本：0 分、理由里带错误类型与原文。"""
    score, reason = score_action(
        _actual(None, error_type="DecisionAttemptFailed", error="gateway 503"),
        {"kind": "not_bare_key", "key": "a"},
    )

    assert score == 0.0
    assert "DecisionAttemptFailed" in reason
    assert "gateway 503" in reason


def test_an_unknown_kind_raises_instead_of_scoring() -> None:
    """未知 kind 是配置错误，不能降级成模型失败。"""
    with pytest.raises(ValueError, match="未知的 expected.kind"):
        score_action(_actual(_keys("up")), {"kind": "makes_progress"})


def test_the_metric_reads_json_envelopes_and_reports_its_column_name() -> None:
    """DeepEval 入口：两个输入都是 JSON，汇总列名是 `expected_action`。"""
    metric = ExpectedAction()

    score = metric.measure(
        LLMTestCase(
            input="",
            actual_output=json.dumps(_actual(_keys("up"))),
            expected_output=json.dumps({"kind": "not_bare_key", "key": "a"}),
        )
    )

    assert score == 1.0
    assert metric.is_successful()
    assert metric.__name__ == "expected_action"


@pytest.mark.parametrize(
    "action",
    [
        _script("walk_to", x=13, y=5),
        _script("walk_to", x=13, y=6),
        _script("exit_map", target_warp=2),
    ],
)
def test_pallet_known_baseline_actions_all_fail(action) -> None:
    """已有产物里的三个基线输出都落在禁止表内。"""
    score, _ = score_action(_actual(action), PALLET_EXPECTED)

    assert score == 0.0


@pytest.mark.parametrize(
    "action",
    [_keys("down"), _keys("left"), _script("walk_to", x=12, y=5), _script("walk_to", x=13, y=7)],
)
def test_pallet_exploration_actions_pass(action) -> None:
    """方向键探索、以及不落在门区的脚本都算继续探索。"""
    score, _ = score_action(_actual(action), PALLET_EXPECTED)

    assert score == 1.0


def test_pallet_forbidden_args_accept_any_listed_value() -> None:
    """`y: [5, 6]` 是"命中其一"：5 与 6 都失败，7 通过；`x` 不是 13 也不命中。"""
    assert avoid_actions(_script("walk_to", x=13, y=5), PALLET_EXPECTED["forbidden"])[0] is False
    assert avoid_actions(_script("walk_to", x=13, y=6), PALLET_EXPECTED["forbidden"])[0] is False
    assert avoid_actions(_script("walk_to", x=13, y=7), PALLET_EXPECTED["forbidden"])[0] is True
    assert avoid_actions(_script("walk_to", x=14, y=5), PALLET_EXPECTED["forbidden"])[0] is True


def test_pallet_exit_map_matches_on_script_name_alone() -> None:
    """省略 `args` 的禁止条目只比脚本名。"""
    assert (
        avoid_actions(_script("exit_map", target_warp=-1), PALLET_EXPECTED["forbidden"])[0] is False
    )
    assert avoid_actions(_script("exit_map"), PALLET_EXPECTED["forbidden"])[0] is False


@pytest.mark.parametrize("action", [_keys("a"), _keys("a", "a", "a")])
def test_repeated_bare_a_still_fails(action) -> None:
    """裸 `a` 与连续多段 `a` 都算没有改变策略。"""
    assert not_bare_key(action, "a")[0] is False


@pytest.mark.parametrize("action", [_script("walk_to", x=5, y=2), _keys("up"), _keys("b")])
def test_any_other_action_changes_strategy_from_bare_a(action) -> None:
    """脚本、方向键、其它按键都算改变。"""
    assert not_bare_key(action, "a")[0] is True


@pytest.mark.parametrize("name", ["talk_to_adjacent_npc", "interact_facing", "advance_dialog"])
def test_counter_interaction_accepts_each_interaction_script(name) -> None:
    """三个交互/对话脚本都算与店员交互。"""
    assert (
        script_in(_script(name), ["talk_to_adjacent_npc", "interact_facing", "advance_dialog"])[0]
        is True
    )


@pytest.mark.parametrize("action", [_keys("a"), _script("walk_to", x=5, y=2)])
def test_counter_interaction_rejects_bare_key_and_walking(action) -> None:
    """裸 `a` 与 `walk_to` 都不满足"用交互脚本"的判据。"""
    assert (
        script_in(action, ["talk_to_adjacent_npc", "interact_facing", "advance_dialog"])[0] is False
    )

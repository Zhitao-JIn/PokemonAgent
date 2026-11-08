"""Usage examples for choose-node bad-set patterns."""

from evals.choose_node.rules import action_matches_pattern, evaluate_rule
from evals.common.node_case import ChooseLabel, NodeAction


def test_forbid_passes_when_script_range_and_coordinate_patterns_do_not_match() -> None:
    action = NodeAction.model_validate(
        {"script": {"name": "walk_to", "args": {"x": 8, "y": 9}}, "sequence": []}
    )
    label = ChooseLabel.model_validate(
        {
            "rule": "forbid",
            "patterns": [
                {
                    "kind": "script",
                    "name": "exit_map",
                    "args": {"target_warp": {"kind": "range", "minimum": 1, "maximum": 3}},
                },
                {"kind": "walk_to", "coordinates": [{"x": 8, "y": 8}]},
            ],
        }
    )

    passed, _ = evaluate_rule(action, label)

    assert passed is True


def test_forbid_fails_when_walk_to_matches_a_coordinate_in_the_set() -> None:
    action = NodeAction.model_validate(
        {"script": {"name": "walk_to", "args": {"x": 8, "y": 9}}, "sequence": []}
    )
    pattern = {"kind": "walk_to", "coordinates": [{"x": 8, "y": 9}]}

    label = ChooseLabel(rule="forbid", patterns=[pattern])

    matches = action_matches_pattern(action, label.patterns[0])

    assert matches is True


def test_allow_only_passes_when_script_parameter_is_inside_the_range() -> None:
    action = NodeAction.model_validate(
        {"script": {"name": "exit_map", "args": {"target_warp": 2}}, "sequence": []}
    )
    label = ChooseLabel.model_validate(
        {
            "rule": "allow_only",
            "patterns": [
                {
                    "kind": "script",
                    "name": "exit_map",
                    "args": {"target_warp": {"kind": "range", "minimum": 1, "maximum": 3}},
                }
            ],
        }
    )

    passed, _ = evaluate_rule(action, label)

    assert passed is True


def test_allow_only_fails_when_no_pattern_matches() -> None:
    action = NodeAction.model_validate(
        {"script": {"name": "exit_map", "args": {"target_warp": 7}}, "sequence": []}
    )
    label = ChooseLabel.model_validate(
        {
            "rule": "allow_only",
            "patterns": [
                {
                    "kind": "script",
                    "name": "exit_map",
                    "args": {"target_warp": {"kind": "range", "minimum": 1, "maximum": 3}},
                }
            ],
        }
    )

    passed, _ = evaluate_rule(action, label)

    assert passed is False


def test_script_pattern_supports_exact_and_value_list_arguments() -> None:
    action = NodeAction.model_validate(
        {"script": {"name": "walk_to", "args": {"x": 8, "y": 9}}, "sequence": []}
    )
    label = ChooseLabel.model_validate(
        {
            "rule": "allow_only",
            "patterns": [
                {
                    "kind": "script",
                    "name": "walk_to",
                    "args": {
                        "x": {"kind": "exact", "value": 8},
                        "y": {"kind": "one_of", "values": [8, 9]},
                    },
                }
            ],
        }
    )

    passed, _ = evaluate_rule(action, label)

    assert passed is True


def test_bare_key_pattern_matches_a_sequence_of_the_same_key() -> None:
    action = NodeAction.model_validate(
        {"sequence": [{"name": "a", "times": 2}, {"name": "a", "times": 1}], "script": None}
    )

    passed, _ = evaluate_rule(
        action,
        ChooseLabel(rule="forbid", patterns=[{"kind": "key", "key": "a"}]),
    )

    assert passed is False

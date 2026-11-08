"""Evaluate the closed choose-node action pattern vocabulary."""

from __future__ import annotations

from evals.common.node_case import (
    ArgumentConstraint,
    ChooseLabel,
    ChoosePattern,
    KeyPattern,
    NodeAction,
    NumericRange,
    OneOfValues,
    ScriptPattern,
    WalkToPattern,
)


def _argument_matches(value: object, constraint: ArgumentConstraint) -> bool:
    """Match one action argument against an exact value, set, or numeric range."""
    if constraint.kind == "exact":
        return value == constraint.value
    if isinstance(constraint, OneOfValues):
        return value in constraint.values
    if isinstance(constraint, NumericRange):
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and constraint.minimum <= value <= constraint.maximum
        )
    return False


def _script_matches(action: NodeAction, pattern: ScriptPattern) -> bool:
    if action.script is None or action.script.name != pattern.name:
        return False
    if pattern.args is None:
        return True
    actual = action.script.args
    return all(
        name in actual and _argument_matches(actual[name], constraint)
        for name, constraint in pattern.args.items()
    )


def _walk_to_matches(action: NodeAction, pattern: WalkToPattern) -> bool:
    if action.script is None or action.script.name != "walk_to":
        return False
    args = action.script.args
    if (
        not isinstance(args.get("x"), int)
        or isinstance(args.get("x"), bool)
        or not isinstance(args.get("y"), int)
        or isinstance(args.get("y"), bool)
    ):
        return False
    return any(args["x"] == point.x and args["y"] == point.y for point in pattern.coordinates)


def action_matches_pattern(action: NodeAction, pattern: ChoosePattern) -> bool:
    """Return whether one action matches a script, bare key, or walk_to pattern."""
    if isinstance(pattern, ScriptPattern):
        return _script_matches(action, pattern)
    if isinstance(pattern, KeyPattern):
        return (
            action.script is None
            and bool(action.sequence)
            and all(segment.name == pattern.key for segment in action.sequence)
        )
    if isinstance(pattern, WalkToPattern):
        return _walk_to_matches(action, pattern)
    return False


def evaluate_rule(action: NodeAction, label: ChooseLabel) -> tuple[bool, str]:
    """Apply a forbid or allow_only label and return pass state with a readable reason."""
    matching = [pattern for pattern in label.patterns if action_matches_pattern(action, pattern)]
    if label.rule == "forbid":
        passed = not matching
        reason = (
            "action matched a forbidden pattern" if matching else "no forbidden pattern matched"
        )
        return passed, reason
    passed = bool(matching)
    reason = (
        "action matched an allowed pattern" if matching else "action matched no allowed pattern"
    )
    return passed, reason


__all__ = ["action_matches_pattern", "evaluate_rule"]

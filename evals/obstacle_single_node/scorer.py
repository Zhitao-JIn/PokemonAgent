"""obstacle 冻结单节点的确定性动作指标：按 case 声明的 `expected` 判定下一动作。

判据来自 case 的 `expected`，不在这里为某个 case 写死答案。三个 `kind` 各对应一个
纯函数（`avoid_actions` / `not_bare_key` / `script_in`），`ExpectedAction` 只做三件事：
拆信封、把调用失败与空动作记成 0 分、按 `kind` 分发。不用另一模型评价。
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase

Action = dict[str, Any]
Expected = dict[str, Any]
Verdict = tuple[bool, str]


def describe(action: Action) -> str:
    """把 `model_dump` 形状的动作压成一行：`script:walk_to(x=13, y=5)` / `a×2 -> up`。"""
    script = action.get("script")
    if isinstance(script, dict) and script:
        args = script.get("args") or {}
        rendered = ", ".join(f"{name}={value}" for name, value in args.items())
        return f"script:{script.get('name')}({rendered})"
    parts: list[str] = []
    for segment in action.get("sequence") or []:
        if not isinstance(segment, dict):
            continue
        times = segment.get("times", 1)
        name = segment.get("name")
        parts.append(f"{name}×{times}" if isinstance(times, int) and times > 1 else str(name))
    return " -> ".join(parts) or "<空动作>"


def _matching_args(actual: dict[str, Any], wanted: dict[str, Any]) -> bool:
    """`wanted` 的取值为列表时命中其一即算匹配；其余按相等比较。"""
    for name, want in wanted.items():
        have = actual.get(name)
        if isinstance(want, list):
            if have not in want:
                return False
        elif have != want:
            return False
    return True


def avoid_actions(action: Action, forbidden: list[dict[str, Any]]) -> Verdict:
    """脚本动作不命中任何 `forbidden` 条目时通过；按键动作一律通过。

    `forbidden` 条目省略 `args` 表示只比较脚本名；给了 `args` 则要求列出的参数
    全部匹配——取值为列表表示"命中其中任一值即匹配"（`y: [5, 6]`）。
    """
    script = action.get("script")
    if not isinstance(script, dict) or not script:
        return True, "按键动作，不在脚本禁止表内"
    name = script.get("name")
    args = script.get("args") or {}
    for rule in forbidden:
        if rule.get("script") != name:
            continue
        wanted = rule.get("args")
        if wanted is None or _matching_args(args, wanted):
            return False, f"命中禁止动作 {describe(action)}"
    return True, "未命中禁止动作"


def not_bare_key(action: Action, key: str) -> Verdict:
    """只有整条按键链都由 `key` 组成才失败；脚本、方向键、其它按键都算改变。"""
    script = action.get("script")
    if isinstance(script, dict) and script:
        return True, f"改成脚本 {script.get('name')}"
    names = [
        segment.get("name") for segment in action.get("sequence") or [] if isinstance(segment, dict)
    ]
    if names and all(name == key for name in names):
        return False, f"仍是裸 {key}（{describe(action)}）"
    return True, f"改变了按键（{describe(action)}）"


def script_in(action: Action, scripts: list[str]) -> Verdict:
    """动作是脚本且脚本名在列表里才通过；裸按键不算交互脚本。"""
    script = action.get("script")
    name = script.get("name") if isinstance(script, dict) else None
    if not name:
        return False, f"选了按键（{describe(action)}），不是交互脚本"
    if name in scripts:
        return True, f"选了脚本 {name}"
    return False, f"脚本 {name} 不在 {scripts} 内"


def _check_avoid_actions(action: Action, expected: Expected) -> Verdict:
    return avoid_actions(action, expected["forbidden"])


def _check_not_bare_key(action: Action, expected: Expected) -> Verdict:
    return not_bare_key(action, expected["key"])


def _check_script_in(action: Action, expected: Expected) -> Verdict:
    return script_in(action, expected["scripts"])


_CHECKS: dict[str, Callable[[Action, Expected], Verdict]] = {
    "avoid_actions": _check_avoid_actions,
    "not_bare_key": _check_not_bare_key,
    "script_in": _check_script_in,
}

SUPPORTED_KINDS = frozenset(_CHECKS)


def score_action(actual: Expected, expected: Expected) -> tuple[float, str]:
    """返回 (得分, 人读理由)。

    `kind` 未知是配置错误，直接抛 `ValueError`，不当作模型失败；调用失败或动作
    为空记 0 分并在理由里写明原因，不算通过，也不丢弃。
    """
    kind = expected.get("kind")
    check = _CHECKS.get(kind) if isinstance(kind, str) else None
    if check is None:
        raise ValueError(f"未知的 expected.kind：{kind!r}；支持 {sorted(_CHECKS)}")

    error_type = actual.get("error_type") or ""
    if error_type:
        return 0.0, f"调用失败（{error_type}）：{actual.get('error') or '<无错误信息>'}"

    action = actual.get("action")
    if not isinstance(action, dict) or (not action.get("script") and not action.get("sequence")):
        return 0.0, "动作无效：既没有按键链也没有脚本"

    passed, detail = check(action, expected)
    return (1.0 if passed else 0.0), f"{detail}；动作={describe(action)}"


class ExpectedAction(BaseMetric):
    """按 `expected` 判定冻结单节点的下一动作；确定性、无评价模型。"""

    def __init__(self, threshold: float = 1.0) -> None:
        self.threshold = threshold
        self.evaluation_model = None
        self.async_mode = False
        self.strict_mode = False

    def measure(self, test_case: LLMTestCase) -> float:
        """`actual_output` 与 `expected_output` 都是 JSON；配置错误向上抛。"""
        actual = json.loads(test_case.actual_output)
        expected = json.loads(test_case.expected_output)
        self.score, self.reason = score_action(actual, expected)
        self.success = self.score >= self.threshold
        return self.score

    def is_successful(self) -> bool:
        """返回本次动作判定是否通过。"""
        return self.error is None and self.score is not None and self.score >= self.threshold

    @property
    def __name__(self) -> str:
        """DeepEval 原生汇总列名。"""
        return "expected_action"

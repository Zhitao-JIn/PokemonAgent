"""obstacle runner 的假 brain 驱动：用例数、命名、arm 跳过、错误样本不中断。"""

from __future__ import annotations

import json

import pytest

from evals.obstacle_single_node import __main__ as runner
from evals.obstacle_single_node.cases import load_cases
from evals.obstacle_single_node.scorer import ExpectedAction
from pokemon_agent.brain.errors import DecisionAttemptFailed
from pokemon_agent.brain.interface import Action, ActionSegment, ChooseResult, ModelCall

MODEL = "deepseek-flash"


class _FakeChoose:
    """替身 chooser：记下每次入参，按构造时给的结局返回或抛错。"""

    def __init__(self, outcome: ChooseResult | Exception) -> None:
        self._outcome = outcome
        self.seen: list[dict[str, object]] = []

    def choose(self, *, prompt, keys, images, scripts):
        self.seen.append(
            {
                "prompt": prompt,
                "keys": list(keys),
                "images": list(images),
                "scripts": [signature.name for signature in scripts],
            }
        )
        if isinstance(self._outcome, Exception):
            raise self._outcome
        return self._outcome


class _FakeBrain:
    """只暴露 runner 用到的 `chooser._brain.choose` 一条路径。"""

    def __init__(self, outcome: ChooseResult | Exception) -> None:
        self.choose = _FakeChoose(outcome)
        self.chooser = type("Chooser", (), {"_brain": self.choose})()


def _call(prompt: str = "p") -> ModelCall:
    return ModelCall(payload={"ok": "true", "prompt": prompt})


def _success() -> ChooseResult:
    return ChooseResult(action=Action(sequence=[ActionSegment(name="up")]), calls=[_call()])


def _failure() -> DecisionAttemptFailed:
    return DecisionAttemptFailed(
        ModelCall(payload={"ok": "false"}, error_kind="Timeout", error="gateway 503")
    )


def _run(monkeypatch: pytest.MonkeyPatch, outcome, argv: list[str]) -> tuple[dict, list]:
    """跑一次 runner：假 brain + 捕获传给 DeepEval 的用例、指标与每次入参。"""
    captured: dict[str, object] = {}
    brains: list[_FakeBrain] = []

    def factory(link, model, thinking=None):
        brain = _FakeBrain(outcome)
        brains.append(brain)
        return brain

    def fake_run_evaluation(*, test_cases, metrics, results_folder, hyperparameters):
        captured.update(
            test_cases=test_cases,
            metrics=metrics,
            results_folder=results_folder,
            hyperparameters=hyperparameters,
        )
        return 0

    monkeypatch.setattr(runner, "single_link_brain", factory)
    monkeypatch.setattr(runner, "run_evaluation", fake_run_evaluation)

    assert runner.main(argv) == 0
    return captured, brains


def test_one_test_case_per_case_arm_model_and_attempt(monkeypatch) -> None:
    """`--arm both --repeat 2`：pallet 两个 arm，其余三个 case 只有 baseline，共 10 条。"""
    captured, _ = _run(monkeypatch, _success(), ["--arm", "both", "--repeat", "2"])
    test_cases = captured["test_cases"]
    names = {case.name for case in test_cases}

    assert len(test_cases) == 10
    assert f"pallet_town_no_matching_exit_obstacle__guidance__{MODEL}__2" in names
    assert f"mid_poison_repeated_choose__baseline__{MODEL}__1" in names
    assert not any("mid_poison" in name and "guidance" in name for name in names)
    assert isinstance(captured["metrics"][0], ExpectedAction)


def test_expected_output_is_the_case_expected_block(monkeypatch) -> None:
    """每条用例的 `expected_output` 就是该 case 的 `expected`，不是代码里的常量。"""
    captured, _ = _run(monkeypatch, _success(), ["--arm", "both"])
    expected = {case.case_id: case.expected for case in load_cases()}

    for test_case in captured["test_cases"]:
        case_id = test_case.name.split("__")[0]
        assert json.loads(test_case.expected_output) == expected[case_id]


def test_guidance_arm_skips_cases_without_a_guidance_prompt(monkeypatch, capsys) -> None:
    """选 guidance 时，没有该处理组的三个样本被跳过并列出。"""
    captured, _ = _run(monkeypatch, _success(), ["--arm", "guidance"])
    summary = json.loads(capsys.readouterr().out)

    assert len(captured["test_cases"]) == 1
    assert (
        captured["test_cases"][0].name
        == f"pallet_town_no_matching_exit_obstacle__guidance__{MODEL}__1"
    )
    assert summary["test_cases"] == 1
    assert len(summary["skipped"]) == 3
    assert any("mid_poison_counter_interaction:guidance" in item for item in summary["skipped"])
    assert any("mid_poison_repeated_choose:guidance" in item for item in summary["skipped"])
    assert any(
        "short_knowledge_door_transition_t3_choose_exit_required:guidance" in item
        for item in summary["skipped"]
    )


def test_attempt_failed_becomes_an_error_sample_without_stopping_the_run(
    monkeypatch, capsys
) -> None:
    """失败的那次记成错误样本（0 分、带错误类型），同一轮后续用例照跑。"""
    captured, _ = _run(
        monkeypatch,
        _failure(),
        [
            "--case",
            "pallet_town_no_matching_exit_obstacle",
            "--case",
            "mid_poison_repeated_choose",
        ],
    )
    test_cases = captured["test_cases"]

    assert len(test_cases) == 2
    for test_case in test_cases:
        actual = json.loads(test_case.actual_output)
        assert actual["error_type"] == "DecisionAttemptFailed"
        assert "gateway 503" in actual["error"]
        assert actual["action"] == {}
        assert ExpectedAction().measure(test_case) == 0.0
    assert json.loads(capsys.readouterr().out)["test_cases"] == 2


def test_the_chooser_receives_the_case_action_space_and_images(monkeypatch) -> None:
    """poison 样本把 `keys`、data URI 图片和该场景的脚本签名原样交给 chooser。"""
    _, brains = _run(monkeypatch, _success(), ["--case", "mid_poison_repeated_choose"])
    case = next(case for case in load_cases() if case.case_id == "mid_poison_repeated_choose")
    seen = brains[0].choose.seen[0]

    assert len(case.images) == 8
    assert seen["prompt"] == case.prompts["baseline"]
    assert seen["keys"] == case.keys
    assert seen["images"] == case.images
    assert "advance_dialog" in seen["scripts"]

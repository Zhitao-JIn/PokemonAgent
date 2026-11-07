"""重放冻结的单次 judge 输入，并用 DeepEval 记录决策标签得分。"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from deepeval.test_case import LLMTestCase

from evals.common.brain_link import single_link_brain
from evals.common.run import run_evaluation
from pokemon_agent.brain.errors import AttemptFailed
from pokemon_agent.env import load_env_file

from .scorer import DecisionMatch

CASE_PATH = Path(__file__).with_name("case.json")
CASES_DIR = Path(__file__).with_name("cases")


def _load_cases() -> list[dict[str, Any]]:
    """读取主冻结样本与追加的代表性 judge 样本，并确保 case_id 唯一。"""
    paths = [CASE_PATH, *sorted(CASES_DIR.glob("*.json"))]
    cases = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    ids = [case["case_id"] for case in cases]
    if len(ids) != len(set(ids)):
        raise ValueError(f"judge 单节点 case_id 重复：{ids}")
    return cases


def main() -> int:
    """串行重放冻结 judge 样本，落 DeepEval 原生结果。"""
    parser = argparse.ArgumentParser(description="冻结 judge 单节点 DeepEval 样本")
    parser.add_argument("--model", action="append", help="型号，可重复传入以串行比较多个模型")
    parser.add_argument("--repeat", type=int, default=1, help="每个型号的串行重复次数")
    parser.add_argument(
        "--thinking",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="开启或关闭 thinking",
    )
    parser.add_argument(
        "--thinking-model",
        action="append",
        default=[],
        help="仅为指定型号开启 thinking，可重复传入",
    )
    parser.add_argument("--output", help="DeepEval 结果目录")
    arguments = parser.parse_args()
    if arguments.repeat < 1:
        parser.error("--repeat 必须大于 0")

    load_env_file()
    cases = _load_cases()
    models = arguments.model or list(dict.fromkeys(case["model"] for case in cases))
    test_cases: list[LLMTestCase] = []
    for case in cases:
        case_models = arguments.model or [case["model"]]
        for model in case_models:
            thinking = arguments.thinking or model in arguments.thinking_model
            brain = single_link_brain("judge", model, thinking=thinking)
            for attempt in range(1, arguments.repeat + 1):
                try:
                    response = brain.judger._brain.judge(
                        prompt=case["prompt"],
                        goal=case["goal"],
                        history=[],
                        images=case["images"],
                    )
                    actual = {
                        "decision": response.decision,
                        "done": response.done,
                        "why": response.why,
                        "calls": [call.model_dump(mode="json") for call in response.calls],
                    }
                except AttemptFailed as exc:
                    actual = {
                        "decision": "error",
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                        "calls": [
                            call.model_dump(mode="json") for call in getattr(exc, "calls", [])
                        ],
                    }
                test_cases.append(
                    LLMTestCase(
                        name=f"{case['case_id']}__{model}__{attempt}",
                        input=case["prompt"],
                        actual_output=json.dumps(actual, ensure_ascii=False),
                        expected_output=json.dumps(
                            {"decision": case["expected_decision"]}, ensure_ascii=False
                        ),
                    )
                )
    output = arguments.output or str(
        Path(".tmp") / f"judge_single_node_{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"
    )
    return run_evaluation(
        test_cases=test_cases,
        metrics=[DecisionMatch()],
        results_folder=output,
        hyperparameters={
            "cases": ",".join(case["case_id"] for case in cases),
            "models": ",".join(models),
            "repeats_per_model": arguments.repeat,
            "thinking": ",".join(
                f"{model}:{str(arguments.thinking or model in arguments.thinking_model).lower()}"
                for model in models
            ),
        },
    )


if __name__ == "__main__":
    raise SystemExit(main())

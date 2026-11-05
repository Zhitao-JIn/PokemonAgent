"""按 case / 处理组 / 型号重复跑 obstacle 冻结单节点，落 DeepEval 原生结果。"""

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
from pokemon_agent.brain.interface import ChooseResult, ScriptArg, ScriptSignature
from pokemon_agent.direct.brain_tool import BrainTool
from pokemon_agent.env import load_env_file
from pokemon_agent.world.scripts.catalog import script_entries

from .cases import BASELINE, GUIDANCE, ObstacleCase, load_cases
from .scorer import ExpectedAction

ARMS = (BASELINE, GUIDANCE)


def _script_signatures(scene: str) -> list[ScriptSignature]:
    """把该场景的脚本目录转成 chooser 需要的签名（与 `run.py` 同形，但不依赖 legacy 模块）。"""
    return [
        ScriptSignature(
            name=entry.name,
            params=[
                ScriptArg(
                    name=param.name,
                    type=param.type,
                    required=param.default is None,
                )
                for param in entry.params
            ],
        )
        for entry in script_entries(scene)
    ]


def _decision(brain: BrainTool, case: ObstacleCase, prompt: str) -> dict[str, Any]:
    """问一次 chooser；失败也返回信封，由评分器记 0 分，不中断整轮。"""
    try:
        response: ChooseResult = brain.chooser._brain.choose(
            prompt=prompt,
            keys=case.keys,
            images=case.images,
            scripts=_script_signatures(case.scene),
        )
    except AttemptFailed as exc:
        return {
            "action": {},
            "error_type": type(exc).__name__,
            "error": str(exc),
            "calls": [exc.call.model_dump(mode="json")],
        }
    return {
        "action": response.action.model_dump(mode="json"),
        "error_type": "",
        "error": "",
        "calls": [call.model_dump(mode="json") for call in response.calls],
    }


def _selected(parsed: list[str] | None, parser: argparse.ArgumentParser) -> list[ObstacleCase]:
    """按 `--case` 过滤；顺序与 `load_cases()` 一致，重复的 id 只留第一次。"""
    cases = load_cases()
    if not parsed:
        return cases
    known = {case.case_id: case for case in cases}
    unknown = [case_id for case_id in parsed if case_id not in known]
    if unknown:
        parser.error(f"未知 case：{', '.join(unknown)}；可选 {', '.join(known)}")
    return [known[case_id] for case_id in dict.fromkeys(parsed)]


def main(argv: list[str] | None = None) -> int:
    """串行重放冻结 obstacle 样本，落 DeepEval 原生结果。"""
    parser = argparse.ArgumentParser(description="冻结 obstacle 单节点 DeepEval 样本")
    parser.add_argument(
        "--case",
        action="append",
        dest="case_ids",
        metavar="ID",
        help="样本名，可重复",
    )
    parser.add_argument(
        "--arm",
        choices=(*ARMS, "both"),
        default=BASELINE,
        help="处理组；缺 guidance 的样本会被跳过并列出",
    )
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
    arguments = parser.parse_args(argv)
    if arguments.repeat < 1:
        parser.error("--repeat 必须大于 0")

    load_env_file()
    selected = _selected(arguments.case_ids, parser)
    arms = ARMS if arguments.arm == "both" else (arguments.arm,)
    pairs = [(case, arm) for case in selected for arm in arms if arm in case.prompts]
    skipped = [
        f"{case.case_id}:{arm}（该样本没有 {arm} prompt）"
        for case in selected
        for arm in arms
        if arm not in case.prompts
    ]
    models = arguments.model or list(dict.fromkeys(case.model for case in selected))

    test_cases: list[LLMTestCase] = []
    for model in models:
        thinking = arguments.thinking or model in arguments.thinking_model
        brain = single_link_brain("text", model, thinking=thinking)
        for case, arm in pairs:
            prompt = case.prompts[arm]
            for attempt in range(1, arguments.repeat + 1):
                actual = _decision(brain, case, prompt)
                test_cases.append(
                    LLMTestCase(
                        name=f"{case.case_id}__{arm}__{model}__{attempt}",
                        input=prompt,
                        actual_output=json.dumps(actual, ensure_ascii=False),
                        expected_output=json.dumps(case.expected, ensure_ascii=False),
                    )
                )

    output = arguments.output or str(
        Path(".tmp") / f"obstacle_single_node_{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"
    )
    print(
        json.dumps(
            {
                "cases": [case.case_id for case in selected],
                "arms": list(arms),
                "models": models,
                "test_cases": len(test_cases),
                "skipped": skipped,
                "output": output,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if not test_cases:
        return 0
    return run_evaluation(
        test_cases=test_cases,
        metrics=[ExpectedAction()],
        results_folder=output,
        hyperparameters={
            "cases": ",".join(case.case_id for case in selected),
            "arm": arguments.arm,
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

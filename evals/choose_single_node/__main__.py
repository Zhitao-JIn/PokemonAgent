"""Run the frozen bounce rejection node through the current task.choose prompt."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from deepeval.test_case import LLMTestCase

from evals.common.brain_link import single_link_brain
from evals.common.run import run_evaluation
from pokemon_agent.brain.errors import AttemptFailed
from pokemon_agent.brain.interface import Goal
from pokemon_agent.env import load_env_file
from pokemon_agent.schemas.harness.communication.FromHarnessToBrainToolChooseOnceReq import (
    FromHarnessToBrainToolChooseOnceReq,
)
from pokemon_agent.schemas.memory.datastore.act_memory import CallToolResult
from pokemon_agent.world import ActionSpace, FrameObservation
from pokemon_agent.world.action_space import ALL_BUTTONS, compute_action_space

from .scorer import RejectionRecovery

CASE_PATH = Path(__file__).with_name("case.json")


def _request(case: dict[str, object]) -> FromHarnessToBrainToolChooseOnceReq:
    """Build the node request from the frozen observation and rejection result."""
    observation = FrameObservation.model_validate(case["observation"])
    space: ActionSpace = compute_action_space(observation, list(ALL_BUTTONS))
    rejection = case["rejection"]
    outcome = CallToolResult(
        isError=False,
        content=[
            {
                "type": "text",
                "text": json.dumps(
                    {
                        "ok": False,
                        "code": "rejected",
                        "data": rejection,
                        "error": None,
                    },
                    ensure_ascii=False,
                ),
            }
        ],
    )
    return FromHarnessToBrainToolChooseOnceReq(
        goals=[Goal.model_validate(case["goal"])],
        obs=observation,
        space=space,
        memories=[],
        last_result="script:bounce_in_tall_grass → rejected",
        last_outcome=outcome,
    )


def main() -> int:
    """Call the configured chooser once and record its prompt and action."""
    parser = argparse.ArgumentParser(description="Frozen task.choose DeepEval sample")
    parser.add_argument("--model", help="Override the fixture's text model")
    parser.add_argument("--output", help="DeepEval result folder")
    arguments = parser.parse_args()

    load_env_file()
    case = json.loads(CASE_PATH.read_text(encoding="utf-8"))
    model = arguments.model or case["model"]
    response = None
    failure: AttemptFailed | None = None
    try:
        response = single_link_brain("text", model).chooser.choose(_request(case))
    except AttemptFailed as exc:
        failure = exc

    calls = response.calls if response is not None else getattr(failure, "calls", [])
    action = response.action.model_dump(mode="json") if response is not None else {}
    actual = {
        "action": action,
        "error_type": type(failure).__name__ if failure else "",
        "error": str(failure) if failure else "",
        "calls": [call.model_dump(mode="json") for call in calls],
    }
    prompt = ""
    if calls:
        prompt = str(calls[-1].payload.get("prompt", ""))
    test_case = LLMTestCase(
        name=f"{case['case_id']}__{model}",
        input=prompt,
        actual_output=json.dumps(actual, ensure_ascii=False),
        expected_output=json.dumps(case["expected"], ensure_ascii=False),
    )
    output = arguments.output or str(
        Path(".tmp") / f"choose_single_node_{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"
    )
    return run_evaluation(
        test_cases=[test_case],
        metrics=[RejectionRecovery()],
        results_folder=output,
        hyperparameters={"case": case["case_id"], "model": model, "prompt": "decide_action:v18"},
    )


if __name__ == "__main__":
    raise SystemExit(main())

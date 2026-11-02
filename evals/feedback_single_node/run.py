"""Run the isolated paired single-node feedback case against the production Brain port."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pokemon_agent.brain.interface import ScriptArg, ScriptSignature
from pokemon_agent.direct.brain_tool import BrainTool
from pokemon_agent.env import load_env_file
from pokemon_agent.settings import load_config
from pokemon_agent.world.scripts.catalog import script_entries

CASE_PATH = Path(__file__).with_name("case.json")


def _load_case() -> dict[str, Any]:
    """Load the single frozen source request and its one-field treatment variant."""
    return json.loads(CASE_PATH.read_text(encoding="utf-8"))


def _script_signatures() -> list[ScriptSignature]:
    """Build the walk-scene parser signatures from the same world catalog used at runtime."""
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
        for entry in script_entries("walk")
    ]


def _single_decision(
    prompt: str, model: str, keys: list[str], *, thinking: bool
) -> dict[str, Any]:
    """Issue exactly one production Brain decision with the captured prompt."""
    app = load_config().config
    text_config = app.models.text.model_copy(update={"model": model, "thinking": thinking})
    tool = BrainTool.build(
        links=("text",),
        models=app.models.model_copy(update={"text": text_config}),
        retry=app.retry,
        request_timeouts=app.request_timeouts_s,
        action_limits=app.action_limits,
        image_cap=app.memory.scope_image_cap,
    )
    result = tool.chooser._brain.choose(
        prompt=prompt,
        keys=keys,
        images=[],
        scripts=_script_signatures(),
    )
    return {
        "action": result.action.model_dump(mode="json"),
        "call": result.calls[0].model_dump(mode="json"),
    }


def main() -> int:
    """Run baseline and feedback arms for the one isolated captured decision."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=None)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--thinking", action="store_true")
    parser.add_argument("--arm", choices=("paired", "baseline"), default="paired")
    arguments = parser.parse_args()

    load_env_file()
    case = _load_case()
    model = arguments.model or case["model"]
    output = arguments.output or Path(".tmp") / (
        "feedback_single_node_" + datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    )
    output.mkdir(parents=True, exist_ok=False)

    baseline = _single_decision(
        case["baseline_prompt"], model, case["keys"], thinking=arguments.thinking
    )
    treatment = (
        _single_decision(
            case["feedback_prompt"], model, case["keys"], thinking=arguments.thinking
        )
        if arguments.arm == "paired"
        else None
    )
    baseline_script = baseline["action"].get("script") or {}
    feedback_action = treatment["action"] if treatment is not None else None
    result = {
        "case_id": case["case_id"],
        "source": case["source"],
        "model": model,
        "thinking_requested": arguments.thinking,
        "added_feedback": case["added_feedback"],
        "baseline": baseline,
        **({"feedback": treatment} if treatment is not None else {}),
        "baseline_reproduced": baseline["action"] == {
            "sequence": [],
            "script": {"name": "walk_to", "args": {"x": 13, "y": 5}},
        },
        "baseline_reselected_same_door_area": (
            baseline_script.get("name") == "walk_to"
            and baseline_script.get("args", {}).get("x") == 13
            and baseline_script.get("args", {}).get("y") in {5, 6}
        ),
        "feedback_chose_exploration_key": (
            feedback_action is not None
            and feedback_action.get("script") is None
            and any(
                segment.get("name") in {"up", "down", "left", "right"}
                for segment in feedback_action.get("sequence", [])
            )
        ),
        "same_action": (
            baseline["action"] == treatment["action"] if treatment is not None else None
        ),
    }
    (output / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({
        "case_id": case["case_id"],
        "output": str(output),
        "baseline_action": baseline["action"],
        "feedback_action": feedback_action,
        "baseline_reproduced": result["baseline_reproduced"],
        "baseline_reselected_same_door_area": result[
            "baseline_reselected_same_door_area"
        ],
        "feedback_chose_exploration_key": result["feedback_chose_exploration_key"],
        "thinking_requested": arguments.thinking,
        "same_action": result["same_action"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

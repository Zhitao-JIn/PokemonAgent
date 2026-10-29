"""手动运行长期包裹 oracle 的十次 ROM 确定性核验；不由 pytest 收集。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evals.agent_short_goal_run.oracle.long_parcel import run
from evals.agent_short_goal_run.oracle.runner import OracleResult

STATE = Path("experiment/oracle_out/viridian_mart_clerk_prompt.state")
EXPECTED = {0: 164, 7: 156, 13: 174, 29: 173, 53: 164}
EXPECTED_ENCOUNTERS = {0: 1, 7: 0, 13: 2, 29: 2, 53: 1}


def _projection(result: OracleResult) -> dict[str, object]:
    return {
        "steps": result.decision_steps,
        "milestones": [item.model_dump(mode="json") for item in result.milestones],
        "encounters": list(result.encounters),
        "final": result.final,
    }


def main() -> int:
    if not STATE.is_file():
        raise FileNotFoundError(STATE)
    success = True
    for idle_frames, expected_steps in EXPECTED.items():
        pair = [run(STATE, idle_frames=idle_frames) for _ in range(2)]
        first, second = (_projection(result) for result in pair)
        consistent = first == second
        steps_match = first["steps"] == expected_steps
        encounter_count = len(first["encounters"])
        encounters_match = encounter_count == EXPECTED_ENCOUNTERS[idle_frames]
        success = success and consistent and steps_match and encounters_match
        print(
            json.dumps(
                {
                    "idle_frames": idle_frames,
                    "expected_steps": expected_steps,
                    "runs_consistent": consistent,
                    "expected_steps_match": steps_match,
                    "expected_encounters": EXPECTED_ENCOUNTERS[idle_frames],
                    "encounter_count": encounter_count,
                    "expected_encounters_match": encounters_match,
                    "milestones": [
                        {"name": item["name"], "steps": item["steps"]}
                        for item in first["milestones"]
                    ],
                    "final": first["final"],
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())

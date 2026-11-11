"""`RunResult` 的构造与序列化用法示范。"""

from __future__ import annotations

from pokemon_agent.schemas.harness.domain import EpisodeOutput, RunResult, Termination


def test_runresult_roundtrip() -> None:
    result = RunResult(
        run_id="r1",
        sample_id="s1",
        branch="main",
        termination="success",
        outcomes=[
            EpisodeOutput(
                episode_id="e1",
                episode_goal_id="g1",
                termination=Termination.GOAL_DONE,
                tasks_used=1,
                acts_used=2,
                reason="完成",
            )
        ],
        total=1,
        succeeded=1,
        success_rate=1.0,
    )

    restored = RunResult.model_validate_json(result.model_dump_json())

    assert restored == result

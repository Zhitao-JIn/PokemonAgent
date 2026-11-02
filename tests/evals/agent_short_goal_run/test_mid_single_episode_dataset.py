"""新版中期样本给完整 episode 目标，并把 task 拆解留给模型。"""

from evals.agent_short_goal_run.dataset.loader import load
from evals.agent_short_goal_run.scorer import RULES
from evals.agent_short_goal_run.solver.runner.one import run_arguments


def test_mid_goals_are_complete_single_episodes_without_frozen_tasks() -> None:
    samples = load("v20261102_mid_frozen", rule_ids=set(RULES))

    assert len(samples) == 7
    for sample in samples:
        assert sample.tier == "mid"
        assert len(sample.goals) == 1
        assert sample.goals[0].goal == sample.goal
        assert sample.goals[0].success_criteria == sample.success_criteria
        assert sample.goals[0].tasks == []
        goals, frozen_tasks = run_arguments(sample)
        assert len(goals) == 1
        assert frozen_tasks is None

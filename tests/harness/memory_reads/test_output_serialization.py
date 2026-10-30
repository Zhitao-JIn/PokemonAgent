"""跨图结算只携带结算数据，不复制 memory 记录。"""

from pokemon_agent.brain import Goal
from pokemon_agent.schemas.harness.domain import EpisodeOutput, TaskOutput, Termination


def test_episode_and_task_outputs_do_not_serialize_memory() -> None:
    task = Goal(goal_id="t1", goal="g", success_criteria="c", max_steps=1)
    episode_output = EpisodeOutput(
        episode_id="e1",
        episode_goal_id="g1",
        termination=Termination.GOAL_DONE,
        tasks_used=1,
        acts_used=1,
    )
    task_output = TaskOutput(
        task_goal_id="g1",
        task_id=task.goal_id,
        termination=Termination.GOAL_DONE,
        steps_used=1,
    )

    assert "memory" not in episode_output.model_dump()
    assert "memory" not in task_output.model_dump()

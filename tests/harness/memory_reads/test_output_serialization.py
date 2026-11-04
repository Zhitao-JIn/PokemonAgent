"""跨图结算**携带**刚写入的那条记忆：`memory` 是正常字段，`model_dump()` 里必须有。

0913 曾按"state 与库里各存一份同一条记录"的理由删掉这两个字段；本任务要父层
按结算增量吸收，于是恢复它们并且**不设 `exclude`**——trace 记的是实际流过的东西，
隐藏结算里携带的内容，读账的人就只能去猜父层那一圈到底看没看见。
记忆库仍是持久化的唯一来源。
"""

from pokemon_agent.brain import Goal
from pokemon_agent.schemas.harness.domain import EpisodeOutput, TaskOutput, Termination


def test_episode_and_task_outputs_serialize_memory() -> None:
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

    dumped_episode = episode_output.model_dump()
    dumped_task = task_output.model_dump()

    # 键必须在（旧口径是"不含"）：没带记忆时是 None，不是"这个字段不存在"。
    assert dumped_episode["memory"] is None
    assert dumped_task["memory"] is None

"""三级记忆索引的用法示范：有索引读结构化字段，空章渲染无正文。"""

import pytest
from _harness_fixtures.prompt_text import record_text

from pokemon_agent.schemas.memory import EpisodeMemory, RunMemory, TaskMemory


def _episode(**changes: object) -> EpisodeMemory:
    values = dict(
        episode_id="r1-ep2",
        run_id="r1",
        goal="走到门口并进去",
        run_goal="",
        episode_goal_id="episode-goal",
        termination="goal_done",
        steps=3,
        acts_used=17,
        summary="从野外绕到门口后进入室内。之后又在室内走了几步。",
        quality_score=0.5,
        quality_rationale="示例",

        index={"headline": "", "keys": [], "evidence": []},
        reason="",
        summary_source="llm",
    )
    values.update(changes)
    return EpisodeMemory.model_validate(values)


def _task(**changes: object) -> TaskMemory:
    values = dict(
        task_id="r1-ep2-t1",
        run_id="r1",
        episode_id="r1-ep2",
        goal="走到门口",
        task_goal_id="task-goal",
        termination="goal_done",
        steps_used=5,
        total_acts=0,
        summary="走到了门口。后来又转身。",
        quality_score=0.5,
        quality_rationale="示例",
        facts=[],

        index={"headline": "", "keys": [], "evidence": []},
        reason="",
        summary_source="llm",
    )
    values.update(changes)
    return TaskMemory.model_validate(values)


def _run(**changes: object) -> RunMemory:
    values = dict(
        run_id="r1",
        run_goal="通关第一个道馆",
        episodes=3,
        succeeded=2,
        campaign_id="default",
        acts_used=0,
        termination="goal_done",
        summary="三局里两局成功。第三局卡在迷宫。",
        quality_score=0.5,
        quality_rationale="示例",

        index={"headline": "", "keys": [], "evidence": []},
        reason="",
        summary_source="llm",
    )
    values.update(changes)
    return RunMemory.model_validate(values)




def test_episode_render_never_prints_frames() -> None:
    memory = _episode(
        first_frame="data:image/png;base64,FIRST", last_frame="data:image/png;base64,LAST"
    )

    result = record_text(memory)

    assert "data:image" not in result
    assert "FIRST" not in result
    assert "LAST" not in result

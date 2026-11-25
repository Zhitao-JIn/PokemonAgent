"""L1 背景取本 run 的全部其他 episode，与目标身份和文本均无关。"""

from pathlib import Path
from types import SimpleNamespace

import pytest
from _harness_fixtures.app_config import DEFAULT_APP_CONFIG
from _harness_fixtures.memory import FixtureMemlabTool, _Memory
from langgraph.runtime import Runtime

from pokemon_agent.brain import Goal
from pokemon_agent.direct.trace import TraceTool, parse
from pokemon_agent.harness.episode.episode_state import EpisodeContext, EpisodeRunState
from pokemon_agent.harness.episode.perceive.retrieve_episode_background import (
    read_episode_background,
)
from pokemon_agent.mcpclient.memlab_notes import unit_scope
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolRecallItem,
    FromHarnessToMemoryToolRecallReq,
    FromHarnessToMemoryToolRecallResp,
)
from pokemon_agent.schemas.harness.communication import FromHarnessToMemlabToolUnitsNoteReq
from pokemon_agent.schemas.memory import EpisodeMemory


class _RecordingMemory(_Memory):
    def __init__(self) -> None:
        super().__init__()
        self.requests: list[FromHarnessToMemoryToolRecallReq] = []

    def recall(self, req: FromHarnessToMemoryToolRecallReq) -> FromHarnessToMemoryToolRecallResp:
        self.requests.append(req)
        response = super().recall(req)
        unrelated = FromHarnessToMemoryToolRecallItem(kind="knowledge", uuid="k", payload={})
        return response.model_copy(update={"items": [*response.items, unrelated]})


def _memory(run: str, episode: str, goal: str, episode_goal_id: str = "g") -> EpisodeMemory:
    return EpisodeMemory(
        run_id=run,
        run_goal=goal,
        episode_goal_id=episode_goal_id,
        episode_id=episode,
        goal="局目标",
        steps=1,
        summary="首句。正文第二句不该进入索引。",
        markdown="完整正文",
        quality_score=0.5,
        quality_rationale="q",
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
        acts_used=0,
        termination="",
        reason="",
        summary_source="llm",
    )


def _state(goal: str) -> EpisodeRunState:
    return EpisodeRunState(
        run_id="r1",
        run_goal=goal,
        episode_id="current",
        step=2,
        goal=Goal(goal_id="g", goal="局目标", success_criteria="c", max_steps=5),
        ep_ctx=EpisodeContext(background=[]),
    )


def _retrieve(
    state: EpisodeRunState, memory: _RecordingMemory, root: Path
) -> tuple[EpisodeContext, TraceTool]:
    trace = TraceTool.build(run_id=state.run_id, trace_root=root)
    memlab = FixtureMemlabTool()
    for episode in memory.episodes:
        memlab.units_note(
            FromHarnessToMemlabToolUnitsNoteReq(campaign_id="default", memory=episode)
        )
        memlab.remote.script.append(unit_scope(episode, "default"))
    runtime = Runtime(
        context=SimpleNamespace(memlab=memlab, trace=trace, config=DEFAULT_APP_CONFIG)
    )
    updates = read_episode_background(state, runtime)
    return updates["ep_ctx"], trace


@pytest.mark.parametrize("goal", ["same goal", "通关 第一 道馆", " goal with spaces "])
def test_episode_index_excludes_only_current_episode_and_other_runs(
    tmp_path: Path, goal: str
) -> None:
    memory = _RecordingMemory()
    memory.episodes = [
        _memory("r1", "current", goal),
        _memory("r1", "earlier", goal),
        _memory("r2", "another-run", goal),
        _memory("r1", "same-text-different-goal", goal, "g-other"),
        _memory("r1", "different-run-goal-text", goal + "!"),
        _memory("r1", "legacy-without-goal-id", goal, ""),
    ]

    context, _trace = _retrieve(_state(goal), memory, tmp_path)

    assert [entry.memory.episode_id for entry in context.background] == [
        "earlier",
        "same-text-different-goal",
        "different-run-goal-text",
        "legacy-without-goal-id",
    ]
    assert memory.index_requests == []
    assert all(entry.memory.run_id == "r1" for entry in context.background)


def test_an_empty_run_goal_does_not_disable_episode_goal_identity_lookup(tmp_path: Path) -> None:
    state, memory = _state(""), _RecordingMemory()
    memory.episodes = [_memory("r1", "earlier", "")]

    context, trace = _retrieve(state, memory, tmp_path)

    assert memory.index_requests == []
    assert [entry.memory.episode_id for entry in context.background] == ["earlier"]
    events = [parse(event) for event in trace.read_events() if event.kind == "read_selection"]
    assert len(events) == 1
    assert events[0].content.selected_ids == [context.background[0].id]


def test_episode_index_account_records_run_and_episode_goal_identity_query_and_refs(
    tmp_path: Path,
) -> None:
    goal, memory = "通关 第一 道馆", _RecordingMemory()
    memory.episodes = [
        _memory("r1", "current", goal),
        _memory("r2", "foreign", goal),
        _memory("r1", "earlier", goal),
    ]

    context, trace = _retrieve(_state(goal), memory, tmp_path)
    events = [parse(event) for event in trace.read_events() if event.kind == "read_selection"]

    assert len(events) == 1
    assert events[0].kind == "read_selection"
    assert events[0].meta.source == "retrieve_episode_background"
    assert events[0].meta.step == 3 and events[0].meta.episode_id == "current"
    assert events[0].content.selected_ids == [context.background[0].id]

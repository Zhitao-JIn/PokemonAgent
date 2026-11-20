"""Run entry rejects a reused id before touching game, memory, or trace."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY, app_config
from _harness_fixtures.memory import MemoryToolPortDouble

from pokemon_agent.brain import Goal
from pokemon_agent.direct.trace import TraceTool
from pokemon_agent.errors import RunIdConflict
from pokemon_agent.harness.note_view import NoteView
from pokemon_agent.harness.null_note_source import NullNoteSource
from pokemon_agent.harness.run.run_entry import run_run
from pokemon_agent.harness.run.runtime import RunRuntime
from pokemon_agent.prompt import PromptGateway
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolMemorizeReq,
    FromHarnessToMemoryToolRunExistsReq,
    FromHarnessToMemoryToolRunExistsResp,
)
from pokemon_agent.trace import LocalTrace


class _ExistingRunMemory(MemoryToolPortDouble):
    def __init__(self) -> None:
        self.writes: list[object] = []

    def run_exists(
        self, req: FromHarnessToMemoryToolRunExistsReq
    ) -> FromHarnessToMemoryToolRunExistsResp:
        return FromHarnessToMemoryToolRunExistsResp(exists=req.run_id == "duplicate-run")

    def memorize(self, req: FromHarnessToMemoryToolMemorizeReq) -> None:
        self.writes.extend(req.records)


class _Game:
    def __init__(self) -> None:
        self.reset_calls = 0

    def reset(self) -> None:
        self.reset_calls += 1


def test_run_id_conflict_writes_nothing_and_does_not_reset_game(tmp_path) -> None:
    memory = _ExistingRunMemory()
    game = _Game()
    trace = TraceTool(LocalTrace(root=tmp_path))
    config = app_config()
    episode = SimpleNamespace(
        prompt_renderer=PromptGateway(DEFAULT_PROMPT_REGISTRY),
        memory=memory,
        trace=trace,
        config=config,
    )
    deps = RunRuntime(
        prompt_renderer=PromptGateway(DEFAULT_PROMPT_REGISTRY),
        config=config,
        trace=trace,
        memory=memory,
        game=game,
        note_view=NoteView(NullNoteSource(), lambda: datetime.now(UTC)),
        run_summarizer=None,
        planner=None,
        judger=None,
        episode_graph=None,
        episode=episode,
    )

    with pytest.raises(RunIdConflict) as raised:
        run_run(
            deps,
            None,
            run_id="duplicate-run",
            goals=[],
            run_goal=Goal(goal="goal", success_criteria="done"),
        )

    assert raised.value.run_id == "duplicate-run"
    assert memory.writes == []
    assert trace.read_events() == []
    assert game.reset_calls == 0

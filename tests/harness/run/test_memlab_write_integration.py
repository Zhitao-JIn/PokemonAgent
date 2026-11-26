"""A real harness graph writes one memlab event per key and a note per settled unit."""

import json
from pathlib import Path

import pytest
from _harness_fixtures.harness import GOAL, build_fake
from _harness_fixtures.memory import FixtureMemlabTool

from pokemon_agent.mcpclient import McpTransportError
from pokemon_agent.mcpclient.memlab_notes import compose_note, render_unit_note, unit_scope


def test_full_run_writes_events_and_notes_in_the_same_campaign(tmp_path: Path) -> None:
    fake = build_fake(tmp_path)
    tool = fake.run_rt.memlab
    assert isinstance(tool, FixtureMemlabTool)

    fake.harness.run("r1", [GOAL], campaign_id="league")

    assert len(tool.remote.events) == len(fake.memory.acts) > 0
    assert all(event.scope.startswith("campaign/league/run/r1/") for event in tool.remote.events)
    units = [*fake.memory.tasks, *fake.memory.episodes, *fake.memory.runs]
    assert len(tool.remote.notes) == len(units)
    for memory in units:
        note = tool.remote.notes[unit_scope(memory, "league")]
        assert note.description
        assert note.text == compose_note(*render_unit_note(memory))


@pytest.mark.parametrize("persistent", [False, True])
def test_act_write_retries_once_at_settlement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, persistent: bool
) -> None:
    fake = build_fake(tmp_path)
    tool = fake.run_rt.memlab
    assert isinstance(tool, FixtureMemlabTool)
    ingest = tool.remote.events_ingest
    attempts = []

    def flaky(events):
        attempts.append(events[0].id)
        if len(attempts) == 1 or (persistent and events[0].id == attempts[0]):
            raise McpTransportError("offline")
        return ingest(events)

    monkeypatch.setattr(tool.remote, "events_ingest", flaky)

    fake.harness.run("r1", [GOAL])

    assert attempts.count(attempts[0]) == 2
    records = [
        json.loads(event.content)
        for event in fake.trace.read_events()
        if event.kind == "write_act_memory"
    ]
    recovery = next(record for record in records if record.get("write_recovery"))
    assert recovery.get("memory_gap", False) is persistent
    assert recovery.get("write_errors") == (["McpTransportError"] if persistent else None)
    assert tool.remote.notes

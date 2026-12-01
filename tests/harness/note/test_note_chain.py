"""End-to-end mock tests for NoteTool -> NoteView -> planning entry points."""

import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from _harness_fixtures.harness import GOAL, FakeRun, build_fake, every

from pokemon_agent.direct.brain_tool import Decomposer, Planner
from pokemon_agent.direct.note_tool import NoteTool
from pokemon_agent.direct.trace import NoteReadContent, parse
from pokemon_agent.harness.note_view import NoteView
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolDecomposeReq,
    FromHarnessToBrainToolDecomposeResp,
    FromHarnessToBrainToolPlanOnceReq,
    FromHarnessToBrainToolPlanOnceResp,
)
from pokemon_agent.schemas.harness.domain import TraceKind

_NOW = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)


def _write_note(
    mailbox: Path,
    *,
    note_id: str,
    text: str,
    scope: str,
    run_id: str,
    episode_id: str | None,
    expires_at: datetime,
) -> None:
    """Write a synthetic note.json payload into a temporary mailbox."""
    mailbox.mkdir(parents=True, exist_ok=True)
    payload = {
        "note_id": note_id,
        "text": text,
        "scope": scope,
        "run_id": run_id,
        "episode_id": episode_id,
        "expires_at": expires_at.isoformat(),
    }
    (mailbox / "note.json").write_text(json.dumps(payload), encoding="utf-8")


def _capture_planning_inputs(
    monkeypatch: pytest.MonkeyPatch,
) -> list[tuple[str, str]]:
    """Record (layer, human_note) passed into Planner.plan and Decomposer.decompose."""
    inputs: list[tuple[str, str]] = []
    plan, decompose = Planner.plan, Decomposer.decompose

    def capture_plan(
        self: Planner, req: FromHarnessToBrainToolPlanOnceReq
    ) -> FromHarnessToBrainToolPlanOnceResp:
        inputs.append(("run", req.human_note))
        return plan(self, req)

    def capture_decompose(
        self: Decomposer, req: FromHarnessToBrainToolDecomposeReq
    ) -> FromHarnessToBrainToolDecomposeResp:
        inputs.append(("episode", req.human_note))
        return decompose(self, req)

    monkeypatch.setattr(Planner, "plan", capture_plan)
    monkeypatch.setattr(Decomposer, "decompose", capture_decompose)
    return inputs


def _build_chain(tmp_path: Path, mailbox: Path) -> FakeRun:
    """Assemble a fake harness run wired to a real file-backed NoteTool and NoteView."""
    view = NoteView(NoteTool(str(mailbox)), lambda: _NOW)
    return build_fake(tmp_path, note_view=view, task=every(1), episode=every(1), run=every(1))


def test_run_scoped_note_file_flows_through_chain_to_both_planners(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """G1: Real NoteTool(file) -> NoteView -> plan_run & plan_episode."""
    mailbox = tmp_path / "mailbox"
    _write_note(
        mailbox,
        note_id="n-run",
        text="run file hint",
        scope="run",
        run_id="r1",
        episode_id=None,
        expires_at=_NOW + timedelta(minutes=5),
    )
    inputs = _capture_planning_inputs(monkeypatch)
    fake = _build_chain(tmp_path, mailbox)

    result = fake.harness.run("r1", [GOAL])

    assert result.total == 1 and result.succeeded == 1
    assert inputs == [("run", "run file hint"), ("episode", "run file hint")]

    events = fake.trace.read_events({"run_id": "r1"})
    reads = [parse(event) for event in events if event.kind == TraceKind.NOTE_READ]
    assert [read.content for read in reads] == [
        NoteReadContent(note_id="n-run", scope="run", layer="run"),
        NoteReadContent(note_id="n-run", scope="run", layer="episode"),
    ]
    verdicts = [
        json.loads(event.content)
        for event in events
        if event.kind in (TraceKind.PLAN_VERDICT, TraceKind.DECOMPOSE_VERDICT)
    ]
    assert len(verdicts) == 2
    assert all(verdict["human_note"] == "run file hint" for verdict in verdicts)
    relevant_kinds = [
        event.kind
        for event in events
        if event.kind in {TraceKind.NOTE_READ, TraceKind.PLAN_CALL, TraceKind.DECOMPOSE_CALL}
    ]
    assert relevant_kinds == [
        TraceKind.NOTE_READ,
        TraceKind.PLAN_CALL,
        TraceKind.NOTE_READ,
        TraceKind.DECOMPOSE_CALL,
    ]


@pytest.mark.parametrize(
    ("episode_id", "expected_episode_note"),
    [
        ("r1-ep1", "episode file hint"),
        ("r1-ep2", ""),
    ],
)
def test_episode_scoped_note_file_injects_only_in_matching_episode_layer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    episode_id: str,
    expected_episode_note: str,
) -> None:
    """G2: Episode-scoped note injects only at matching episode layer, never at run layer."""
    mailbox = tmp_path / "mailbox"
    _write_note(
        mailbox,
        note_id="n-ep",
        text="episode file hint",
        scope="episode",
        run_id="r1",
        episode_id=episode_id,
        expires_at=_NOW + timedelta(minutes=5),
    )
    inputs = _capture_planning_inputs(monkeypatch)
    fake = _build_chain(tmp_path, mailbox)

    result = fake.harness.run("r1", [GOAL])

    assert result.total == 1 and result.succeeded == 1
    assert inputs == [("run", ""), ("episode", expected_episode_note)]

    events = fake.trace.read_events({"run_id": "r1"})
    reads = [parse(event) for event in events if event.kind == TraceKind.NOTE_READ]
    if expected_episode_note:
        assert [read.content for read in reads] == [
            NoteReadContent(note_id="n-ep", scope="episode", layer="episode")
        ]
    else:
        assert reads == []

    plan_verdicts = [
        json.loads(event.content) for event in events if event.kind == TraceKind.PLAN_VERDICT
    ]
    decompose_verdicts = [
        json.loads(event.content) for event in events if event.kind == TraceKind.DECOMPOSE_VERDICT
    ]
    assert [verdict["human_note"] for verdict in plan_verdicts] == [""]
    assert [verdict["human_note"] for verdict in decompose_verdicts] == [expected_episode_note]


@pytest.mark.parametrize("seconds_remaining", [0, -1])
def test_expired_note_file_is_not_injected_or_recorded(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    seconds_remaining: int,
) -> None:
    """G3: Expired file note is ignored at both layers without NOTE_READ trace."""
    mailbox = tmp_path / "mailbox"
    _write_note(
        mailbox,
        note_id="n-exp",
        text="expired hint",
        scope="run",
        run_id="r1",
        episode_id=None,
        expires_at=_NOW + timedelta(seconds=seconds_remaining),
    )
    inputs = _capture_planning_inputs(monkeypatch)
    fake = _build_chain(tmp_path, mailbox)

    result = fake.harness.run("r1", [GOAL])

    assert result.total == 1 and result.succeeded == 1
    assert inputs == [("run", ""), ("episode", "")]

    events = fake.trace.read_events({"run_id": "r1"})
    assert [event for event in events if event.kind == TraceKind.NOTE_READ] == []
    verdicts = [
        json.loads(event.content)
        for event in events
        if event.kind in (TraceKind.PLAN_VERDICT, TraceKind.DECOMPOSE_VERDICT)
    ]
    assert len(verdicts) == 2
    assert all(verdict["human_note"] == "" for verdict in verdicts)


def test_corrupted_note_json_keeps_planning_running_with_empty_note(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """G4: Corrupted note.json degrades to empty human_note and no NOTE_READ trace."""
    mailbox = tmp_path / "mailbox"
    mailbox.mkdir(parents=True, exist_ok=True)
    (mailbox / "note.json").write_text("{corrupted secret note", encoding="utf-8")

    inputs = _capture_planning_inputs(monkeypatch)
    fake = _build_chain(tmp_path, mailbox)

    with caplog.at_level(logging.WARNING):
        result = fake.harness.run("r1", [GOAL])

    assert result.total == 1 and result.succeeded == 1
    assert inputs == [("run", ""), ("episode", "")]

    events = fake.trace.read_events({"run_id": "r1"})
    assert [event for event in events if event.kind == TraceKind.NOTE_READ] == []
    verdicts = [
        json.loads(event.content)
        for event in events
        if event.kind in (TraceKind.PLAN_VERDICT, TraceKind.DECOMPOSE_VERDICT)
    ]
    assert len(verdicts) == 2
    assert all(verdict["human_note"] == "" for verdict in verdicts)
    assert any(record.levelno == logging.WARNING for record in caplog.records)
    assert "corrupted secret note" not in caplog.text

"""Visibility and expiry are decided independently of the mailbox."""

from datetime import UTC, datetime, timedelta
from typing import Literal

import pytest

from pokemon_agent.harness.note_view import NoteView
from pokemon_agent.harness.null_note_source import NullNoteSource
from pokemon_agent.schemas.harness.domain import ExternalNote

_NOW = datetime(2026, 11, 20, tzinfo=UTC)


class Source:
    def __init__(self, note: ExternalNote) -> None:
        self.note = note
        self.reads = 0

    def read(self) -> ExternalNote:
        self.reads += 1
        return self.note


@pytest.mark.parametrize(
    ("scope", "layer", "run_id", "episode_id", "visible"),
    [
        ("run", "run", "r1", None, True),
        ("run", "episode", "r1", "ep2", True),
        ("run", "run", "r2", None, False),
        ("episode", "run", "r1", None, False),
        ("episode", "episode", "r1", "ep1", True),
        ("episode", "episode", "r1", "ep2", False),
        ("episode", "episode", "r2", "ep1", False),
    ],
)
def test_scope_matches_run_and_episode_coordinates(
    scope: Literal["run", "episode"],
    layer: Literal["run", "episode"],
    run_id: str,
    episode_id: str | None,
    visible: bool,
) -> None:
    note = ExternalNote(
        note_id="n1",
        text="hint",
        scope=scope,
        run_id="r1",
        episode_id="ep1" if scope == "episode" else None,
        expires_at=_NOW + timedelta(seconds=1),
    )
    source = Source(note)

    result = NoteView(source, lambda: _NOW).read(layer, run_id, episode_id)

    assert result == (note if visible else None)
    assert source.reads == 1


@pytest.mark.parametrize("seconds_remaining", [-1, 0, 1])
def test_expiry_boundary(seconds_remaining: int) -> None:
    note = ExternalNote(
        note_id="n1",
        text="hint",
        scope="run",
        run_id="r1",
        episode_id=None,
        expires_at=_NOW + timedelta(seconds=seconds_remaining),
    )

    result = NoteView(Source(note), lambda: _NOW).read("run", "r1", None)

    assert (result is not None) == (seconds_remaining > 0)


def test_empty_source_does_not_need_clock() -> None:
    def unexpected_clock() -> datetime:
        pytest.fail("an empty slot needs no clock")

    assert NoteView(NullNoteSource(), unexpected_clock).read("run", "r1", None) is None

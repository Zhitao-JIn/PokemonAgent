"""Apply visibility and expiry to a note source."""

from collections.abc import Callable
from datetime import datetime
from typing import Literal

from pokemon_agent.schemas.harness.domain.external_note import ExternalNote

from .interface.note_source import NoteSource


class NoteView:
    def __init__(self, source: NoteSource, now: Callable[[], datetime]) -> None:
        self._source = source
        self._now = now

    def read(
        self, layer: Literal["run", "episode"], run_id: str, episode_id: str | None
    ) -> ExternalNote | None:
        """Read once and return the current note if visible and unexpired."""
        note = self._source.read()
        if note is None or note.run_id != run_id or note.expires_at <= self._now():
            return None
        if note.scope == "run" or (layer == "episode" and note.episode_id == episode_id):
            return note
        return None

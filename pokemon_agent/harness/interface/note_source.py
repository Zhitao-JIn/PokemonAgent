"""Read port for the latest external planning note."""

from typing import Protocol

from pokemon_agent.schemas.harness.domain.external_note import ExternalNote


class NoteSource(Protocol):
    """Read the current slot without waiting for a writer."""

    def read(self) -> ExternalNote | None:
        """Return the latest note, or None if unavailable or unreadable."""
        ...

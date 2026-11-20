"""Empty note source for runs without an external mailbox."""

from pokemon_agent.schemas.harness.domain.external_note import ExternalNote


class NullNoteSource:
    def read(self) -> ExternalNote | None:
        """Return immediately with no note."""
        return None

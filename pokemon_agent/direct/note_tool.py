"""Read the published note from a local mailbox."""

import logging
from pathlib import Path

from pydantic import ValidationError

from pokemon_agent.schemas.harness.domain.external_note import ExternalNote

logger = logging.getLogger(__name__)


class NoteTool:
    def __init__(self, mailbox_path: str) -> None:
        self._note_file = Path(mailbox_path) / "note.json"

    def read(self) -> ExternalNote | None:
        """Read only note.json, returning None on read or validation failure."""
        try:
            payload = self._note_file.read_text(encoding="utf-8")
            return ExternalNote.model_validate_json(payload)
        except FileNotFoundError:
            return None
        except (OSError, UnicodeError, ValidationError) as exc:
            logger.warning("Could not read external note (%s)", type(exc).__name__)
            return None

"""Configuration for the file mailbox."""

from typing import Annotated

from pydantic import StringConstraints

from .base import Section


class NoteConfig(Section):
    mailbox_path: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] | None

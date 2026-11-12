"""Prompt registry location; config never selects versions — the registry file does."""

from pydantic import Field

from .base import Section


class PromptSection(Section):
    """Path (relative to the repository root) of the registry file that controls prompt versions."""

    registry: str = Field(min_length=1)

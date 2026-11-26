"""Static knowledge atom and its on-disk sidecar."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AtomSidecar(BaseModel):
    """Fields kept outside the searchable Markdown."""

    model_config = ConfigDict(strict=True, extra="forbid")

    uuid: str = Field(pattern=r"^[0-9a-f]{32}$")
    source: str
    verified: Literal["world", "source", "unverified"]
    origin: list[str]


class SearchHeader(BaseModel):
    """Title and original tags used in the searchable Markdown."""

    model_config = ConfigDict(strict=True, extra="forbid")

    title: str = Field(min_length=1)
    topic: str = Field(pattern=r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$")
    scene: list[str]
    overlay: list[str]
    action: list[str]
    evidence: list[str] = Field(max_length=4)


class Atom(SearchHeader, AtomSidecar):
    """Static knowledge record with the exact suffix following the original title."""

    body: str

    @property
    def prompt_text(self) -> str:
        """Reconstruct the original Markdown without retrieval labels."""
        return f"## {self.title}\n{self.body}"

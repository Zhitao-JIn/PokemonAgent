"""One external planning note and its visibility coordinates."""

from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, StringConstraints, model_validator

_NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ExternalNote(BaseModel):
    """A note is scoped to a run or to one episode inside it."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    note_id: _NonBlank
    text: _NonBlank
    scope: Literal["run", "episode"]
    run_id: _NonBlank
    episode_id: _NonBlank | None
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def _validate_scope(self) -> Self:
        if (self.scope == "episode") != (self.episode_id is not None):
            raise ValueError("episode_id must be set only for episode scope")
        return self

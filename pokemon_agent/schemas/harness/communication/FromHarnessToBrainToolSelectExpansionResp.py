"""Harness response for catalog expansion selection."""

from pydantic import BaseModel, ConfigDict, Field

from pokemon_agent.brain import ExpansionChoice

from .ModelCall import ModelCall


class FromHarnessToBrainToolSelectExpansionResp(BaseModel):
    model_config = ConfigDict(extra="forbid")

    choice: ExpansionChoice
    calls: list[ModelCall] = Field(default_factory=list)

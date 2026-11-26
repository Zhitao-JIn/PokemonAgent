"""Inject one remote failure per retrieval without a service or a model."""

import re
from collections.abc import Sequence
from typing import Literal

from pokemon_agent.mcpclient import McpTransportError
from pokemon_agent.mcpclient.memlab_tool import MemlabOperations, NoteText, RetrieveResult

from .cost import ModelTurn

FaultScenario = Literal["unreachable", "select_error", "invalid_note"]


class FaultRemote(MemlabOperations):
    """Return deliberate failures at the input to the production MCP adapter."""

    def __init__(self, scenario: FaultScenario) -> None:
        self._scenario = scenario

    def agent_retrieve(self, task: str, instructions: str = "") -> RetrieveResult:
        """Simulate transport loss, an error response, or a malformed scoped note."""
        if self._scenario == "unreachable":
            raise McpTransportError("injected module unreachable")
        error = "injected selection error" if self._scenario == "select_error" else None
        notes = []
        if self._scenario == "invalid_note":
            notes.append(
                NoteText(
                    id="units/campaign/main/run/shared-run/note.md",
                    scope="campaign/main/run/shared-run",
                    title="Injected",
                    description="Injected",
                    text="not a valid unit note",
                )
            )
        return RetrieveResult(commit="injected", notes=notes, reason="", usage={}, error=error)


STOP_ERRORS = re.compile(
    r"spend[ _]limit|AuthenticationError|PermissionDeniedError|APIConnectionError|"
    r"authentication failed|invalid (?:x-api-key|api key)|(?:network|connection) error|"
    r"insufficient (?:balance|credits?)|credit balance (?:is )?too low|"
    r"(?:status code|error code|http)[: ]+(?:401|402|403)\b",
    re.IGNORECASE,
)


def stop_for_fault(error: str | None, turns: Sequence[ModelTurn], model: str) -> str | None:
    """Return the original stop-class error from this select or its model ledger."""
    for turn in turns:
        if turn.model != model:
            return f"unauthorized model in llm.jsonl: {turn.model}"
        if turn.purpose != "retrieve" or turn.run != turns[0].run:
            return f"unexpected run in select ledger delta: {turn.model_dump_json()}"
        if turn.error and STOP_ERRORS.search(turn.error):
            return turn.error
    if error and STOP_ERRORS.search(error):
        return error
    return None

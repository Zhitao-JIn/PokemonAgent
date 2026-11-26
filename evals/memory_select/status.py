"""Translate recorded background reads into scoring observations."""

from collections.abc import Sequence

from pokemon_agent.direct.trace import ParsedEvent
from pokemon_agent.direct.trace.content import ReadSelectionContent
from pokemon_agent.schemas.harness.communication import RetrievedNote

from .schemas import FaultCode, NoteIdentity, Observation, SelectionStatus
from .sources import parse_sources


def classify_status(selection: ReadSelectionContent) -> tuple[SelectionStatus, FaultCode | None]:
    """Classify one parsed READ_SELECTION entry; a memory gap takes precedence."""
    if selection.memory_gap:
        return "fault", "transport"
    if selection.error:
        return "fault", "module"
    return ("ok" if selection.selected_ids else "empty"), None


def build_observation(
    event: ParsedEvent,
    notes: Sequence[RetrievedNote],
    *,
    library_notes: Sequence[NoteIdentity] = (),
) -> Observation:
    """Build an observation from a parsed READ_SELECTION and its returned notes.

    Filtered IDs can be resolved using known library identities. An unresolved ID
    is kept as recorded. A parsed event with a different content type raises ValueError.
    """
    selection = event.content
    if not isinstance(selection, ReadSelectionContent):
        raise ValueError(f"expected READ_SELECTION, got {event.kind!r}")
    status, fault_code = classify_status(selection)
    keys_by_id = {note.id: note.key for note in library_notes}
    filtered_ids = selection.filtered_ids or ()
    return Observation(
        selected_keys=[note.scope or note.id for note in notes],
        selected_sources={
            note.id: sources
            for note in notes
            if note.scope is None
            and note.id.startswith("wiki/")
            and (sources := parse_sources(note.text)) is not None
        },
        filtered_keys=[keys_by_id.get(note_id, note_id) for note_id in filtered_ids],
        status=status,
        fault_code=fault_code,
    )

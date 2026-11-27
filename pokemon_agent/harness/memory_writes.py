"""Run-scoped memory write orchestration and task transcript recovery."""

from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic import ValidationError

from pokemon_agent.direct.interface import MemlabToolPort, TraceToolPort
from pokemon_agent.mcpclient import McpToolError, McpTransportError
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToMemlabToolIngestReq,
    FromHarnessToMemlabToolUnitsNoteReq,
    FromHarnessToTraceToolAppendWriteActReq,
    FromHarnessToTraceToolAppendWriteEpisodeReq,
    FromHarnessToTraceToolAppendWriteRunReq,
    FromHarnessToTraceToolAppendWriteTaskReq,
)
from pokemon_agent.schemas.memory import EpisodeMemory, RunMemory, TaskMemory

WriteNoteTrace = (
    FromHarnessToTraceToolAppendWriteTaskReq
    | FromHarnessToTraceToolAppendWriteEpisodeReq
    | FromHarnessToTraceToolAppendWriteRunReq
)
WriteErrors = (McpToolError, McpTransportError, ValidationError)


@dataclass
class PendingActs:
    """Hold the unconfirmed suffix of a task transcript in step order."""

    entries: list[FromHarnessToTraceToolAppendWriteActReq] = field(default_factory=list)

    def write(
        self,
        memlab: MemlabToolPort,
        trace: TraceToolPort,
        campaign_id: str,
        entry: FromHarnessToTraceToolAppendWriteActReq,
    ) -> None:
        """After the first failed write, hold later steps until task settlement."""
        if self.entries:
            self.entries.append(entry)
            trace.append(entry.model_copy(update={"write_deferred": True}))
            return
        errors = _attempt(lambda: _ingest(memlab, campaign_id, entry))
        if errors:
            self.entries.append(entry)
        trace.append(entry.model_copy(update={"write_errors": errors}))

    def flush(self, memlab: MemlabToolPort, trace: TraceToolPort, campaign_id: str) -> None:
        """Try the pending suffix in order once at task settlement and record remaining gaps."""
        pending, self.entries = self.entries, []
        for entry in pending:
            errors = _attempt(lambda entry=entry: _ingest(memlab, campaign_id, entry))
            trace.append(
                entry.model_copy(
                    update={
                        "write_errors": errors,
                        "memory_gap": bool(errors),
                        "write_recovery": True,
                    }
                )
            )


def _attempt(write: Callable[[], list[str]]) -> list[str]:
    try:
        return write()
    except WriteErrors as error:
        return [type(error).__name__]


def _ingest(
    memlab: MemlabToolPort, campaign_id: str, entry: FromHarnessToTraceToolAppendWriteActReq
) -> list[str]:
    result = memlab.ingest(
        FromHarnessToMemlabToolIngestReq(campaign_id=campaign_id, acts=[entry.entry])
    )
    if result.stored + result.existing == 1 and not result.rejected:
        return []
    return [f"{item.id}: {item.code}: {item.message}" for item in result.rejected] or [
        "incomplete event ingest"
    ]


def write_note(
    memlab: MemlabToolPort,
    trace: TraceToolPort,
    campaign_id: str,
    memory: TaskMemory | EpisodeMemory | RunMemory,
    entry: WriteNoteTrace,
) -> str | None:
    """Submit a settled unit, retry once on a service error, and record the outcome."""
    request = FromHarnessToMemlabToolUnitsNoteReq(campaign_id=campaign_id, memory=memory)

    def submit() -> list[str]:
        memlab.units_note(request)
        return []

    initial_errors = _attempt(submit)
    final_errors = _attempt(submit) if initial_errors else []
    trace.append(
        entry.model_copy(
            update={
                "write_errors": initial_errors + final_errors,
                "memory_gap": bool(final_errors),
            }
        )
    )
    return final_errors[0] if final_errors else None

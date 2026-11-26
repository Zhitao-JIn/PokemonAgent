"""Classify successful reads and failures using the recorded selection event."""

from pathlib import Path

import pytest
from _harness_fixtures.harness import build_fake
from pydantic import ValidationError

from evals.memory_select import (
    FaultCode,
    Observation,
    SelectionStatus,
    build_observation,
    classify_status,
)
from pokemon_agent.direct.trace import parse
from pokemon_agent.direct.trace.content import ReadSelectionContent
from pokemon_agent.harness.memory_reads import BackgroundScope, retrieve_background
from pokemon_agent.mcpclient import McpToolError, McpTransportError, MemlabTool
from pokemon_agent.mcpclient.memlab_tool import NoteText, RetrieveResult
from pokemon_agent.schemas.harness.communication import RetrievedNote, TraceMeta
from tests._harness_fixtures.memlab import FakeMemlabMcpTool

META: TraceMeta = {"source": "pc0", "episode_id": "e", "task_id": "t", "step": 1}


class FailingMemlab(FakeMemlabMcpTool):
    """Inject a failure at the same seam as the remote MCP client."""

    def __init__(self, failure: type[McpTransportError | McpToolError | ValidationError]) -> None:
        super().__init__()
        self.failure = failure

    def agent_retrieve(self, task: str, instructions: str = "") -> RetrieveResult:
        if self.failure is ValidationError:
            return RetrieveResult.model_validate_json("{}")
        raise self.failure("injected read failure")


@pytest.mark.parametrize(
    ("script", "expected", "fault_code", "selected"),
    [
        ([], "empty", None, []),
        (["hint"], "ok", None, ["hint"]),
        (["missing"], "fault", "module", []),
        (["hint", "missing"], "fault", "module", ["hint"]),
    ],
)
def test_selection_status_uses_trace_even_when_the_read_returns_notes(
    tmp_path: Path,
    script: list[str],
    expected: SelectionStatus,
    fault_code: FaultCode | None,
    selected: list[str],
) -> None:
    hint = NoteText(id="hint", scope="", title="Hint", description="Read a sign", text="Sign")
    remote = FakeMemlabMcpTool(script, {"hint": hint})
    trace = build_fake(tmp_path).trace

    notes = retrieve_background(
        MemlabTool(remote),
        trace,
        level="task",
        scope=BackgroundScope("c", "r", "e", "t"),
        situation="Read the sign",
        max_notes=2,
        meta=META,
    )
    [event] = [parse(item) for item in trace.read_events()]
    observation = build_observation(event, notes)

    assert event.kind == "read_selection"
    assert isinstance(event.content, ReadSelectionContent)
    assert event.content.memory_gap is False
    assert classify_status(event.content) == (expected, fault_code)
    assert observation.status == expected
    assert observation.fault_code == fault_code
    assert observation.selected_keys == selected
    assert observation.filtered_keys == []
    assert observation.selected_sources == {}


@pytest.mark.parametrize("failure", [McpTransportError, McpToolError, ValidationError])
def test_a_memory_gap_is_a_transport_fault_even_with_no_notes(
    tmp_path: Path, failure: type[McpTransportError | McpToolError | ValidationError]
) -> None:
    trace = build_fake(tmp_path).trace
    remote = FailingMemlab(failure)

    notes = retrieve_background(
        MemlabTool(remote),
        trace,
        level="task",
        scope=BackgroundScope("c", "r", "e", "t"),
        situation="Read the sign",
        max_notes=2,
        meta=META,
    )
    [event] = [parse(item) for item in trace.read_events()]
    observation = build_observation(event, notes)

    assert notes == []
    assert isinstance(event.content, ReadSelectionContent)
    assert event.content.memory_gap
    assert event.content.error is not None
    assert event.content.error.startswith(failure.__name__ + ":")
    assert observation.status == "fault"
    assert observation.fault_code == "transport"
    assert observation.selected_keys == []


def test_observation_retains_only_wiki_sources(tmp_path: Path) -> None:
    source = "units/campaign/c/run/r/episode/e/task/earlier/note.md"
    note_text = {
        "wiki/route.md": f"## Sources\n- /memories/{source}\n",
        "wiki/header-only.md": "## Sources\n",
        "wiki/no-section.md": "# Route",
        "hint": f"## Sources\n{source}",
    }
    remote = FakeMemlabMcpTool(
        tuple(note_text),
        {
            key: NoteText(id=key, scope=None, title=key, description="", text=text)
            for key, text in note_text.items()
        },
    )
    trace = build_fake(tmp_path).trace

    notes = retrieve_background(
        MemlabTool(remote),
        trace,
        level="task",
        scope=BackgroundScope("c", "r", "e", "t"),
        situation="Read the sign",
        max_notes=4,
        meta=META,
    )
    [event] = [parse(raw) for raw in trace.read_events()]
    observation = build_observation(event, notes)

    assert all(isinstance(note, RetrievedNote) and note.memory is None for note in notes)
    assert observation.selected_keys == list(note_text)
    assert observation.selected_sources == {"wiki/route.md": [source], "wiki/header-only.md": []}


def test_observation_reads_legacy_json_without_sources() -> None:
    observation = Observation.model_validate_json(
        '{"selected_keys": ["hint"], "filtered_keys": [], "status": "ok", "fault_code": null}'
    )

    assert observation.selected_sources == {}

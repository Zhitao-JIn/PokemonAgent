"""Drive transport, response, and note failures through production trace classification."""

from pathlib import Path

import pytest

from evals.memory_select import build_observation
from evals.memory_select.faults import FaultRemote, FaultScenario
from evals.memory_select.metrics import mrr_at_k, recall_at_k
from evals.memory_select.schemas import FaultCode, SelectReference
from pokemon_agent.direct.trace import TraceTool, parse
from pokemon_agent.harness.memory_reads import BackgroundScope, retrieve_background
from pokemon_agent.mcpclient import MemlabTool


@pytest.mark.parametrize(
    ("scenario", "fault_code", "error_text"),
    [
        ("unreachable", "transport", "injected module unreachable"),
        ("select_error", "module", "injected selection error"),
        ("invalid_note", "module", "note.md"),
    ],
)
def test_pc0_injected_fault_is_distinct_from_empty_and_excluded_from_metrics(
    tmp_path: Path,
    scenario: FaultScenario,
    fault_code: FaultCode,
    error_text: str,
) -> None:
    trace = TraceTool.build(trace_root=tmp_path)
    reference = SelectReference(
        must_select=["campaign/main/run/shared-run"],
        acceptable=[],
        must_not_select=[],
        rationale="compare faults against a required answer",
        empty_expected=False,
    )

    notes = retrieve_background(
        MemlabTool(FaultRemote(scenario)),
        trace,
        level="run",
        scope=BackgroundScope("main", "current"),
        situation="Find the route",
        max_notes=3,
        meta={"source": "pc0", "episode_id": "", "task_id": "t", "step": 1},
    )
    [event] = trace.read_events()
    observation = build_observation(parse(event), notes)

    assert observation.status == "fault"
    assert observation.fault_code == fault_code
    assert error_text in event.content
    assert recall_at_k(observation, reference, 3) is None
    assert mrr_at_k(observation, reference, 3) is None

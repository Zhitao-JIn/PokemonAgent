"""The planning entry points carry the note once and record its use."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from _harness_fixtures.harness import GOAL, build_fake, every

from pokemon_agent.direct.brain_tool import Decomposer, Planner
from pokemon_agent.direct.trace import NoteReadContent, parse
from pokemon_agent.harness.note_view import NoteView
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolDecomposeReq,
    FromHarnessToBrainToolDecomposeResp,
    FromHarnessToBrainToolPlanOnceReq,
    FromHarnessToBrainToolPlanOnceResp,
)
from pokemon_agent.schemas.harness.domain import ExternalNote, TraceKind


class Source:
    def __init__(self, note: ExternalNote | None) -> None:
        self.note = note
        self.reads = 0

    def read(self) -> ExternalNote | None:
        self.reads += 1
        return self.note


@pytest.mark.parametrize("visible", [True, False])
def test_each_planning_call_reads_once_without_an_extra_round(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, visible: bool
) -> None:
    note = ExternalNote(
        note_id="n1",
        text="external hint",
        scope="run",
        run_id="r1" if visible else "other",
        episode_id=None,
        expires_at=datetime(2026, 11, 21, tzinfo=UTC),
    )
    source = Source(note)
    view = NoteView(source, lambda: datetime(2026, 11, 20, tzinfo=UTC))
    fake = build_fake(tmp_path, note_view=view, task=every(1), episode=every(1), run=every(1))
    inputs: list[tuple[str, str]] = []
    plan, decompose = Planner.plan, Decomposer.decompose

    def capture_plan(
        self: Planner, req: FromHarnessToBrainToolPlanOnceReq
    ) -> FromHarnessToBrainToolPlanOnceResp:
        inputs.append(("run", req.human_note))
        return plan(self, req)

    def capture_decompose(
        self: Decomposer, req: FromHarnessToBrainToolDecomposeReq
    ) -> FromHarnessToBrainToolDecomposeResp:
        inputs.append(("episode", req.human_note))
        return decompose(self, req)

    monkeypatch.setattr(Planner, "plan", capture_plan)
    monkeypatch.setattr(Decomposer, "decompose", capture_decompose)

    fake.harness.run("r1", [GOAL])

    assert {layer for layer, _ in inputs} == {"run", "episode"}
    assert source.reads == len(inputs)
    assert all(text == (note.text if visible else "") for _, text in inputs)
    events = fake.trace.read_events({"run_id": "r1"})
    verdicts = [
        event
        for event in events
        if event.kind in (TraceKind.PLAN_VERDICT, TraceKind.DECOMPOSE_VERDICT)
    ]
    assert len(verdicts) == len(inputs)
    assert all(json.loads(event.content)["planning_round"] == "1" for event in verdicts)
    reads = [parse(event) for event in events if event.kind == TraceKind.NOTE_READ]
    assert len(reads) == (len(inputs) if visible else 0)
    for read, (layer, _) in zip(reads, inputs, strict=False):
        assert read.content == NoteReadContent(note_id="n1", scope="run", layer=layer)
    if visible:
        relevant = [
            event.kind
            for event in events
            if event.kind
            in {
                TraceKind.NOTE_READ,
                TraceKind.PLAN_CALL,
                TraceKind.DECOMPOSE_CALL,
            }
        ]
        assert relevant[::2] == [TraceKind.NOTE_READ] * len(inputs)

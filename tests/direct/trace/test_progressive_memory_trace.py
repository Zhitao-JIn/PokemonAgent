"""Progressive selection and expansion trace accounts roundtrip strictly."""

import json

import pytest
from pydantic import ValidationError

from pokemon_agent.direct.trace.parse import MODEL_CALL_KINDS, parse
from pokemon_agent.schemas.harness import TraceEvent, TraceKind


def _event(kind: str, content: dict[str, object]) -> TraceEvent:
    return TraceEvent(
        uuid="event-1",
        seq=1,
        kind=kind,
        type="memory_io",
        started_at=1.0,
        ended_at=2.0,
        meta=json.dumps({"source": "test", "run_id": "r", "episode_id": "e", "step": 1}),
        content=json.dumps(content),
    )


def test_progressive_call_kind_is_a_model_call_account() -> None:
    assert TraceKind.SELECT_EXPANSION_CALL in MODEL_CALL_KINDS


@pytest.mark.parametrize(
    ("kind", "content"),
    [
        (
            TraceKind.READ_SELECTION,
            {
                "purpose": "task.background",
                "round": 1,
                "catalog_count": 3,
                "selected_ids": ["r1"],
                "reason": "relevant",
                "source": "progressive",
            },
        ),
        (
            TraceKind.READ_EXPANSION,
            {"ids": ["r1"], "returned_count": 1, "missing_count": 0, "body_characters": 8},
        ),
    ],
)
def test_progressive_audit_accounts_parse_into_strict_models(kind, content) -> None:
    parsed = parse(_event(kind, content))
    assert parsed.kind == kind

    with pytest.raises(ValidationError):
        parse(_event(kind, {**content, "unexpected": "field"}))

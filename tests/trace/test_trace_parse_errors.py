"""Malformed event files fail with the path needed to locate the record."""

from __future__ import annotations

from pathlib import Path

import pytest

from pokemon_agent.trace import LocalTrace, TraceEventParseError


def test_malformed_event_json_raises_with_its_path(tmp_path: Path) -> None:
    path = tmp_path / "broken.json"
    path.write_text("{", encoding="utf-8")

    with pytest.raises(TraceEventParseError) as caught:
        LocalTrace(root=tmp_path).read_events()

    assert caught.value.path == path
    assert str(path) in str(caught.value)

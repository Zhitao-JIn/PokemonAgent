"""Exercise the file mailbox through its public read method."""

import json
import logging
from datetime import UTC
from pathlib import Path

import pytest

from pokemon_agent.direct.note_tool import NoteTool


def _payload() -> dict[str, object]:
    return {
        "note_id": "n1",
        "text": "private note",
        "scope": "episode",
        "run_id": "r1",
        "episode_id": "ep1",
        "expires_at": "2027-01-01T00:00:00Z",
    }


def test_missing_note_and_unpublished_temp_are_silent(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (tmp_path / "note.json.tmp").write_text(json.dumps(_payload()), encoding="utf-8")

    assert NoteTool(str(tmp_path)).read() is None
    assert not caplog.records


def test_reads_published_note(tmp_path: Path) -> None:
    (tmp_path / "note.json").write_text(json.dumps(_payload()), encoding="utf-8")

    note = NoteTool(str(tmp_path)).read()

    assert note is not None
    assert note.note_id == "n1" and note.text == "private note"
    assert note.episode_id == "ep1" and note.expires_at.tzinfo == UTC


@pytest.mark.parametrize("problem", ["json", "missing", "extra", "naive", "utf8", "io"])
def test_unreadable_note_warns_once_without_disclosing_text(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, problem: str
) -> None:
    path = tmp_path / "note.json"
    data = _payload()
    match problem:
        case "json":
            path.write_text("{private note", encoding="utf-8")
        case "missing":
            del data["episode_id"]
        case "extra":
            data["unexpected"] = True
        case "naive":
            data["expires_at"] = "2027-01-01T00:00:00"
        case "utf8":
            path.write_bytes(bytes([255]))
        case "io":
            path.mkdir()
    if not path.exists():
        path.write_text(json.dumps(data), encoding="utf-8")

    assert NoteTool(str(tmp_path)).read() is None
    assert len(caplog.records) == 1
    assert caplog.records[0].levelno == logging.WARNING
    assert "private note" not in caplog.text

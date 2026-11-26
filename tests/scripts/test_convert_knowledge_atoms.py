"""The one-time converter preserves bytes, and a repeat leaves files alone."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pokemon_agent.knowledge.atom_format import parse_atom, sidecar_path
from scripts.convert_knowledge_atoms import convert_corpus

CATCH = "975b211879254c41b3b17cf57d62e3b3"
OLD_HEADING = "## 判成功要看的证据"
NEW_HEADING = "**判成功要看的证据**"


def _legacy_atom(path: Path, text: str, newline: str = "\n") -> bytes:
    metadata = {
        "source": "guide.md",
        "topic": "guide",
        "scene": ["walk"],
        "overlay": [],
        "action": ["read"],
        "evidence": ["Text appears"],
        "verified": "unverified",
        "origin": [],
    }
    header = json.dumps({"uuid": path.stem, "metadata": metadata, "payload": {}})
    data = f"---\n{header}\n---\n{text}".replace("\n", newline).encode()
    path.write_bytes(data)
    return data


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_converter_preserves_exact_body_and_applies_only_approved_heading(
    tmp_path, newline
) -> None:
    ordinary = tmp_path / ("a" * 32 + ".md")
    exception = tmp_path / f"{CATCH}.md"
    ordinary_text = "## Guide\n\nExamine a sign.  \n"
    catch_text = f"## Catching\n\n{OLD_HEADING}\n\nCheck for the result.\n"
    _legacy_atom(ordinary, ordinary_text, newline)
    _legacy_atom(exception, catch_text, newline)

    assert convert_corpus(tmp_path) == 2

    assert parse_atom(ordinary).body == ordinary_text.split("\n", 1)[1].replace("\n", newline)
    approved_body = catch_text.split("\n", 1)[1].replace(OLD_HEADING, NEW_HEADING)
    assert parse_atom(exception).body == approved_body.replace("\n", newline)
    assert parse_atom(ordinary).evidence == ["Text appears"]
    after = {path: path.read_bytes() for path in tmp_path.iterdir()}
    with pytest.raises(ValueError, match="legacy corpus"):
        convert_corpus(tmp_path)
    assert after == {path: path.read_bytes() for path in tmp_path.iterdir()}


def test_converter_validates_all_inputs_before_writing(tmp_path) -> None:
    valid = tmp_path / ("a" * 32 + ".md")
    invalid = tmp_path / ("b" * 32 + ".md")
    original = _legacy_atom(valid, "## Guide\nCheck a sign.")
    broken = _legacy_atom(invalid, "## Guide\n### Unapproved heading\nBody")

    with pytest.raises(ValueError, match=invalid.name):
        convert_corpus(tmp_path)
    assert valid.read_bytes() == original
    assert invalid.read_bytes() == broken
    assert not sidecar_path(valid).exists()
    assert not sidecar_path(invalid).exists()


def test_converter_rejects_reserved_metadata_keys_before_writing(tmp_path) -> None:
    path = tmp_path / ("a" * 32 + ".md")
    raw = _legacy_atom(path, "## Guide\nRead a sign.")
    malformed = raw.replace(b'"metadata": {', b'"metadata": {"title": "unexpected", ')
    path.write_bytes(malformed)

    with pytest.raises(ValueError, match=f"{path.name}: unexpected or missing"):
        convert_corpus(tmp_path)

    assert path.read_bytes() == malformed
    assert not sidecar_path(path).exists()

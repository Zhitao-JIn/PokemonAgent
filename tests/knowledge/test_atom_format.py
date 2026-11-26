"""The searchable header and the prompt body use the same atom parser."""

from __future__ import annotations

import hashlib

import pytest

from pokemon_agent.knowledge.atom_format import (
    parse_atom,
    read_atom,
    render_search_text,
    sidecar_path,
    strip_search_header,
)
from pokemon_agent.schemas.memory.datastore.knowledge_atom import Atom
from tests._doubles.knowledge import write_test_atom


def _record() -> Atom:
    return Atom(
        uuid="a" * 32,
        title="Original title",
        topic="guide",
        source="sources/guide.md",
        scene=["walk"],
        overlay=[],
        action=["observe", "read"],
        evidence=["dialog appears", "map changes"],
        verified="unverified",
        origin=[],
        body="\r\nOriginal body.\r\n",
    )


def test_atom_round_trips_search_tags_and_preserves_prompt_and_hash(tmp_path) -> None:
    atom = _record()
    path = write_test_atom(tmp_path / f"{atom.uuid}.md", atom)

    read = read_atom(path)
    rendered = render_search_text(atom)
    header, body = strip_search_header(read.markdown.decode())

    assert read.atom == atom
    assert (
        read.sha256
        == hashlib.sha256(path.read_bytes() + sidecar_path(path).read_bytes()).hexdigest()
    )
    assert read.markdown.decode() == rendered + "\n\n" + atom.body
    assert header.scene == ["walk"]
    assert header.action == ["observe", "read"]
    assert header.evidence == ["dialog appears", "map changes"]
    assert body == atom.body
    assert read.atom.prompt_text == "## Original title\n\r\nOriginal body.\r\n"
    assert b"sources/guide.md" not in read.markdown
    assert b'"topic"' not in read.sidecar


@pytest.mark.parametrize(
    ("fragment", "replacement"),
    [
        (b"## Original title", b"\xef\xbb\xbf## Original title"),
        (b"## Original title", b"\n## Original title"),
        (b"Original body.", b"## Second heading"),
        (b" | overlay: ", b""),
        (b"observe read", b"observe  read"),
    ],
)
def test_parser_rejects_invalid_chunk_shapes(tmp_path, fragment, replacement) -> None:
    atom = _record()
    path = write_test_atom(tmp_path / f"{atom.uuid}.md", atom)
    path.write_bytes(path.read_bytes().replace(fragment, replacement))

    with pytest.raises(ValueError):
        parse_atom(path)


def test_parser_requires_the_in_sync_sidecar(tmp_path) -> None:
    atom = _record()
    path = write_test_atom(tmp_path / f"{atom.uuid}.md", atom)
    metadata = sidecar_path(path)
    metadata.write_bytes(metadata.read_bytes().replace(atom.uuid.encode(), b"b" * 32))

    with pytest.raises(ValueError, match="UUID must match"):
        parse_atom(path)

    metadata.unlink()
    with pytest.raises(FileNotFoundError):
        parse_atom(path)

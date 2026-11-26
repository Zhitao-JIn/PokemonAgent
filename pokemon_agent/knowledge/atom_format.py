"""Read and write the shared static knowledge atom format."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import NamedTuple

from pokemon_agent.schemas.memory.datastore.knowledge_atom import Atom, AtomSidecar, SearchHeader

_TAG_LINE = re.compile(r"> topic: ([^|]*) \| scene: ([^|]*) \| overlay: ([^|]*) \| action: ([^|]*)")
_EVIDENCE_PREFIX = "> evidence: "


class AtomFiles(NamedTuple):
    """Exact bytes and parsed contents of a paired atom."""

    atom: Atom
    markdown: bytes
    sidecar: bytes

    @property
    def sha256(self) -> str:
        """Hash Markdown followed by the sidecar, retaining original bytes."""
        digest = hashlib.sha256(self.markdown)
        digest.update(self.sidecar)
        return digest.hexdigest()


def sidecar_path(path: Path) -> Path:
    """Return the sidecar path for a Markdown atom."""
    return path.with_suffix(".meta.json")


def split_title(text: str) -> tuple[str, str]:
    """Split a first-line level-two title from the exact Markdown suffix."""
    heading, separator, body = text.partition("\n")
    if not separator or not heading.startswith("## ") or not heading[3:].strip():
        raise ValueError("expected a nonempty ## title on the first line")
    return heading[3:], body


def _validate_header(header: SearchHeader) -> None:
    """Reject separators that cannot round-trip in the fixed header."""
    values = [header.title, *header.scene, *header.overlay, *header.action, *header.evidence]
    if any(not value.strip() or value.splitlines(keepends=True) != [value] for value in values):
        raise ValueError("title and tag values must be nonempty single lines")
    if any(
        re.search(r"\s|\|", value) for value in (*header.scene, *header.overlay, *header.action)
    ):
        raise ValueError("scene, overlay and action values cannot contain whitespace or |")
    if any("\uff1b" in value for value in header.evidence):
        raise ValueError("evidence values cannot contain the evidence separator")


def render_search_text(atom: SearchHeader) -> str:
    """Render the title and two searchable tag lines."""
    _validate_header(atom)
    return "\n".join(
        (
            f"## {atom.title}",
            f"> topic: {atom.topic} | scene: {' '.join(atom.scene)}"
            f" | overlay: {' '.join(atom.overlay)} | action: {' '.join(atom.action)}",
            _EVIDENCE_PREFIX + "\uff1b".join(atom.evidence),
        )
    )


def strip_search_header(chunk_text: str) -> tuple[SearchHeader, str]:
    """Return the validated search header and exact remaining Markdown."""
    title, remainder = split_title(chunk_text)
    tags, _, remainder = remainder.partition("\n")
    evidence, separator, body = remainder.partition("\n\n")
    match = _TAG_LINE.fullmatch(tags)
    if not match or not separator or not evidence.startswith(_EVIDENCE_PREFIX):
        raise ValueError("expected the two knowledge tag lines and a blank separator")
    topic, scene, overlay, action = match.groups()
    phrases = evidence.removeprefix(_EVIDENCE_PREFIX)
    header = SearchHeader(
        title=title,
        topic=topic,
        scene=scene.split(),
        overlay=overlay.split(),
        action=action.split(),
        evidence=phrases.split("\uff1b") if phrases else [],
    )
    if chunk_text != render_search_text(header) + "\n\n" + body:
        raise ValueError("knowledge search header must use the canonical format")
    if any(line.startswith("#") for line in body.splitlines()):
        raise ValueError("only the first line may begin with #")
    return header, body


def read_atom(path: Path) -> AtomFiles:
    """Read both files, rejecting malformed content and sidecar UUID mismatches."""
    markdown = path.read_bytes()
    sidecar = sidecar_path(path).read_bytes()
    header, body = strip_search_header(markdown.decode("utf-8"))
    metadata = AtomSidecar.model_validate_json(sidecar)
    if path.name != f"{metadata.uuid}.md":
        raise ValueError(f"sidecar UUID must match the filename (expected {metadata.uuid}.md)")
    atom = Atom(**header.model_dump(), **metadata.model_dump(), body=body)
    return AtomFiles(atom, markdown, sidecar)


def parse_atom(path: Path) -> Atom:
    """Read one static knowledge atom from its Markdown and sidecar."""
    return read_atom(path).atom


def render_atom(atom: Atom) -> tuple[bytes, bytes]:
    """Serialize an atom and its sidecar with deterministic UTF-8 bytes."""
    markdown = render_search_text(atom) + "\n\n" + atom.body
    strip_search_header(markdown)
    sidecar = AtomSidecar.model_validate(atom.model_dump(include=set(AtomSidecar.model_fields)))
    return markdown.encode("utf-8"), (sidecar.model_dump_json(indent=2) + "\n").encode("utf-8")

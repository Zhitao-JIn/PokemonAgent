"""Convert the legacy static knowledge corpus once, retaining Markdown bytes."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import NamedTuple

from pokemon_agent.knowledge.atom_format import read_atom, render_atom, sidecar_path, split_title
from pokemon_agent.schemas.memory.datastore.knowledge_atom import Atom

_CORPUS = Path(__file__).resolve().parents[1] / "memory/knowledge_memory"
_HEADING_CHANGES = {
    "975b211879254c41b3b17cf57d62e3b3": (
        "## 判成功要看的证据",
        "**判成功要看的证据**",
    ),
}


class Conversion(NamedTuple):
    """A fully checked replacement and its original bytes."""

    path: Path
    original: bytes
    atom: Atom
    markdown: bytes
    sidecar: bytes


def _adjust_body(uuid: str, body: str) -> str:
    """Apply the one approved heading format adjustment."""
    if uuid not in _HEADING_CHANGES:
        return body
    old, new = _HEADING_CHANGES[uuid]
    lines = body.splitlines(keepends=True)
    matches = [index for index, line in enumerate(lines) if line.rstrip("\r\n") == old]
    if len(matches) != 1:
        raise ValueError(f"{uuid}: expected the approved secondary heading once")
    index = matches[0]
    lines[index] = lines[index].replace(old, new)
    return "".join(lines)


def _prepare(path: Path) -> Conversion:
    """Prepare a legacy atom without mutating the corpus."""
    raw = path.read_bytes()
    opening, header, text = re.split(rb"^---\r?\n", raw, maxsplit=2, flags=re.MULTILINE)
    if opening:
        raise ValueError("expected the legacy frontmatter")
    envelope = json.loads(header)
    if (
        not isinstance(envelope, dict)
        or set(envelope) != {"uuid", "metadata", "payload"}
        or not isinstance(envelope["metadata"], dict)
        or envelope["payload"] != {}
    ):
        raise ValueError("expected legacy UUID, metadata and empty payload")
    metadata = envelope["metadata"]
    if set(metadata) != set(Atom.model_fields) - {"uuid", "title", "body"}:
        raise ValueError("unexpected or missing legacy atom metadata fields")
    if envelope["uuid"] != path.stem:
        raise ValueError("legacy UUID must match the filename")
    title, body = split_title(text.decode("utf-8"))
    title = title.removesuffix("\r")
    expected_body = _adjust_body(path.stem, body)
    atom = Atom(uuid=path.stem, title=title, body=expected_body, **metadata)
    markdown, sidecar = render_atom(atom)
    if markdown.split(b"\n", 4)[4] != expected_body.encode("utf-8"):
        raise ValueError("serialized body differs from the approved original bytes")
    fields = atom.model_dump(exclude={"uuid", "title", "body"})
    if fields != metadata:
        raise ValueError("metadata differs from the legacy values")
    return Conversion(path, raw, atom, markdown, sidecar)


def convert_corpus(directory: Path) -> int:
    """Convert all legacy files. Reject a repeat or mixed run before writing."""
    paths = sorted(directory.glob("*.md"))
    if not paths:
        raise ValueError(f"no knowledge atoms found in {directory}")
    if any(directory.glob("*.meta.json")):
        raise ValueError("expected a legacy corpus without existing sidecars")
    conversions = []
    for path in paths:
        try:
            conversions.append(_prepare(path))
        except (OSError, ValueError) as error:
            raise ValueError(f"{path.name}: {error}") from error
    _write_conversions(conversions)
    return len(conversions)


def _write_conversions(conversions: list[Conversion]) -> None:
    """Restore original bytes if the conversion fails during a write."""
    markdown_written = []
    sidecars_created = []
    try:
        for conversion in conversions:
            metadata_path = sidecar_path(conversion.path)
            with metadata_path.open("xb") as handle:
                sidecars_created.append(metadata_path)
                handle.write(conversion.sidecar)
            markdown_written.append(conversion)
            conversion.path.write_bytes(conversion.markdown)
        for conversion in conversions:
            files = read_atom(conversion.path)
            if files != (conversion.atom, conversion.markdown, conversion.sidecar):
                raise ValueError(f"{conversion.path.name}: written atom differs from conversion")
    except (OSError, ValueError):
        for conversion in reversed(markdown_written):
            conversion.path.write_bytes(conversion.original)
        for path in reversed(sidecars_created):
            path.unlink()
        raise


def main() -> int:
    """Run the one-time conversion on an explicit or repository corpus."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--knowledge-dir", type=Path, default=_CORPUS)
    args = parser.parse_args()
    try:
        count = convert_corpus(args.knowledge_dir)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Converted {count} knowledge atoms.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

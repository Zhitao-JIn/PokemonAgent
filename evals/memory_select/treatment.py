"""Identify a frozen note tree and verify the changes allowed in a wiki treatment."""

from collections.abc import Mapping
from hashlib import sha256


class InvalidTreatment(ValueError):
    """The frozen treatment tree differs from its baseline outside the allowed edits."""


def tree_hash(files: Mapping[str, str]) -> str:
    """Hash all paths and UTF-8 contents in sorted path order."""
    combined = sha256()
    for path, text in sorted(files.items()):
        digest = sha256(text.encode("utf-8")).hexdigest()
        combined.update(f"{path}\n{digest}\n".encode())
    return combined.hexdigest()


def wiki_hash(files: Mapping[str, str]) -> str:
    """Hash all wiki pages, returning 'none' for a tree without pages."""
    pages = {path: text for path, text in files.items() if path.startswith("wiki/")}
    return tree_hash(pages) if pages else "none"


def verify_treatment(base_files: Mapping[str, str], treatment_files: Mapping[str, str]) -> None:
    """Allow added wiki pages and changes to the existing index, or raise with all paths."""
    removed = base_files.keys() - treatment_files.keys()
    added = treatment_files.keys() - base_files.keys()
    modified = {
        path
        for path in base_files.keys() & treatment_files.keys()
        if path != "index.md" and base_files[path] != treatment_files[path]
    }
    invalid = removed | modified | {path for path in added if not path.startswith("wiki/")}
    if invalid:
        raise InvalidTreatment("unexpected treatment changes: " + ", ".join(sorted(invalid)))

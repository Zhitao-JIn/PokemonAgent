"""Read wiki source paths and match unit paths to evaluation keys."""

import re

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


def parse_sources(text: str) -> list[str] | None:
    """Return source paths outside code fences, or None if the section is absent."""
    fence = ""
    sources: list[str] | None = None
    for line in text.splitlines():
        marker = _FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = ""
        elif marker:
            fence = marker[1]
        elif sources is None:
            if line.rstrip() == "## Sources":
                sources = []
        elif line.startswith(("# ", "## ")):
            break
        elif line.strip():
            path = line.strip().removeprefix("- ").strip().strip("`").removeprefix("/memories/")
            if path:
                sources.append(path)
    return sources


def source_key(path: str) -> str:
    """Use the scope key for a unit note and preserve other note IDs."""
    if path.startswith("units/") and path.endswith("/note.md"):
        return path.removeprefix("units/").removesuffix("/note.md")
    return path

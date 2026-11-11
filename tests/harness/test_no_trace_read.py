"""Harness implementation must not read trace events outside the two retained read ports."""

import ast
from pathlib import Path

ALLOWED_READ_EVENTS = {
    "pokemon_agent/harness/reviewing.py": "Companion line owns this reviewer trace reader.",
    "pokemon_agent/harness/run/harness.py": (
        "Public Harness.read_events delegates to TraceToolPort."
    ),
}


def _read_events_calls(path: Path, root: Path) -> list[str]:
    """Return source locations for AST calls whose method name is `read_events`."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return [
        f"{path.relative_to(root).as_posix()}:{node.lineno}"
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "read_events"
    ]


def test_harness_trace_reads_are_confined_to_the_allowlist() -> None:
    root = Path(__file__).resolve().parents[2]
    harness_root = root / "pokemon_agent" / "harness"
    calls = {
        path.relative_to(root).as_posix(): _read_events_calls(path, root)
        for path in harness_root.rglob("*.py")
    }
    actual = {path for path, locations in calls.items() if locations}
    allowed = set(ALLOWED_READ_EVENTS)

    assert not actual - allowed, {path: calls[path] for path in sorted(actual - allowed)}
    assert not allowed - actual, {
        path: ALLOWED_READ_EVENTS[path] for path in sorted(allowed - actual)
    }

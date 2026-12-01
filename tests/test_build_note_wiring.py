"""Verify build_real wires NoteTool or NullNoteSource from config."""

import json
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from pokemon_agent import build as assembly
from pokemon_agent.direct.note_tool import NoteTool
from pokemon_agent.harness.null_note_source import NullNoteSource

_BRAIN_TOOLS = (
    "chooser",
    "judger",
    "planner",
    "reflector",
    "decomposer",
    "summarizer",
    "run_summarizer",
    "task_summarizer",
)


@pytest.fixture
def stubbed_build_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[..., Path]:
    """Stub external MCP/LLM/graph factories so build_real runs offline without services."""
    tools = SimpleNamespace(**dict.fromkeys(_BRAIN_TOOLS, object()))

    monkeypatch.setattr(assembly, "load_env_file", lambda: None)
    monkeypatch.setattr(assembly.WorldMcpTool, "build", lambda *args, **kwargs: object())
    monkeypatch.setattr(assembly.MemlabTool, "build", lambda **kwargs: object())
    monkeypatch.setattr(assembly.TraceTool, "build", lambda **kwargs: SimpleNamespace())
    monkeypatch.setattr(assembly.BrainTool, "build", lambda **kwargs: tools)
    monkeypatch.setattr(assembly, "compile_task_graph", lambda: None)
    monkeypatch.setattr(assembly, "compile_episode_graph", lambda: None)
    monkeypatch.setattr(assembly, "compile_run_graph", lambda: None)
    monkeypatch.setattr(
        assembly,
        "assert_mcp_server_ready",
        lambda _url, service, *, require_ready=True: (
            {"knowledge": "available"} if service == "memlab" else {}
        ),
    )

    def make_overlay(**extra: Any) -> Path:
        data: dict[str, Any] = {
            "paths": {"runs_root": str(tmp_path)},
            "services": {"world_server_url": "http://w"},
            **extra,
        }
        path = tmp_path / "overlay.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    return make_overlay


def test_build_real_wires_note_tool_when_mailbox_path_configured(
    tmp_path: Path, stubbed_build_env: Callable[..., Path]
) -> None:
    """G5: Configuring note.mailbox_path wires NoteTool into both run and episode note_view."""
    mailbox = tmp_path / "mailbox"
    mailbox.mkdir(parents=True, exist_ok=True)
    (mailbox / "note.json").write_text(
        json.dumps(
            {
                "note_id": "n-build",
                "text": "from mailbox",
                "scope": "run",
                "run_id": "r1",
                "episode_id": None,
                "expires_at": "2099-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )

    harness, _ = assembly.build_real(stubbed_build_env(note={"mailbox_path": str(mailbox)}))

    assert harness.deps.episode.note_view is harness.deps.note_view
    assert isinstance(harness.deps.note_view._source, NoteTool)
    note = harness.deps.note_view.read("run", "r1", None)
    assert note is not None
    assert note.note_id == "n-build"
    assert note.text == "from mailbox"


@pytest.mark.parametrize("note_override", [None, {"mailbox_path": None}])
def test_build_real_wires_null_note_source_when_note_unconfigured(
    stubbed_build_env: Callable[..., Path],
    note_override: dict[str, None] | None,
) -> None:
    """G5: Default/null note config wires NullNoteSource into both run and episode note_view."""
    extra: dict[str, Any] = {} if note_override is None else {"note": note_override}

    harness, _ = assembly.build_real(stubbed_build_env(**extra))

    assert harness.deps.episode.note_view is harness.deps.note_view
    assert isinstance(harness.deps.note_view._source, NullNoteSource)
    assert harness.deps.note_view.read("run", "r1", None) is None

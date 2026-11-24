"""从 harness 信封、原生 MCP 字段及隔离导入验证门面。"""

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from _harness_fixtures.harness import GOAL, build_fake
from _harness_fixtures.memlab import FakeMemlabMcpTool

from pokemon_agent.direct.interface import MemlabToolPort
from pokemon_agent.mcpclient import MemlabMcpTool, MemlabTool
from pokemon_agent.mcpclient.memlab_notes import unit_scope
from pokemon_agent.mcpclient.memlab_tool import NoteText
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToMemlabToolIngestReq,
    FromHarnessToMemlabToolRetrieveReq,
    FromHarnessToMemlabToolUnitsNoteReq,
)


def test_port_roundtrip_keeps_good_notes_when_another_note_is_malformed(tmp_path: Path) -> None:
    fake = build_fake(tmp_path, run_id="r1")
    fake.harness.run("r1", [GOAL])
    memory = fake.memory.tasks[0]
    scope = unit_scope(memory, "default")
    topic = NoteText(id="wiki", scope=None, title="wiki", description="d", text="原文")
    remote = FakeMemlabMcpTool(
        [scope, "wiki", "broken", "absent"],
        {"wiki": topic, "broken": topic.model_copy(update={"id": "broken", "scope": scope})},
    )
    tool: MemlabToolPort = MemlabTool(remote)
    assert isinstance(tool, MemlabToolPort)
    act = fake.memory.acts[0]
    req = FromHarnessToMemlabToolIngestReq(campaign_id="default", acts=[act])

    assert tool.ingest(req).stored == 1
    assert tool.ingest(req).existing == 1
    other = act.model_copy(update={"step": act.step + 2, "task_id": "t2"})
    tool.ingest(req.model_copy(update={"acts": [other]}))
    with pytest.raises(AssertionError, match="precedes"):
        tool.ingest(req)
    commit = tool.units_note(
        FromHarnessToMemlabToolUnitsNoteReq(campaign_id="default", memory=memory)
    )
    result = tool.retrieve(FromHarnessToMemlabToolRetrieveReq(task="回忆"))

    assert result.commit == commit.commit
    assert result.notes[0].memory == memory.model_copy(
        update={"first_frame": None, "last_frame": None, "pointers": []}
    )
    assert [note.memory for note in result.notes[1:]] == [None, None]
    assert result.notes[1].text == "原文"
    assert "broken" in result.error and "absent" in result.error


def test_native_client_forwards_the_three_documented_operations() -> None:
    calls: list[tuple[str, dict[str, Any]]] = []
    results = [
        {"stored": 0, "existing": 0, "rejected": []},
        {"commit": "v"},
        {"commit": "v", "notes": [], "reason": "", "usage": {}, "error": None},
    ]

    class Client:
        def call_tool_sync(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
            calls.append((name, arguments))
            return results[len(calls) - 1]

    remote = MemlabMcpTool(Client())
    remote.events_ingest([])
    remote.units_note("campaign/c", "d", "body", {"steps": "1"})
    remote.agent_retrieve("task", "instructions")

    assert calls == [
        ("events_ingest", {"events": []}),
        (
            "units_note",
            {"scope": "campaign/c", "description": "d", "body": "body", "stamp": {"steps": "1"}},
        ),
        ("agent_retrieve", {"task": "task", "instructions": "instructions"}),
    ]


def test_importing_the_port_loads_no_memlab_implementation() -> None:
    command = (
        "import sys, pokemon_agent.direct.interface; "
        "assert not any(n.startswith('pokemon_agent.mcpclient.memlab_') for n in sys.modules)"
    )
    subprocess.run([sys.executable, "-c", command], check=True)

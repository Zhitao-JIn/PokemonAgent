"""Contract checks through public memlab v3 operations."""

import pytest
from _harness_fixtures.memlab import FakeMemlabMcpTool

from pokemon_agent.mcpclient import McpToolError
from pokemon_agent.mcpclient.memlab_notes import compose_note
from pokemon_agent.mcpclient.memlab_tool import MemoryEvent, NoteText

ROOT = "campaign/c/run/r/episode/e"


def event(task: str, seq: int) -> MemoryEvent:
    return MemoryEvent(
        id=f"{task}-{seq}",
        scope=f"{ROOT}/task/{task}",
        seq=seq,
        kind="act",
        text="移动",
        payload={},
        occurred_at="2026-11-24T00:00:00Z",
    )


def test_ingest_partially_accepts_and_orders_immutable_events(remote) -> None:
    a, b, c = event("t10", 1), event("t2", 2), event("t2", 3)
    invalid = event("bad", 1).model_copy(update={"scope": ROOT})
    conflict = a.model_copy(update={"text": "变更"})

    result = remote.events_ingest([a, b, a, conflict, invalid, event("t2", 0), c])

    assert (result.stored, result.existing) == (3, 1)
    assert [(r.id, r.code) for r in result.rejected] == [
        (a.id, "event_conflict"),
        (invalid.id, "event_rejected"),
        ("t2-0", "event_rejected"),
    ]
    assert remote.events_list(ROOT) == [b, c, a]
    assert remote.events_list(ROOT, limit=1) == [b]
    assert remote.events_list(b.scope, after_seq=b.seq) == [c]


def test_identical_note_resubmission_keeps_current_commit(remote) -> None:
    first = remote.units_note(ROOT, "描述", "# 标题\n正文\n", {"step": "1"})
    again = remote.units_note(ROOT, "描述", "# 标题\n正文\n", {"step": "1"})

    assert again.commit == first.commit


def test_note_replacement_and_retrieval_preserve_verbatim_text(remote) -> None:
    description = "长" * 110
    body = "# 道馆攻略\n先去柜台领取道馆地图。\n"
    stamp = {"step": "3"}
    first = remote.units_note(ROOT, "旧", "# 旧版\n")
    second = remote.units_note(ROOT, description, body, stamp)

    result = remote.agent_retrieve("回忆道馆攻略和道馆地图", "请打开相关的单元总结。")

    assert result.commit == second.commit != first.commit
    assert result.error is None, result.error
    assert len({note.id for note in result.notes}) == len(result.notes)
    for note in result.notes:
        assert note.id and note.scope == ROOT and note.title == "道馆攻略"
        assert note.description == description[:100]
        assert note.text == compose_note(description, stamp, body)
    if isinstance(remote, FakeMemlabMcpTool):
        assert result.notes


def test_invalid_note_is_rejected(remote) -> None:
    remote.units_note(ROOT, "原文", "body\n")

    with pytest.raises((ValueError, McpToolError), match="description"):
        remote.units_note(ROOT, " ", "body\n")
    with pytest.raises((ValueError, McpToolError), match="stamp_tampered"):
        remote.units_note(ROOT, "描述", "body\n", {"step": "1\r2"})


def test_fake_reports_missing_script_entries_and_returns_topics_verbatim() -> None:
    topic = NoteText(id="opaque", scope=None, title="wiki", description="d", text="原文")
    remote = FakeMemlabMcpTool(["missing", "wiki"], {"wiki": topic})

    result = remote.agent_retrieve("回忆")

    assert result.notes == [topic] and "missing" in result.error
    assert result.reason and result.usage["input_tokens"] == 0

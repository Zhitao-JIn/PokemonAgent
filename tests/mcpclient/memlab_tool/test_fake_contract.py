"""v3 原生操作的幂等、替换与脚本检索契约。"""

import pytest
from _harness_fixtures.memlab import FakeMemlabMcpTool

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


def test_ingest_partially_accepts_and_orders_immutable_events() -> None:
    remote = FakeMemlabMcpTool()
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
    assert remote.events == [b, c, a]


def test_note_replacement_and_retrieval_preserve_verbatim_text() -> None:
    topic = NoteText(id="opaque", scope=None, title="wiki", description="d", text="原文")
    remote = FakeMemlabMcpTool([ROOT, "missing", "wiki"], {"wiki": topic})
    first = remote.units_note(ROOT, "长" * 110, "# 标题", {"step": "3"})
    old = remote.agent_retrieve("回忆")
    second = remote.units_note(ROOT, "新", "# 替换")

    result = remote.agent_retrieve("回忆", "两篇")

    assert old.notes[0].description == "长" * 100
    assert (
        old.notes[0].text
        == "<!-- description: "
        + "长" * 100
        + " -->\n<!-- stamp:begin -->\nstep: 3\n<!-- stamp:end -->\n# 标题"
    )
    assert result.commit == second.commit != first.commit
    assert result.notes[0].id == old.notes[0].id
    assert result.notes[0].scope == ROOT and result.notes[0].title == "替换"
    assert result.notes[0].text == "<!-- description: 新 -->\n# 替换"
    assert result.notes[1] == topic and "missing" in result.error
    assert result.reason and result.usage["input_tokens"] == 0


def test_invalid_note_does_not_replace_the_previous_commit() -> None:
    remote = FakeMemlabMcpTool([ROOT])
    version = remote.units_note(ROOT, "原文", "body")

    with pytest.raises(ValueError, match="description"):
        remote.units_note(ROOT, " ", "body")
    with pytest.raises(ValueError, match="stamp_tampered"):
        remote.units_note(ROOT, "描述", "body", {"step": "1\r2"})

    assert remote.agent_retrieve("读").commit == version.commit

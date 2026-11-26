"""Use the memlab knowledge facade with real corpus text and fake wire results."""

from pathlib import Path
from typing import Any

import pytest
from _harness_fixtures.memlab import FakeMemlabMcpTool, knowledge_chunk

from evals.paths import REPO_ROOT
from pokemon_agent.knowledge.atom_format import parse_atom
from pokemon_agent.mcpclient import McpToolError, MemlabMcpTool, MemlabTool
from pokemon_agent.mcpclient.memlab_tool import KnowledgeSearchUnavailable
from pokemon_agent.schemas.harness.communication import FromHarnessToMemlabToolKnowledgeSearchReq

CORPUS = REPO_ROOT / "memory" / "knowledge_memory"


def test_knowledge_search_overfetches_filters_deduplicates_and_truncates() -> None:
    excluded = knowledge_chunk("a" * 32, "Excluded", topic="excluded", score=10.0)
    lower = knowledge_chunk("b" * 32, "Wrong duplicate", score=2.0)
    higher = knowledge_chunk("b" * 32, "Best duplicate", score=8.0)
    second = knowledge_chunk("c" * 32, "Second", score=5.0)
    extra = knowledge_chunk("d" * 32, "Unneeded", score=1.0)
    remote = FakeMemlabMcpTool(knowledge_hits=[excluded, lower, second, higher, extra])
    tool = MemlabTool(remote)

    response = tool.knowledge_search(
        FromHarnessToMemlabToolKnowledgeSearchReq(
            query="route guide", limit=2, exclude_topics={"excluded"}
        )
    )

    assert remote.knowledge_queries == [("route guide", 12)]
    assert [(hit.atom_uuid, hit.topic, hit.title, hit.score) for hit in response.hits] == [
        ("b" * 32, "guide", "Best duplicate", 8.0),
        ("c" * 32, "guide", "Second", 5.0),
    ]


def test_knowledge_search_keeps_atom_prompt_text_and_warns_about_invalid_hits(
    caplog: pytest.LogCaptureFixture,
) -> None:
    path = sorted(CORPUS.glob("*.md"))[0]
    atom = parse_atom(path)
    wire = knowledge_chunk(atom.uuid, atom.title).model_copy(
        update={"text": path.read_bytes().decode("utf-8"), "topic": "wrong_server_topic"}
    )
    wrong_path = wire.model_copy(update={"source_path": f"{atom.uuid.upper()}.md"})
    wrong_format = wire.model_copy(update={"text": "missing tags"})
    tool = MemlabTool(FakeMemlabMcpTool(knowledge_hits=[wrong_path, wrong_format, wire]))

    response = tool.knowledge_search(
        FromHarnessToMemlabToolKnowledgeSearchReq(query="test", limit=5)
    )

    (hit,) = response.hits
    assert hit.atom_uuid == atom.uuid
    assert hit.topic == atom.topic
    assert hit.title == atom.title
    assert hit.text == atom.prompt_text.strip()
    messages = [record.message for record in caplog.records if record.levelname == "WARNING"]
    assert any("invalid source_path" in message for message in messages)
    assert any("malformed knowledge hit" in message for message in messages)


def test_knowledge_search_preserves_unavailable_without_retrying() -> None:
    unavailable = KnowledgeSearchUnavailable("disabled")
    remote = FakeMemlabMcpTool(knowledge_error=unavailable)
    tool = MemlabTool(remote)

    with pytest.raises(KnowledgeSearchUnavailable) as raised:
        tool.knowledge_search(FromHarnessToMemlabToolKnowledgeSearchReq(query="route", limit=1))

    assert raised.value is unavailable
    assert remote.knowledge_queries == [("route", 11)]


def test_knowledge_import_counts_only_markdown(tmp_path: Path) -> None:
    (tmp_path / "atom.md").write_text("## Guide", encoding="utf-8")
    (tmp_path / "atom.meta.json").write_text("{}", encoding="utf-8")
    tool = MemlabTool(FakeMemlabMcpTool())

    imported = tool.knowledge_import(str(tmp_path))

    assert imported == 1


class _Client:
    def __init__(self, response: dict[str, Any] | McpToolError) -> None:
        self.response = response
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def call_tool_sync(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((name, arguments))
        if isinstance(self.response, McpToolError):
            raise self.response
        return self.response


def test_native_knowledge_operations_match_the_memlab_wire_contract() -> None:
    hit = knowledge_chunk("a" * 32, "Guide")
    importer = _Client({"count": 3})
    searcher = _Client({"hits": [hit.model_dump()]})

    assert MemlabMcpTool(importer).knowledge_import("corpus") == 3
    assert MemlabMcpTool(searcher).knowledge_search("test", 5) == [hit]
    assert importer.calls == [("knowledge_import", {"source_dir": "corpus"})]
    assert searcher.calls == [("knowledge_search", {"query": "test", "limit": 5})]


@pytest.mark.parametrize("prefix", ["", "Error executing tool knowledge_search: "])
def test_native_search_translates_only_the_memlab_search_unavailable_code(prefix: str) -> None:
    unavailable = McpToolError(prefix + '{"code": "search_unavailable", "message": "disabled"}')
    other = McpToolError(prefix + '{"code": "other", "message": "search_unavailable"}')
    unstructured = McpToolError(prefix + "search_unavailable")
    different_tool = McpToolError(
        "Error executing tool knowledge_import: "
        '{"code": "search_unavailable", "message": "disabled"}'
    )

    with pytest.raises(KnowledgeSearchUnavailable, match="disabled") as translated:
        MemlabMcpTool(_Client(unavailable)).knowledge_search("test", 5)

    assert translated.value.__cause__ is unavailable
    for error in (other, unstructured, different_tool):
        with pytest.raises(McpToolError) as raised:
            MemlabMcpTool(_Client(error)).knowledge_search("test", 5)
        assert raised.value is error

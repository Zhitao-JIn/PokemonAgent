"""memory 只经 MCP 装配，能力信封通过真实服务端往返。"""

import json
from pathlib import Path

import pytest
from _doubles.memory_server import act, memory_server_context

from pokemon_agent.mcpclient.client import McpTransportError
from pokemon_agent.mcpclient.memory_local import MemoryTool
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolExpandReq,
    FromHarnessToMemoryToolIndexReq,
    FromHarnessToMemoryToolMemorizeReq,
    FromHarnessToMemoryToolRecallReq,
)
from pokemon_agent.schemas.memory import KnowledgeRecord
from tests._doubles.knowledge import seed_knowledge


def test_build_requires_a_server_url() -> None:
    """空地址在启动客户端前报出部署变量名。"""
    with pytest.raises(ValueError, match="services.memory_server_url"):
        MemoryTool.build(memory_server_url="", request_timeout=300.0)


def test_build_real_without_memory_url_fails_at_assembly(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """清空部署环境，装配期拒绝缺地址；不连接网络、不创建模拟器或模型。"""
    import pokemon_agent.build as assembly

    overlay = tmp_path / "overlay.json"
    overlay.write_text(
        json.dumps(
            {
                "services": {"world_server_url": "http://example", "memory_server_url": None},
                "paths": {"runs_root": str(tmp_path)},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(assembly, "load_env_file", lambda: None)
    monkeypatch.setattr(assembly.WorldMcpTool, "build", lambda *args, **kwargs: object())
    monkeypatch.setattr(assembly.TraceTool, "build", lambda **kwargs: object())

    def world_probe(url: str, service: str) -> dict[str, object]:
        assert service == "world", "memory 缺地址时不能探活"
        return {}

    monkeypatch.setattr(assembly, "assert_mcp_server_ready", world_probe)

    with pytest.raises(McpTransportError, match="services.memory_server_url"):
        assembly.build_real(overlay)


def test_memory_tool_round_trips_memory_and_recall_through_a_real_server(tmp_path: Path) -> None:
    """记忆与召回均走 MCP，客户端不接触服务端本地路径。"""
    with memory_server_context(tmp_path / "server") as (capability, tool):
        seed_knowledge(
            capability._store("knowledge"),
            KnowledgeRecord(
                topic="grass",
                text="Wild Pokemon appear in grass.",
                source="test",
                run_id="r1",
                episode_id="episode",
            ),
        )
        stored = tool.memorize(FromHarnessToMemoryToolMemorizeReq(records=[act(1)]))
        recalled = tool.recall(FromHarnessToMemoryToolRecallReq(query="grass"))

        assert len(stored.stored) == 1
        assert len(recalled.items) == 1
        assert recalled.items[0].kind == "knowledge"
        assert recalled.items[0].content == "Wild Pokemon appear in grass."
        with pytest.raises(ValueError, match="unsupported kind"):
            capability.memorize(
                [
                    {
                        "kind": "knowledge",
                        "payload": {
                            "topic": "grass",
                            "text": "Wild Pokemon appear in grass.",
                            "source": "test",
                            "run_id": "r1",
                            "episode_id": "episode",
                        },
                    }
                ]
            )


def test_memory_tool_round_trips_index_and_expand_through_mcp(tmp_path: Path) -> None:
    with memory_server_context(tmp_path / "server") as (_capability, tool):
        stored = tool.memorize(FromHarnessToMemoryToolMemorizeReq(records=[act(1)]))
        indexed = tool.index(FromHarnessToMemoryToolIndexReq(scope={"task_id": "t1"}))
        expanded = tool.expand(
            FromHarnessToMemoryToolExpandReq(ids=[stored.stored[0].uuid, "absent"])
        )

        assert len(indexed.rows) == 1
        assert expanded.items[0].uuid == stored.stored[0].uuid
        assert expanded.items[0].content == "up"
        assert expanded.missing == ["absent"]

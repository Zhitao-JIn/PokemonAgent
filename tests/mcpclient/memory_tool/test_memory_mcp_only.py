"""memory 只经 MCP 装配，能力信封通过真实服务端往返。"""

import json
import shutil
from pathlib import Path

import pytest
from _doubles.memory_server import memory_server_context

from evals.paths import REPO_ROOT
from pokemon_agent.knowledge.atom_format import parse_atom, sidecar_path
from pokemon_agent.mcpclient.memory_local import MemoryTool
from pokemon_agent.schemas.harness import FromHarnessToMemoryToolRecallReq
from pokemon_agent.settings import ConfigValidationError


def test_build_requires_a_server_url() -> None:
    """空地址在启动客户端前报出部署变量名。"""
    with pytest.raises(ValueError, match="services.memory_server_url"):
        MemoryTool.build(memory_server_url="", request_timeout=300.0, memory_space=None)


def test_build_uses_configured_memory_space_and_ignores_environment(monkeypatch) -> None:
    """评测空间来自显式配置；None 不添加请求头，也不读取旧环境变量。"""
    from pokemon_agent.mcpclient import client as mcp_client

    observed: list[dict[str, str] | None] = []

    class FakeClient:
        def __init__(self, endpoint, *, request_timeout, headers=None):
            observed.append(headers)

        def start(self) -> None:
            pass

    monkeypatch.setenv("POKEMON_EVAL_MEMORY_SPACE", "stale-environment-value")
    monkeypatch.setattr(mcp_client, "McpClient", FakeClient)
    monkeypatch.setattr(mcp_client, "mcp_endpoint", lambda url: url)

    MemoryTool.build(
        memory_server_url="http://memory.fake",
        request_timeout=300.0,
        memory_space="configured-space",
    )
    MemoryTool.build(
        memory_server_url="http://memory.fake",
        request_timeout=300.0,
        memory_space=None,
    )

    assert observed == [{"x-eval-space": "configured-space"}, None]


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

    with pytest.raises(ConfigValidationError, match="memory_server_url"):
        assembly.build_real(overlay)


def test_knowledge_recall_through_mcp(tmp_path: Path) -> None:
    with memory_server_context(tmp_path / "server") as (_, tool):
        assert tool.recall(FromHarnessToMemoryToolRecallReq(query="grass")).items == []


def test_memory_tool_recalls_a_migrated_corpus_atom_without_tags(tmp_path: Path) -> None:
    corpus = REPO_ROOT / "memory" / "knowledge_memory"
    source = corpus / "dbf19ba560724d2e892bcfab9f3b7078.md"
    atom = parse_atom(source)

    memory_root = tmp_path / "server"
    destination = memory_root / "knowledge_memory"
    destination.mkdir(parents=True)
    shutil.copy2(source, destination)
    shutil.copy2(sidecar_path(source), destination)

    with memory_server_context(memory_root) as (_, tool):
        response = tool.recall(FromHarnessToMemoryToolRecallReq(query=atom.title))

    (item,) = response.items
    assert item.uuid == atom.uuid
    assert item.content == atom.prompt_text.strip()

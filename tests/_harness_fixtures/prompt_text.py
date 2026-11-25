"""通过公共网关读取素材，测试不依赖 world/memory 的旧排版方法。"""

import json
from functools import lru_cache
from pathlib import Path

from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY
from _harness_fixtures.memory import memory_node
from pokemon_agent.direct.judge_prompt_params import memory_tree_records
from pokemon_agent.prompt import PromptGateway
from pokemon_agent.schemas.memory import (
    ActMemory,
    EpisodeMemory,
    MemoryTreeNode,
    RunMemory,
    TaskMemory,
)


@lru_cache(maxsize=1)
def _gateway() -> PromptGateway:
    """返回惰性构造并缓存的公共网关实例。"""
    return PromptGateway(DEFAULT_PROMPT_REGISTRY)


def legacy_memory_tree_gateway(root: Path) -> PromptGateway:
    """Pin the preserved v1 fragment for tests of the historical folded tree."""
    manifest = json.loads(DEFAULT_PROMPT_REGISTRY.read_text(encoding="utf-8"))
    manifest["tasks"]["memory_tree"]["active"] = "v1"
    path = root / "prompt-v1-registry.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return PromptGateway(path)


def index_text(
    item: MemoryTreeNode | TaskMemory | EpisodeMemory | RunMemory,
    *,
    gateway: PromptGateway | None = None,
) -> str:
    """通过活动共享片段渲染一条折叠索引行；裸记忆先包成折叠树节点。"""
    node = item if isinstance(item, MemoryTreeNode) else memory_node(item)
    gateway = gateway or _gateway()
    fragment = gateway._units["memory_tree"]
    params = fragment.params_type(nodes=memory_tree_records([node]))
    return gateway._compose("memory_tree", params)


def record_text(memory: ActMemory | TaskMemory | EpisodeMemory) -> str:
    """直接取活动 memory_records 的 plain 正文，不依赖任务的编号与标题。"""
    gateway = _gateway()
    fragment = gateway._units["memory_records"]
    params = fragment.params_type.model_validate(
        {"mode": "plain", "entries": [memory.model_dump(mode="json")], "serialized": True}
    )
    return json.loads(gateway._compose("memory_records", params))[0]

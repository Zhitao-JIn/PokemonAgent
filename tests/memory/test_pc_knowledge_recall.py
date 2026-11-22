"""PC 领域知识能被 M13 seq 301 的查询经假 Meilisearch 召回。

CP0 定位的结论是“召回不到是因为没有这份文件”，所以这里钉两件事：
文件本身是合法知识记录，且它真的从检索链路里出来。

- 检索通过 MockTransport，用字符二元组重叠排序。
- 查询是 M13 那次运行的 `read_knowledge` 原文（trace seq 301），不改一个字。
- 真实模型的排名与分数在 CP4 的离线复现里另记（pc_menu.md 第 1，cross-encoder 3.44）。
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from _doubles.memory import DeterministicEmbedder, OverlapReranker

from pokemon_agent.memory.recall import MemoryCapability
from tests._doubles.meilisearch_server import fake_knowledge_store

REPO_ROOT = Path(__file__).resolve().parents[2]
KNOWLEDGE_DIR = REPO_ROOT / "memory" / "knowledge_memory"

QUERY = (
    "scene:pc overlay:dialog map:41 目标：在宝可梦中心北侧电脑前，从 PC 用户菜单选择 SOMEONE's PC"
    "（绝对不要选 RED's PC，那会进道具存储），进入宝可梦存储系统，并把当前箱子切换到 3 号箱"
)


def _frontmatter(path: Path) -> dict[str, object]:
    raw = path.read_text(encoding="utf-8")
    assert raw.startswith("---\n"), path.name
    end = raw.index("\n---\n", 4)
    return json.loads(raw[4:end])


def _pc_knowledge() -> Path:
    """按 `metadata.source` 找这份知识，不写死 uuid。"""
    matches = [
        path
        for path in KNOWLEDGE_DIR.glob("*.md")
        if _frontmatter(path).get("metadata", {}).get("source") == "pc_menu.md"  # type: ignore[union-attr]
    ]
    assert len(matches) == 1, [path.name for path in matches]
    return matches[0]


def test_pc_knowledge_file_is_a_well_formed_record() -> None:
    path = _pc_knowledge()
    meta = _frontmatter(path)
    body = path.read_text(encoding="utf-8").split("\n---\n", 1)[1]

    assert meta["uuid"] == path.stem
    assert meta["metadata"]["source"] == "pc_menu.md"  # type: ignore[index]
    assert meta["metadata"]["topic"] == "pc_menu"  # type: ignore[index]
    assert meta["payload"] == {}
    assert body.startswith("## ")
    assert path.read_bytes().endswith(b"\n")


def test_pc_knowledge_is_recalled_for_the_m13_pc_query(tmp_path: Path) -> None:
    memory_root = tmp_path / "memory"
    (memory_root / "knowledge_memory").mkdir(parents=True)
    for source in KNOWLEDGE_DIR.glob("*.md"):
        shutil.copy2(source, memory_root / "knowledge_memory" / source.name)

    capability = MemoryCapability(
        DeterministicEmbedder(),
        OverlapReranker(),
        memory_root,
        knowledge_store=fake_knowledge_store(memory_root, threshold=0.05),
        fuse_multiplier=3,
        fuse_floor=10,
    )
    items = capability.recall(QUERY, 5)

    assert "pc_menu.md" in [item["payload"]["source"] for item in items]

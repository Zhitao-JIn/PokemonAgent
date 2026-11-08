"""本层四块材料的唯一入口：目标、检索知识、背景索引与本层历史。"""

import json
from collections.abc import Sequence
from pathlib import Path

from ....interfaces.assembly import Compose
from ....records import ActRecord, EpisodeRecord, RunRecord, TaskRecord
from ..goal.params import GoalParams
from ..knowledge.params import KnowledgeParams
from ..memory_records.params import MemoryParams
from ..memory_tree.params import MemoryTreeParams
from .params import ScopeMaterialParams

_LABELS = json.loads(Path(__file__).with_name("prompt.md").read_text(encoding="utf-8"))


def _records(
    entries: Sequence[ActRecord | TaskRecord | EpisodeRecord | RunRecord],
    mode: str,
    compose: Compose,
) -> list[str]:
    """保留版本片段返回的逐条边界。"""
    return json.loads(
        compose("memory_records", MemoryParams(mode=mode, entries=list(entries), serialized=True))
    )


def _record(entry: ActRecord | TaskRecord | EpisodeRecord | RunRecord, compose: Compose) -> str:
    """单条正文，不省略相邻快照或结果。"""
    return _records([entry], "plain", compose)[0]


def _index(params: ScopeMaterialParams, compose: Compose) -> str:
    """三层各自保留来源标签，标签内容共用同一个树渲染器。"""
    blocks: list[str] = []
    for entries, label in (
        (params.task_background, "L005"),
        (params.episode_background, "L006"),
        (params.run_background, "L007"),
    ):
        if entries:
            tree = compose("memory_tree", MemoryTreeParams(nodes=list(entries)))
            blocks.append(_LABELS[label].format(tree))
    return _LABELS["index_notice"] + "\n\n" + "\n\n".join(blocks) if blocks else ""


def _history(params: ScopeMaterialParams, compose: Compose) -> str:
    """只渲染本层记录：层的记忆配本层的记录类型，不混入其它层的流水。"""
    if params.layer == "task":
        steps = _records(params.act_memories, "sequence", compose)
        return "\n\n".join(
            _LABELS["L009"].format(entry.step, rendered)
            for entry, rendered in zip(params.act_memories, steps, strict=True)
        )
    if params.layer == "episode":
        return "\n\n".join(
            _LABELS["L003"].format(entry.task_id, _record(entry, compose))
            for entry in params.task_memories
        )
    return "\n\n".join(
        _LABELS["L004"].format(entry.episode_id, _record(entry, compose))
        for entry in params.episode_memories
    )


def assemble(params: ScopeMaterialParams, compose: Compose) -> str:
    """只产出四块正文；块序与标题由布局决定，调用方按名取块。"""
    blocks = {
        "knowledge": (
            compose("knowledge", KnowledgeParams(entries=[params.knowledge]))
            if params.knowledge
            else ""
        ),
        "goal": compose("goal", GoalParams(entries=[params.goal])),
        "index": _index(params, compose),
        "history": _history(params, compose),
    }
    return json.dumps(blocks, ensure_ascii=False)

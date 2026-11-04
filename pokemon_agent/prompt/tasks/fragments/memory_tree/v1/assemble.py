"""memory_tree v1：递归渲染折叠索引与被选中节点的正文。"""

from __future__ import annotations

import json
from pathlib import Path

from ....interfaces.assembly import Compose
from ....records import IndexRecord, TreeNodeRecord
from .params import MemoryTreeParams

_LABELS = json.loads(Path(__file__).with_name("prompt.md").read_text(encoding="utf-8"))


def _index_tail(index: IndexRecord) -> str:
    """空 headline 与旧索引片段一致，不回退摘要。"""
    if not index.headline:
        return _LABELS["empty_index"]
    return f"{index.headline}（keys：{'、'.join(index.keys)}；含：{'、'.join(index.evidence)}）"


def _index_line(node: TreeNodeRecord) -> str:
    """折叠行只读索引戳，展开与否不改变这一行。"""
    stamp = node.stamp
    if node.kind == "task":
        line = _LABELS["task"].format(
            id=node.id,
            goal=node.goal,
            success=_LABELS["success"] if stamp.termination == "goal_done" else _LABELS["failure"],
            termination=stamp.termination or "-",
            steps_used=stamp.steps_used,
            tail=_index_tail(node.index),
        )
    elif node.kind == "episode":
        line = _LABELS["episode"].format(
            id=node.id,
            goal=node.goal,
            success=_LABELS["success"] if stamp.termination == "goal_done" else _LABELS["failure"],
            termination=stamp.termination or "-",
            steps=stamp.steps,
            acts_used=stamp.acts_used,
            tail=_index_tail(node.index),
        )
    else:
        line = _LABELS["run"].format(
            id=node.id,
            goal=node.goal,
            succeeded=stamp.succeeded,
            episodes=stamp.episodes,
            termination=stamp.termination or "-",
            tail=_index_tail(node.index),
        )
    if node.body is None and node.child_count > 0:
        line += _LABELS["children"].format(count=node.child_count)
    return line


def _body_lines(node: TreeNodeRecord, depth: int) -> list[str]:
    """仅展开蒸馏正文；质量、标签、markdown 与代表帧不进入背景。"""
    body = node.body
    assert body is not None
    indent = " " * (2 * (depth + 1))
    lines: list[str] = []
    if body.reason:
        lines.append(indent + _LABELS["reason"].format(text=body.reason))
    if body.summary:
        lines.append(indent + _LABELS["summary"].format(text=body.summary))
    for field in ("reusable_patterns", "critical_decisions", "failure_points"):
        entries = getattr(body, field)
        if not entries:
            continue
        lines.append(indent + _LABELS[field])
        lines.extend(indent + "  " + _LABELS["item"].format(text=entry) for entry in entries)
    return lines


def _render_node(node: TreeNodeRecord, depth: int) -> list[str]:
    assert node.kind != "act", "memory_tree cannot render act nodes"
    assert node.body is not None or not node.children, "folded nodes cannot have children"
    lines = [" " * (2 * depth) + _index_line(node)]
    if node.body is not None:
        lines += _body_lines(node, depth)
    for child in node.children:
        lines += _render_node(child, depth + 1)
    return lines


def assemble(params: MemoryTreeParams, compose: Compose) -> str:
    """保持输入与兄弟顺序；空树返回空串，由调用方决定是否组合。"""
    lines: list[str] = []
    for node in params.nodes:
        lines += _render_node(node, 0)
    return "\n".join(lines)

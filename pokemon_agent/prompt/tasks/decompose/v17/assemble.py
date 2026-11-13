"""decompose v16：以 v15 为底，仅将背景索引替换为记忆树。"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from string import Template

from ...interfaces.assembly import Compose
from ...records import (
    ActRecord,
    EpisodeRecord,
    JudgeFeedbackRecord,
    RunRecord,
    TaskRecord,
    TaskTableRecord,
)
from ..fragments.budget.params import BudgetParams
from ..fragments.goal.params import GoalParams
from ..fragments.human_note.params import HumanNoteParams
from ..fragments.knowledge.params import KnowledgeParams
from ..fragments.last_judge.params import LastJudgeParams
from ..fragments.memory_records.params import MemoryParams
from ..fragments.memory_tree.params import MemoryTreeParams
from ..fragments.prompt_layout.params import Block, PromptLayoutParams
from ..fragments.task_frame.params import TaskFrameParams
from ..fragments.task_table.params import TaskTableParams
from ..fragments.terrain_legend.params import TerrainLegendParams
from .params import DecomposeParams

_TEXT, _WORDS = (
    Path(__file__)
    .with_name("prompt.md")
    .read_text(encoding="utf-8")
    .split("\n<!-- labels -->\n", 1)
)
_TEMPLATE = Template(_TEXT)
_LABELS = json.loads(_WORDS)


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


def _task_table(entries: Sequence[TaskTableRecord], compose: Compose) -> list[str]:
    """空表不组合片段，非空表保留逐条边界。"""
    if not entries:
        return []
    return json.loads(
        compose("task_table", TaskTableParams(entries=list(entries), serialized=True))
    )


def _last_judge(feedback: JudgeFeedbackRecord, compose: Compose) -> list[str]:
    """判定与人的表态保留原次序。"""
    return json.loads(compose("last_judge", LastJudgeParams(feedback=feedback, serialized=True)))


def _budgets(params: DecomposeParams, compose: Compose) -> str:
    """保留额度、规划轮数、派发顺序与新增建议上限。"""
    remaining = (
        str(params.remaining_planning_rounds)
        if params.remaining_planning_rounds is not None
        else _LABELS["unavailable"]
    )
    return "\n".join(
        (
            compose("budget", BudgetParams(entries=params.budget_context, style="full"))
            if params.budget_context
            else "",
            _LABELS["rounds"].format(remaining, params.max_tasks),
            _LABELS["order"].format(params.execution_order),
        )
    ).strip()


def material_blocks(params: DecomposeParams, compose: Compose) -> dict[Block, str]:
    """备齐各块正文，将标题与顺序交给共享布局。"""
    rules = _TEMPLATE.substitute(
        terrain_legend=compose(
            "terrain_legend", TerrainLegendParams(meanings=params.terrain_meanings)
        )
    )
    blocks: dict[Block, str] = {
        Block.RULES: rules,
        Block.GOAL: compose("goal", GoalParams(entries=[params.goal])),
        Block.KNOWLEDGE: compose("knowledge", KnowledgeParams(entries=params.knowledge))
        if params.knowledge
        else "",
        Block.INDEX: compose("memory_tree", MemoryTreeParams(nodes=params.episode_background))
        if params.episode_background
        else "",
        Block.OBJECTS: "",
        Block.HISTORY: "\n\n".join(_record(entry, compose) for entry in params.task_memories),
        Block.FEEDBACK: "\n".join(
            _task_table(params.task_table, compose)
            + (_last_judge(params.last_judge, compose) if params.last_judge is not None else [])
        ),
        Block.FRAME: compose("task_frame", TaskFrameParams(observation=params.observation)),
        Block.BUDGET: _budgets(params, compose),
        Block.HUMAN: compose("human_note", HumanNoteParams(note=params.human_note))
        if params.human_note.strip()
        else "",
    }
    return blocks


def assemble(params: DecomposeParams, compose: Compose) -> str:
    """统一布局是模型文本的唯一标题与排序出口。"""
    return compose("prompt_layout", PromptLayoutParams(blocks=material_blocks(params, compose)))

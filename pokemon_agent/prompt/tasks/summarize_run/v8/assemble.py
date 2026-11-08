"""summarize_run v8：与同层判定共用规则与材料，角色句单独成块。"""

import json
from pathlib import Path

from ...budget import BudgetRecord, render_budgets
from ...interfaces.assembly import Compose
from ..fragments.goal_table.params import GoalTableParams
from ..fragments.memory_records.params import MemoryParams
from ..fragments.prompt_layout.params import Block, PromptLayoutParams
from ..fragments.scope_material.params import ScopeMaterialParams
from ..fragments.scope_rules.params import ScopeRulesParams
from .params import SummarizeRunParams

_TEXT, _WORDS = (
    Path(__file__)
    .with_name("prompt.md")
    .read_text(encoding="utf-8")
    .split("\n<!-- labels -->\n", 1)
)
_ROLE = _TEXT.strip()
_LABELS = json.loads(_WORDS)


def history(params: SummarizeRunParams, compose: Compose) -> list[str]:
    """BrainPort 仍接收逐条全文与相邻帧去重，编号由 memory_records 统一生成。"""
    return json.loads(
        compose(
            "memory_records",
            MemoryParams(mode="summarize", entries=params.episode_memories, serialized=True),
        )
    )


def _feedback(params: SummarizeRunParams, compose: Compose) -> str:
    """目标表最终定案先于最近判定；空依据不生成占位句。"""
    parts: list[str] = []
    if params.goals:
        parts.append(
            _LABELS["goals"] + "\n" + compose("goal_table", GoalTableParams(entries=params.goals))
        )
    recent = [_LABELS["recent"]]
    if params.termination:
        recent.append(_LABELS["termination"].format(params.termination))
    if params.judge_reason:
        recent.append(_LABELS["reason"].format(params.judge_reason))
    parts.append("\n".join(recent))
    return "\n\n".join(parts)


def assemble(params: SummarizeRunParams, compose: Compose) -> str:
    """共享布局负责块序；规则与材料来自同层判定也在用的两个片段。"""
    assert params.episode_memories, "Run distillation requires episode history"
    material = json.loads(
        compose(
            "scope_material",
            ScopeMaterialParams(
                layer="run",
                goal=params.run_goal,
                knowledge=params.knowledge,
                episode_memories=params.episode_memories,
                run_background=params.run_background,
            ),
        )
    )
    budget = render_budgets(
        [
            BudgetRecord(
                kind="hard",
                scope="run",
                unit="episodes",
                source="max_episodes",
                used=params.episodes,
                limit=params.max_episodes,
            )
        ]
    )
    budget += "\n" + _LABELS["counts"].format(params.succeeded, params.acts_used)
    return compose(
        "prompt_layout",
        PromptLayoutParams(
            blocks={
                Block.RULES: compose("scope_rules", ScopeRulesParams(layer="run")),
                Block.KNOWLEDGE: material["knowledge"],
                Block.GOAL: material["goal"],
                Block.INDEX: material["index"],
                Block.HISTORY: material["history"],
                Block.ROLE: _ROLE,
                Block.FEEDBACK: _feedback(params, compose),
                Block.BUDGET: budget,
            }
        ),
    )

"""summarize v10：与同层判定共用规则与材料，角色句单独成块。"""

import json
from pathlib import Path

from ...budget import BudgetRecord, render_budgets
from ...interfaces.assembly import Compose
from ..fragments.memory_records.params import MemoryParams
from ..fragments.prompt_layout.params import Block, PromptLayoutParams
from ..fragments.scope_material.params import ScopeMaterialParams
from ..fragments.scope_rules.params import ScopeRulesParams
from .params import SummarizeParams

_TEXT, _WORDS = (
    Path(__file__)
    .with_name("prompt.md")
    .read_text(encoding="utf-8")
    .split("\n<!-- labels -->\n", 1)
)
_ROLE = _TEXT.strip()
_LABELS = json.loads(_WORDS)


def history(params: SummarizeParams, compose: Compose) -> list[str]:
    """BrainPort 仍接收逐条全文与相邻帧去重，编号由 memory_records 统一生成。"""
    return json.loads(
        compose(
            "memory_records",
            MemoryParams(
                mode="summarize", entries=params.entries, verdicts=params.verdicts, serialized=True
            ),
        )
    )


def _feedback(params: SummarizeParams, compose: Compose) -> str:
    """状态表先于最近判定；空依据不生成占位句。"""
    recent = [_LABELS["recent"]]
    recent.append(_LABELS["success"] if params.success else _LABELS["failure"])
    if params.termination:
        recent.append(_LABELS["termination"].format(params.termination))
    if params.judge_reason:
        recent.append(_LABELS["reason"].format(params.judge_reason))
    return "\n".join(recent)


def assemble(params: SummarizeParams, compose: Compose) -> str:
    """共享布局负责块序；规则与材料来自同层判定也在用的两个片段。"""
    material = json.loads(
        compose(
            "scope_material",
            ScopeMaterialParams(
                layer="episode",
                goal=params.goal,
                knowledge=params.knowledge,
                task_memories=params.entries,
                episode_background=params.episode_background,
            ),
        )
    )
    budget = render_budgets(
        [
            BudgetRecord(
                kind="hard",
                scope="episode",
                unit="tasks",
                source="max_steps",
                used=params.steps,
                limit=params.max_steps,
            )
        ]
    )
    return compose(
        "prompt_layout",
        PromptLayoutParams(
            blocks={
                Block.RULES: compose("scope_rules", ScopeRulesParams(layer="episode")),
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

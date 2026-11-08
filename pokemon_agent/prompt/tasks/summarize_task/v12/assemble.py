"""summarize_task v12：与同层判定共用规则与材料，角色句单独成块。"""

import json
from pathlib import Path

from ...budget import BudgetRecord, render_budgets
from ...interfaces.assembly import Compose
from ..fragments.memory_records.params import MemoryParams
from ..fragments.prompt_layout.params import Block, PromptLayoutParams
from ..fragments.scope_material.params import ScopeMaterialParams
from ..fragments.scope_rules.params import ScopeRulesParams
from .params import SummarizeTaskParams

_TEXT, _WORDS = (
    Path(__file__)
    .with_name("prompt.md")
    .read_text(encoding="utf-8")
    .split("\n<!-- labels -->\n", 1)
)
_ROLE = _TEXT.strip()
_LABELS = json.loads(_WORDS)


def history(params: SummarizeTaskParams, compose: Compose) -> list[str]:
    """BrainPort 仍接收逐条全文与相邻帧去重，编号由 memory_records 统一生成。"""
    return json.loads(
        compose(
            "memory_records",
            MemoryParams(
                mode="summarize_task",
                entries=params.entries,
                verdicts=params.verdicts,
                serialized=True,
            ),
        )
    )


def _feedback(params: SummarizeTaskParams, compose: Compose) -> str:
    """task_id 与本层终局同块；空依据不生成占位句。"""
    recent = [_LABELS["recent"]]
    recent.append(_LABELS["success"] if params.success else _LABELS["failure"])
    if params.termination:
        recent.append(_LABELS["termination"].format(params.termination))
    if params.judge_reason:
        recent.append(_LABELS["reason"].format(params.judge_reason))
    return "\n\n".join([_LABELS["task_id"].format(params.task_id), "\n".join(recent)])


def assemble(params: SummarizeTaskParams, compose: Compose) -> str:
    """共享布局负责块序；规则与材料来自同层判定也在用的两个片段。"""
    material = json.loads(
        compose(
            "scope_material",
            ScopeMaterialParams(
                layer="task",
                goal=params.goal,
                knowledge=params.knowledge,
                act_memories=params.entries,
                task_background=params.task_background,
            ),
        )
    )
    budget = render_budgets(
        [
            BudgetRecord(
                kind="hard",
                scope="task",
                unit="actions",
                source="max_steps",
                used=params.steps_used,
                limit=params.max_steps,
            )
        ]
    )
    return compose(
        "prompt_layout",
        PromptLayoutParams(
            blocks={
                Block.RULES: compose("scope_rules", ScopeRulesParams(layer="task")),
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

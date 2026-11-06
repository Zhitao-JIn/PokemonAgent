"""布局唯一出口：本层历史之后追加角色块，决策顺序保持 v4 不变。"""

import re
from pathlib import Path

from ....interfaces.assembly import Compose
from .params import Block, PromptLayoutParams

BLOCK_ORDER: tuple[Block, ...] = (
    Block.RULES,
    Block.KNOWLEDGE,
    Block.GOAL,
    Block.INDEX,
    Block.HISTORY,
    Block.ROLE,
    Block.OBJECTS,
    Block.FEEDBACK,
    Block.FRAME,
    Block.BUDGET,
    Block.HUMAN,
)

DECISION_ORDER: tuple[Block, ...] = (
    Block.RULES,
    Block.KNOWLEDGE,
    Block.GOAL,
    Block.INDEX,
    Block.ACTIONS,
    Block.HISTORY,
    Block.OBJECTS,
    Block.FEEDBACK,
    Block.FRAME,
    Block.OUTCOME,
    Block.BUDGET,
    Block.HUMAN,
)


def assemble(params: PromptLayoutParams, compose: Compose) -> str:
    """前置：规则非空；后置：只渲染非空块，规则独占本次输入之前。"""
    assert params.blocks.get(Block.RULES, "").strip(), "Layout requires rules"
    parts: list[str] = []
    marker = Path(__file__).with_name("prompt.md").read_text(encoding="utf-8").strip()
    order = DECISION_ORDER if Block.ACTIONS in params.blocks else BLOCK_ORDER
    for block in order:
        body = params.blocks.get(block, "")
        if body.strip():
            if block in {Block.RULES, Block.HUMAN}:
                body = re.sub(r"^(#{1,5}) ", r"#\1 ", body, flags=re.MULTILINE)
            parts.append(f"## {block.value}\n\n{body}")
            if block == Block.RULES:
                parts.append(marker)
    result = "\n\n".join(parts) + "\n"
    assert result.startswith(f"## {Block.RULES.value}\n")
    return result

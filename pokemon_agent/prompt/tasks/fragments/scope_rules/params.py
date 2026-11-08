"""判定与总结共用的本层前言；层决定两条规则以哪一种形态出现。"""

from typing import Literal

from pydantic import BaseModel


class ScopeRulesParams(BaseModel):
    """同层 judge 与 summarize 传同一个 layer，规则块因此逐字节相同。"""

    layer: Literal["task", "episode", "run"]

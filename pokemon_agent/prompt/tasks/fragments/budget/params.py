"""预算片段的类型化素材。"""

from typing import Literal

from pydantic import BaseModel

from ....budget import BudgetRecord


class BudgetParams(BaseModel):
    entries: list[BudgetRecord]
    style: Literal["full", "compact"]

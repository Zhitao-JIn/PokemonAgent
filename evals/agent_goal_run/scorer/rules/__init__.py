"""全部机械判据：导入即登记进 `evals.agent_goal_run.scorer.registry.RULES`。只做导入。"""

from __future__ import annotations

from . import (
    battle,
    catch,
    center,
    dialog,
    long,
    mid,
    mid_composition,
    movement,
    recovery,
    script_sequences,
    shop,
)

__all__ = [
    "battle",
    "catch",
    "center",
    "dialog",
    "long",
    "mid",
    "mid_composition",
    "movement",
    "recovery",
    "script_sequences",
    "shop",
]

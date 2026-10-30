"""brain/interface/domain 包：大脑对外契约里内嵌的数据形状。

原来分散在 `schemas/brain/domain/` 下，跟 `world`/`trace`/`providers` 一样，
搬进来跟协议（`brain_port.py` 的 `BrainPort`）同住一包。全部零依赖（只依赖
pydantic），可以放心立即加载。
"""

from __future__ import annotations

from .action import Action, ActionSegment
from .decomposition import Decomposition
from .episode_summary import EpisodeSummary
from .goal import Goal
from .memory_selection import CatalogEntry, ExpansionChoice, SelectExpansionResult
from .model_call import ModelCall
from .results import (
    ChooseResult,
    DecomposeResult,
    JudgeResult,
    PlanResult,
    SummarizeResult,
    SummarizeRunResult,
    VerifyResult,
)
from .run_plan import RunPlan
from .run_summary import RunSummary
from .script_call import ScriptArg, ScriptCall, ScriptSignature
from .verify_verdict import VerifyVerdict

__all__ = [
    "Action",
    "ActionSegment",
    "ChooseResult",
    "CatalogEntry",
    "DecomposeResult",
    "Decomposition",
    "EpisodeSummary",
    "ExpansionChoice",
    "SelectExpansionResult",
    "Goal",
    "JudgeResult",
    "ScriptArg",
    "ScriptCall",
    "ScriptSignature",
    "ModelCall",
    "PlanResult",
    "RunPlan",
    "VerifyVerdict",
    "SummarizeResult",
    "SummarizeRunResult",
    "RunSummary",
    "VerifyResult",
]

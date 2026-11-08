"""Public choose-node runner entry."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .__main__ import EvaluationBatch, ModelInvoker, run_cases

__all__ = ["EvaluationBatch", "ModelInvoker", "run_cases"]


def __getattr__(name: str) -> object:
    if name in __all__:
        from .__main__ import EvaluationBatch, ModelInvoker, run_cases

        exports = {
            "EvaluationBatch": EvaluationBatch,
            "ModelInvoker": ModelInvoker,
            "run_cases": run_cases,
        }
        value = exports[name]
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

"""Retry model calls whose output could not be parsed, and record how many attempts it took."""

from __future__ import annotations

from collections.abc import Callable

from evals.common.node_case import NodeCase, NodeModelOutput

ModelInvoker = Callable[[NodeCase, str, bool], NodeModelOutput]


def with_parse_retries(invoke: ModelInvoker, retries: int) -> ModelInvoker:
    """Wrap an invoker so a parse failure is called again up to `retries` more times.

    The last output is returned with `attempts` set; if every attempt fails to parse the
    final failure is kept and still scored as a parse failure.
    """
    assert retries >= 0, "with_parse_retries() requires retries >= 0"

    def retrying(case: NodeCase, model: str, thinking: bool) -> NodeModelOutput:
        attempts = 0
        while True:
            attempts += 1
            output = invoke(case, model, thinking)
            if not output.parse_failure or attempts > retries:
                return output.model_copy(update={"attempts": attempts})

    return retrying


__all__ = ["ModelInvoker", "with_parse_retries"]

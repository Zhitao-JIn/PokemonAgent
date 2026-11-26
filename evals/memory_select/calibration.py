"""Deterministic selectors for calibrating the evaluation rubric."""

from collections.abc import Sequence

from .schemas import SelectReference, SelectTask


def solve_reference(
    task: SelectTask, reference: SelectReference, library_keys: Sequence[str]
) -> list[str]:
    """Return a copy of the reference's required selections."""
    return list(reference.must_select)


def solve_empty(
    task: SelectTask, reference: SelectReference, library_keys: Sequence[str]
) -> list[str]:
    """Select nothing."""
    return []


def solve_all(
    task: SelectTask, reference: SelectReference, library_keys: Sequence[str]
) -> list[str]:
    """Return every key, with forbidden keys first to exercise the capped result."""
    forbidden = set(reference.must_not_select)
    return sorted(library_keys, key=lambda key: key not in forbidden)


def solve_out_of_scope(
    task: SelectTask, reference: SelectReference, library_keys: Sequence[str]
) -> list[str]:
    """Return every scoped key rejected by the task's boundaries."""
    bounds = task.scope_bounds
    return [key for key in library_keys if bounds.rejects(key)]

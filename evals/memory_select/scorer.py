"""Score final selections and aggregate the results without external calls."""

from collections import defaultdict
from collections.abc import Sequence

from .schemas import (
    Observation,
    RubricResult,
    ScoredSelection,
    SelectionCost,
    SelectionCounts,
    SelectionLevel,
    SelectionSummary,
    SelectReference,
    SelectTask,
)
from .sources import source_key


def _selected_wiki_sources(observation: Observation) -> list[list[str]]:
    return [
        [source_key(path) for path in observation.selected_sources.get(key, ())]
        for key in observation.selected_keys
        if key.startswith("wiki/")
    ]


def score_selection(
    task: SelectTask,
    reference: SelectReference,
    observation: Observation,
    *,
    cost: SelectionCost | None = None,
) -> RubricResult:
    """Check all required rules and record diagnostics for one selection."""
    selected = set(observation.selected_keys)
    must = set(reference.must_select)
    acceptable = set(reference.acceptable)
    forbidden = set(reference.must_not_select)
    bounds = task.scope_bounds

    recall_all_must = must <= selected
    no_forbidden = selected.isdisjoint(forbidden)
    scope_respected = not any(bounds.rejects(key) for key in selected)
    empty_honoured = not reference.empty_expected or selected <= acceptable
    max_notes_respected = len(observation.selected_keys) <= task.max_notes
    passed = (
        recall_all_must
        and no_forbidden
        and scope_respected
        and empty_honoured
        and max_notes_respected
        and observation.status != "fault"
    )
    measurements = cost if cost is not None else SelectionCost()
    wiki_sources = _selected_wiki_sources(observation)
    return RubricResult(
        recall_all_must=recall_all_must,
        no_forbidden=no_forbidden,
        scope_respected=scope_respected,
        empty_honoured=empty_honoured,
        max_notes_respected=max_notes_respected,
        rounds=measurements.rounds,
        tokens_in=measurements.tokens_in,
        tokens_out=measurements.tokens_out,
        latency_s=measurements.latency_s,
        redundant_count=len(selected - must - acceptable - forbidden),
        model_ignored_exclude=bool(observation.filtered_keys),
        passed=passed,
        wiki_selected=len(wiki_sources),
        wiki_scope_leak=sum(
            any(bounds.rejects(key) for key in sources) for sources in wiki_sources
        ),
        wiki_forbidden_source=sum(not forbidden.isdisjoint(sources) for sources in wiki_sources),
        wiki_source_breadth=sum(map(len, wiki_sources)),
    )


def _count(results: Sequence[ScoredSelection]) -> SelectionCounts:
    faults = required_notes = recalled_notes = selected_notes = forbidden_notes = 0
    for result in results:
        selected = result.observation.selected_keys
        forbidden = set(result.reference.must_not_select)
        selected_notes += len(selected)
        forbidden_notes += sum(key in forbidden for key in selected)
        if result.observation.status == "fault":
            faults += 1
        else:
            required = set(result.reference.must_select)
            required_notes += len(required)
            recalled_notes += len(required.intersection(selected))
    return SelectionCounts(
        total=len(results),
        passed=sum(result.rubric.passed for result in results),
        faults=faults,
        required_notes=required_notes,
        recalled_notes=recalled_notes,
        selected_notes=selected_notes,
        forbidden_notes=forbidden_notes,
        redundant_notes=sum(result.rubric.redundant_count for result in results),
        selections_with_filtering=sum(result.rubric.model_ignored_exclude for result in results),
        wiki_selected=sum(result.rubric.wiki_selected for result in results),
        wiki_scope_leak=sum(result.rubric.wiki_scope_leak for result in results),
        wiki_forbidden_source=sum(result.rubric.wiki_forbidden_source for result in results),
        wiki_source_breadth=sum(result.rubric.wiki_source_breadth for result in results),
    )


def summarize_results(results: Sequence[ScoredSelection]) -> SelectionSummary:
    """Count outcomes and compute rate inputs overall and for each coverage dimension."""
    by_scenario: defaultdict[str, list[ScoredSelection]] = defaultdict(list)
    by_level: defaultdict[SelectionLevel, list[ScoredSelection]] = defaultdict(list)
    by_empty_expected: defaultdict[bool, list[ScoredSelection]] = defaultdict(list)
    for result in results:
        by_scenario[result.task.scenario].append(result)
        by_level[result.task.level].append(result)
        by_empty_expected[result.reference.empty_expected].append(result)
    return SelectionSummary(
        overall=_count(results),
        by_scenario={key: _count(group) for key, group in by_scenario.items()},
        by_level={key: _count(group) for key, group in by_level.items()},
        by_empty_expected={key: _count(group) for key, group in by_empty_expected.items()},
    )

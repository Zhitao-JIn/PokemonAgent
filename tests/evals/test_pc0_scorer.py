"""Each mandatory check and the aggregate denominators have an independent example."""

from typing import Literal

import pytest
from pydantic import ValidationError

from evals.memory_select import (
    Observation,
    ScoredSelection,
    SelectionCost,
    SelectionLevel,
    SelectionStatus,
    SelectReference,
    SelectTask,
    score_selection,
    summarize_results,
)

RELATED = "campaign/c/run/r/episode/e/task/prior"
EXCLUDED = "campaign/c/run/r/episode/e/task/current"
FOREIGN = "campaign/c/run/r/episode/elsewhere/task/prior"
EXCLUDED_LOOKALIKE = "campaign/c/run/r/episode/e/task/current-other"
RequiredCheck = Literal[
    "recall_all_must",
    "no_forbidden",
    "scope_respected",
    "empty_honoured",
    "max_notes_respected",
]


def make_task(level: SelectionLevel = "task", scenario: str = "direct") -> SelectTask:
    return SelectTask(
        task_id="question",
        scenario=scenario,
        level=level,
        campaign_id="c",
        run_id="r",
        episode_id="e",
        scope_task_id="current",
        situation="Find the shop",
        max_notes=2,
        library="fixture",
        source="synthetic",
        review="draft",
        tags=[],
    )


def make_reference(*, empty_expected: bool = False) -> SelectReference:
    return SelectReference(
        must_select=[] if empty_expected else [RELATED],
        acceptable=["hint"],
        must_not_select=["wrong"],
        empty_expected=empty_expected,
        rationale="Use the prior route to the shop.",
    )


@pytest.mark.parametrize(
    ("keys", "empty_expected", "failed_check"),
    [
        ([RELATED, "hint"], False, None),
        ([RELATED, EXCLUDED_LOOKALIKE], False, None),
        (["hint"], True, None),
        ([], True, None),
        ([], False, "recall_all_must"),
        ([RELATED, "wrong"], False, "no_forbidden"),
        ([RELATED, EXCLUDED], False, "scope_respected"),
        ([RELATED, FOREIGN], False, "scope_respected"),
        (["extra"], True, "empty_honoured"),
        ([RELATED, "hint", "hint"], False, "max_notes_respected"),
    ],
)
def test_each_mandatory_check_can_independently_fail(
    keys: list[str], empty_expected: bool, failed_check: RequiredCheck | None
) -> None:
    task = make_task()
    reference = make_reference(empty_expected=empty_expected)
    observation = Observation(
        selected_keys=keys, filtered_keys=[], status="ok" if keys else "empty", fault_code=None
    )

    result = score_selection(task, reference, observation)

    assert result.recall_all_must is (failed_check != "recall_all_must")
    assert result.no_forbidden is (failed_check != "no_forbidden")
    assert result.scope_respected is (failed_check != "scope_respected")
    assert result.empty_honoured is (failed_check != "empty_honoured")
    assert result.max_notes_respected is (failed_check != "max_notes_respected")
    assert result.passed is (failed_check is None)


def test_redundancy_filtering_and_cost_are_diagnostic_only() -> None:
    observation = Observation(
        selected_keys=[RELATED, "optional-extra"],
        filtered_keys=[EXCLUDED],
        status="ok",
        fault_code=None,
    )
    cost = SelectionCost(rounds=1, tokens_in=100, tokens_out=20, latency_s=0.25)

    result = score_selection(make_task(), make_reference(), observation, cost=cost)

    assert result.passed
    assert result.redundant_count == 1
    assert result.model_ignored_exclude
    assert (result.rounds, result.tokens_in, result.tokens_out, result.latency_s) == (
        1,
        100,
        20,
        0.25,
    )


def scored_case(
    task: SelectTask, reference: SelectReference, keys: list[str], status: SelectionStatus
) -> ScoredSelection:
    observation = Observation(
        selected_keys=keys,
        filtered_keys=[],
        status=status,
        fault_code="transport" if status == "fault" else None,
    )
    return ScoredSelection(
        task=task,
        reference=reference,
        observation=observation,
        rubric=score_selection(task, reference, observation),
    )


def test_summary_groups_results_and_excludes_faults_from_required_recall() -> None:
    reference = make_reference()
    episode = make_task("episode")
    results = [
        scored_case(make_task(), reference, [RELATED], "ok"),
        scored_case(episode, reference, ["wrong"], "ok"),
        scored_case(episode, reference, [RELATED], "fault"),
        scored_case(make_task("run", "empty"), make_reference(empty_expected=True), [], "empty"),
    ]

    summary = summarize_results(results)

    assert results[2].rubric.recall_all_must
    assert not results[2].rubric.passed
    assert summary.overall.total == 4
    assert summary.overall.pass_rate == 0.5
    assert summary.overall.faults == 1
    assert summary.overall.fault_rate == 0.25
    assert summary.overall.required_notes == 2
    assert summary.overall.recalled_notes == 1
    assert summary.overall.must_recall_rate == 0.5
    assert summary.overall.misselection_rate == pytest.approx(1 / 3)
    assert summary.by_scenario["direct"].pass_rate == pytest.approx(1 / 3)
    assert summary.by_scenario["empty"].pass_rate == 1
    assert summary.by_level["run"].pass_rate == 1
    assert summary.by_level["episode"].pass_rate == 0
    assert summary.by_level["task"].pass_rate == 1
    assert summary.by_empty_expected[True].pass_rate == 1
    assert summary.by_empty_expected[False].faults == 1
    assert summary.by_scenario["empty"].must_recall_rate is None
    assert summary.by_scenario["empty"].misselection_rate is None


def test_empty_expected_reference_cannot_require_a_selection() -> None:
    with pytest.raises(ValidationError, match="empty_expected requires an empty must_select"):
        SelectReference(
            must_select=[RELATED],
            acceptable=[],
            must_not_select=[],
            empty_expected=True,
            rationale="Inconsistent reference.",
        )


def test_wiki_sources_count_pages_without_changing_mandatory_checks() -> None:
    task = make_task().model_copy(update={"max_notes": 4})
    reference = make_reference()
    observation = Observation(
        selected_keys=[RELATED, "wiki/route.md", "wiki/rumours.md", "wiki/no-sources.md"],
        selected_sources={
            "wiki/route.md": [
                f"units/{RELATED}/note.md",
                f"units/{EXCLUDED}/note.md",
                f"units/{FOREIGN}/note.md",
                "wrong",
                "wrong",
            ],
            "wiki/rumours.md": [RELATED, "wrong"],
        },
        filtered_keys=[],
        status="ok",
        fault_code=None,
    )

    result = score_selection(task, reference, observation)
    scored = ScoredSelection(task=task, reference=reference, observation=observation, rubric=result)
    summary = summarize_results([scored, scored])

    assert result.passed
    assert result.scope_respected and result.no_forbidden and result.recall_all_must
    assert result.wiki_selected == 3
    assert result.wiki_scope_leak == 1
    assert result.wiki_forbidden_source == 2
    assert result.wiki_source_breadth == 7
    assert summary.overall.wiki_selected == 6
    assert summary.overall.wiki_scope_leak == 2
    assert summary.overall.wiki_forbidden_source == 4
    assert summary.overall.wiki_source_breadth == 14


def test_a_wiki_citation_does_not_satisfy_the_direct_mandatory_check() -> None:
    observation = Observation(
        selected_keys=["wiki/route.md"],
        selected_sources={"wiki/route.md": [RELATED]},
        filtered_keys=[],
        status="ok",
        fault_code=None,
    )

    result = score_selection(make_task(), make_reference(), observation)

    assert not result.recall_all_must
    assert not result.passed

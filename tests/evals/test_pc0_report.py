"""Validate the report identity and reject unconfirmed full runs."""

from datetime import date

import pytest
from pydantic import ValidationError

from evals.memory_select import (
    ReportHeader,
    SelectionReport,
    build_report,
    compare_reports,
    header_differences,
)
from evals.memory_select.__main__ import main
from evals.memory_select.cost import SelectCost, summarize_cost


def header() -> ReportHeader:
    return ReportHeader(
        dataset_version="fixture-v2",
        base_library_hash="lib",
        scorer_version="score",
        memlab_version="v3",
        prompt_version="prompt",
        model="claude-haiku-5-5",
        date=date(2026, 11, 26),
    )


def test_pc0_report_header_contains_the_required_version_fields() -> None:
    report = build_report(header(), [], [], target_selects=90, stop_reason=None)

    assert report.header.model_dump(mode="json") == {
        "dataset_version": "fixture-v2",
        "base_library_hash": "lib",
        "wiki_hash": "none",
        "tree_hash": "unrecorded",
        "memlab_config": {},
        "scorer_version": "score",
        "memlab_version": "v3",
        "prompt_version": "prompt",
        "model": "claude-haiku-5-5",
        "date": "2026-11-26",
    }
    assert compare_reports(report, report) == (report, report)


@pytest.mark.parametrize("field", ["dataset_version", "base_library_hash", "scorer_version"])
def test_pc0_report_rejects_incomparable_baselines(field: str) -> None:
    left = build_report(header(), [], [], target_selects=90, stop_reason=None)
    right = left.model_copy(update={"header": header().model_copy(update={field: "changed"})})

    with pytest.raises(ValueError, match=field):
        compare_reports(left, right)


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        ["--budget-cny", "5"],
        ["--confirmed-by-user"],
        ["--confirmed-by-user", "--budget-cny", "nan"],
    ],
)
def test_pc0_cli_refuses_full_without_positive_budget_and_confirmation(
    arguments: list[str],
) -> None:
    with pytest.raises(SystemExit) as error:
        main(["full", *arguments])

    assert error.value.code == 2


def test_pc0_cost_keeps_first_latency_in_p95_and_max() -> None:
    costs = [
        SelectCost(
            task_id="trial-task",
            repeat_index=index,
            latency_s=latency,
            turns=1,
            input_tokens=10,
            output_tokens=1,
            cost_usd=0.001,
            cost_cny=0.0072,
            source="ledger",
        )
        for index, latency in enumerate((4.0, 1.0, 2.0))
    ]

    report = summarize_cost(costs, 90)

    assert report.latency.cold_start_s == report.latency.p95_s == report.latency.max_s == 4.0
    assert report.latency.p50_s == 1.5


def test_pc0_reports_compare_treatments_and_show_changed_fields() -> None:
    left = build_report(header(), [], [], target_selects=90, stop_reason=None)
    treatment = header().model_copy(
        update={
            "wiki_hash": "wiki-digest",
            "tree_hash": "tree-digest",
            "memlab_config": {"agent.inject_index": True, "domain.index_depth": 4},
        }
    )
    right = build_report(treatment, [], [], target_selects=90, stop_reason=None)

    assert compare_reports(left, right) == (left, right)
    assert header_differences(left.header, left.header) == {}
    assert header_differences(left.header, right.header) == {
        "wiki_hash": ("none", "wiki-digest"),
        "tree_hash": ("unrecorded", "tree-digest"),
        "memlab_config": ({}, {"agent.inject_index": True, "domain.index_depth": 4}),
    }


def test_pc0_report_rejects_old_header_with_only_library_hash() -> None:
    report = build_report(header(), [], [], target_selects=90, stop_reason=None)
    payload = report.model_dump(mode="json")
    old_header = payload["header"]
    old_header["library_hash"] = old_header.pop("base_library_hash")
    for key in ("wiki_hash", "tree_hash", "memlab_config"):
        old_header.pop(key)

    with pytest.raises(ValidationError, match="header.base_library_hash") as error:
        SelectionReport.model_validate(payload)

    assert any(
        item["loc"] == ("header", "base_library_hash") and item["type"] == "missing"
        for item in error.value.errors()
    )

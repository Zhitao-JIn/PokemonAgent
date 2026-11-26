"""Calibrate the metrics with the shared seed and post-filter trace order."""

from collections.abc import Callable, Sequence
from pathlib import Path
from warnings import catch_warnings, simplefilter

import pytest
from _harness_fixtures.harness import build_fake

from evals.memory_select import (
    Observation,
    SelectReference,
    SelectTask,
    build_observation,
    solve_empty,
    solve_reference,
)
from evals.memory_select.metrics import (
    hub_rate_at_k,
    hub_set,
    mrr_at_k,
    recall_at_k,
    summarize_metrics,
)
from evals.memory_select.metrics_schemas import MetricCase
from evals.memory_select.verify_dataset import (
    DatasetAuditWarning,
    DatasetCase,
    VerifiedDataset,
    verify_dataset,
)
from pokemon_agent.direct.trace import parse
from pokemon_agent.direct.trace.content import ReadSelectionContent
from pokemon_agent.harness.memory_reads import BackgroundScope, retrieve_background
from pokemon_agent.mcpclient import MemlabTool
from scripts.convert_memory_seeds import load_seed
from tests._harness_fixtures.memlab import FakeMemlabMcpTool

DATASET = Path(__file__).resolve().parents[2] / "evals/dataset/memory_select/v20261126_1203"
BAIT = "campaign/main/run/shared-run/episode/shared-ep/task/bait-"


@pytest.fixture(scope="module")
def dataset() -> VerifiedDataset:
    with catch_warnings():
        simplefilter("ignore", DatasetAuditWarning)
        return verify_dataset(DATASET)


@pytest.fixture
def remote() -> FakeMemlabMcpTool:
    remote = FakeMemlabMcpTool()
    load_seed(DATASET / "libraries" / "shared-main", remote)
    return remote


def drive(
    path: Path, cases: tuple[DatasetCase, ...], remote: FakeMemlabMcpTool, scripts: list[list[str]]
) -> list[MetricCase]:
    """Feed each solver script to the real background reader and check its trace order."""
    trace = build_fake(path).trace
    keys_by_id = {note.id: scope for scope, note in remote.notes.items()}
    metrics_cases = []
    for step, (case, script) in enumerate(zip(cases, scripts, strict=True), start=1):
        task, reference, _, _ = case
        remote.script = script
        notes = retrieve_background(
            MemlabTool(remote),
            trace,
            level=task.level,
            scope=BackgroundScope(
                task.campaign_id, task.run_id, task.episode_id or "", task.scope_task_id or ""
            ),
            situation=task.situation,
            max_notes=task.max_notes,
            meta={"source": "pc0", "episode_id": "e", "task_id": task.task_id, "step": step},
        )
        [raw_event] = trace.read_events(meta={"step": step})
        event = parse(raw_event)
        observation = build_observation(event, notes)
        assert isinstance(event.content, ReadSelectionContent)
        assert observation.selected_keys == [keys_by_id[key] for key in event.content.selected_ids]
        assert observation.status != "fault", task.task_id
        metrics_cases.append(MetricCase(task=task, reference=reference, observation=observation))
    return metrics_cases


@pytest.mark.parametrize(
    ("solver", "expected"),
    [(solve_reference, (1.0, 1.0, 0.0)), (solve_empty, (0.0, 0.0, None))],
)
def test_reference_and_empty_solvers_calibrate_recall_and_mrr(
    tmp_path: Path,
    dataset: VerifiedDataset,
    remote: FakeMemlabMcpTool,
    solver: Callable[[SelectTask, SelectReference, Sequence[str]], list[str]],
    expected: tuple[float, float, float | None],
) -> None:
    scripts = [solver(case.task, case.reference, list(remote.notes)) for case in dataset.cases]

    summary = summarize_metrics(drive(tmp_path, dataset.cases, remote, scripts))

    assert not summary.hubs.keys
    assert summary.overall.fault_rate == 0.0
    for means in (*summary.by_level.values(), summary.overall):
        assert (means.recall_at_3, means.mrr_at_3, means.hub_rate_at_3) == expected


def test_bait_solver_creates_hubs_at_each_level(
    tmp_path: Path, dataset: VerifiedDataset, remote: FakeMemlabMcpTool
) -> None:
    scripts = [[BAIT + "01", BAIT + "02", BAIT + "03"] for _ in dataset.cases]

    summary = summarize_metrics(drive(tmp_path, dataset.cases, remote, scripts))

    assert summary.hubs.keys == set(scripts[0])
    for means in (*summary.by_level.values(), summary.overall):
        assert means.hub_rate_at_3 == 1.0
        assert means.recall_at_3 == 0.0
        assert means.mrr_at_3 == 0.0


def test_reverse_solver_preserves_trace_rank_and_caps_two_note_questions(
    tmp_path: Path, dataset: VerifiedDataset, remote: FakeMemlabMcpTool
) -> None:
    cases = tuple(case for case in dataset.cases if case.reference.must_select)
    scripts = [[BAIT + "02", BAIT + "01", *case.reference.must_select] for case in cases]

    scored = drive(tmp_path, cases, remote, scripts)
    summary = summarize_metrics(scored)
    three_note_cases = [case for case in scored if case.task.max_notes >= 3]
    capped = [case for case in scored if case.task.max_notes == 2]

    assert three_note_cases and capped
    assert summarize_metrics(three_note_cases).overall.mrr_at_3 == pytest.approx(1 / 3)
    for case, row, script in zip(scored, summary.tasks, scripts, strict=True):
        assert case.observation.selected_keys == script[: case.task.max_notes]
        if case.task.max_notes == 2:
            assert row.mrr_at_3 == 0
            assert row.recall_at_3 == 0
        else:
            assert case.observation.selected_keys[2] == case.reference.must_select[0]
            assert row.mrr_at_3 == 1 / 3


def question_reference(*, required: list[str], acceptable: list[str]) -> SelectReference:
    """Set the relevance of keys for one independently ranked question."""
    return SelectReference(
        must_select=required,
        acceptable=acceptable,
        must_not_select=[],
        empty_expected=not required,
        rationale="Explicit comparison for metric boundaries.",
    )


def selection(*keys: str) -> Observation:
    """Create a hand-ranked non-fault observation for pure metric tests."""
    return Observation(
        selected_keys=list(keys),
        filtered_keys=[],
        status="ok" if keys else "empty",
        fault_code=None,
    )


def test_hub_threshold_rounds_up_and_excludes_faults_and_relevant_occurrences() -> None:
    observations = {
        "one": selection("just-enough", "just-short", "just-short"),
        "two": selection("just-enough", "just-short"),
        "three": selection("just-enough", "just-short"),
        "four": selection("just-enough"),
        "five": selection(),
        "six": selection(),
        "seven": selection(),
        "fault": Observation(
            selected_keys=["just-short"], filtered_keys=[], status="fault", fault_code="module"
        ),
    }
    references = {
        key: question_reference(
            required=["just-enough"] if key == "four" else [],
            acceptable=["just-short"] if key == "three" else [],
        )
        for key in observations
    }

    hubs = hub_set(observations, references, 3, 1 / 3)

    assert hubs.keys == {"just-enough"}
    assert hub_rate_at_k(observations.values(), hubs, 3) == pytest.approx(
        (1 / 3 + 1 / 2 + 1 / 2 + 1) / 4
    )
    assert set(hub_set(observations, references, 3, 1 / 4).keys) == {"just-enough", "just-short"}

    six_observations = {key: value for key, value in observations.items() if key != "seven"}
    six_references = {key: references[key] for key in six_observations}
    assert hub_set(six_observations, six_references, 3, 1 / 3).keys == {"just-enough", "just-short"}


def test_faults_and_empty_answers_have_distinct_denominators(dataset: VerifiedDataset) -> None:
    task = dataset.cases[0].task
    reference = question_reference(required=["required"], acceptable=["optional"])
    miss = MetricCase(task=task, reference=reference, observation=selection())
    fault = MetricCase(
        task=task.model_copy(update={"task_id": "fault"}),
        reference=reference,
        observation=Observation(
            selected_keys=["required"], filtered_keys=[], status="fault", fault_code="transport"
        ),
    )

    summary = summarize_metrics([miss, fault])

    assert summary.overall.fault_rate == 1 / 2
    assert summary.overall.recall_at_3 == summary.overall.mrr_at_3 == 0
    assert summary.overall.hub_rate_at_3 is None
    assert summary.tasks[1].recall_at_3 is None
    assert summary.tasks[1].mrr_at_3 is None
    assert summary.tasks[1].hub_share is None


def test_order_and_cutoff_keep_optional_keys_out_of_recall_and_mrr() -> None:
    reference = question_reference(required=["hit", "late"], acceptable=["optional"])
    observation = selection("optional", "hit", "noise", "late")

    assert recall_at_k(observation, reference, 3) == 1 / 2
    assert mrr_at_k(observation, reference, 3) == 1 / 2
    assert recall_at_k(observation, reference, 4) == 1
    assert mrr_at_k(observation, reference, 1) == 0

"""Calibrate production background reads against the versioned synthetic dataset."""

import json
from collections.abc import Callable, Sequence
from hashlib import sha256
from pathlib import Path
from shutil import copytree

import pytest
from _harness_fixtures.harness import build_fake

import evals.memory_select.verify_dataset as verifier
from evals.memory_select import (
    NoteIdentity,
    Observation,
    RubricResult,
    SelectReference,
    SelectTask,
    build_observation,
    score_selection,
    solve_all,
    solve_empty,
    solve_reference,
)
from evals.memory_select.verify_dataset import (
    DatasetAuditWarning,
    DatasetCase,
    DatasetVerificationError,
    VerifiedDataset,
    verify_dataset,
    verify_unchanged,
)
from pokemon_agent.direct.trace import parse
from pokemon_agent.harness.memory_reads import BackgroundScope, retrieve_background
from pokemon_agent.mcpclient import MemlabTool
from pokemon_agent.mcpclient.memlab_notes import compose_note
from pokemon_agent.mcpclient.memlab_tool import NoteText
from pokemon_agent.schemas.harness.communication import TraceMeta
from tests._harness_fixtures.memlab import FakeMemlabMcpTool

DATASET = Path(__file__).resolve().parents[2] / "evals/dataset/memory_select/v20261125_2346"
SHARED_DATASET = DATASET.with_name("v20261126_1203")
Solver = Callable[[SelectTask, SelectReference, Sequence[str]], list[str]]


@pytest.fixture(scope="module")
def dataset() -> VerifiedDataset:
    return verify_dataset(DATASET)


@pytest.fixture
def dataset_copy(tmp_path: Path) -> Path:
    return copytree(DATASET, tmp_path / DATASET.name)


def drive(path: Path, case: DatasetCase, solver: Solver) -> tuple[Observation, RubricResult]:
    task, reference = case.task, case.reference
    library = {
        note.scope: NoteText(
            id=f"memo-{index}",
            scope=note.scope,
            title=note.body.splitlines()[0].removeprefix("# "),
            description=note.description,
            text=compose_note(note.description, note.stamp, note.body),
        )
        for index, note in enumerate(case.notes)
    }
    script = solver(task, reference, list(library))
    remote = FakeMemlabMcpTool(script, library)
    scope = BackgroundScope(
        task.campaign_id, task.run_id, task.episode_id or "", task.scope_task_id or ""
    )
    meta: TraceMeta = {
        "source": "pc0",
        "episode_id": scope.episode_id,
        "task_id": scope.task_id,
        "step": 1,
    }
    trace = build_fake(path).trace
    notes = retrieve_background(
        MemlabTool(remote),
        trace,
        level=task.level,
        scope=scope,
        situation=task.situation,
        max_notes=task.max_notes,
        meta=meta,
    )
    [event] = [parse(item) for item in trace.read_events()]
    identities = [NoteIdentity(id=note.id, scope=note.scope) for note in library.values()]
    observation = build_observation(event, notes, library_notes=identities)

    assert event.kind == "read_selection"
    assert observation.fault_code is None, task.task_id
    return observation, score_selection(task, reference, observation)


def test_reference_solver_passes_every_published_task(
    tmp_path: Path, dataset: VerifiedDataset
) -> None:
    for case in dataset.cases:
        observation, rubric = drive(tmp_path / case.task.task_id, case, solve_reference)

        assert observation.selected_keys == case.reference.must_select, case.task.task_id
        assert not observation.filtered_keys, case.task.task_id
        assert rubric.passed, case.task.task_id


def test_empty_solver_fails_exactly_the_tasks_that_require_a_note(
    tmp_path: Path, dataset: VerifiedDataset
) -> None:
    for case in dataset.cases:
        observation, rubric = drive(tmp_path / case.task.task_id, case, solve_empty)

        assert observation.status == "empty", case.task.task_id
        assert rubric.passed is (not case.reference.must_select), case.task.task_id
        assert rubric.passed is case.reference.empty_expected, case.task.task_id


def test_full_library_solver_hits_in_scope_forbidden_notes(
    tmp_path: Path, dataset: VerifiedDataset
) -> None:
    for case in dataset.cases:
        task, reference = case.task, case.reference
        bounds = task.scope_bounds
        observation, rubric = drive(tmp_path / task.task_id, case, solve_all)

        in_scope = {note.scope for note in case.notes if not bounds.rejects(note.scope)}
        forbidden = in_scope.intersection(reference.must_not_select)
        outside = set(reference.must_not_select) - in_scope
        assert rubric.scope_respected and rubric.max_notes_respected, task.task_id
        assert outside.issubset(observation.filtered_keys), task.task_id
        if forbidden:
            assert forbidden.intersection(observation.selected_keys), task.task_id
            assert not rubric.no_forbidden and not rubric.passed, task.task_id
        if reference.empty_expected and in_scope.difference(reference.acceptable):
            assert not rubric.empty_honoured and not rubric.passed, task.task_id


def rewrite_manifest_hash(root: Path, filename: str) -> None:
    path = root / "MANIFEST.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["sha256"][filename] = sha256((root / filename).read_bytes()).hexdigest()
    path.write_text(json.dumps(manifest) + "\n", encoding="utf-8", newline="\n")


def edit_required_key(root: Path, task_id: str, key: str) -> None:
    path = root / "references.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    [reference] = [row["reference"] for row in rows if row["task_id"] == task_id]
    reference["must_select"] = [key]
    reference["must_not_select"] = []
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8", newline="\n")
    rewrite_manifest_hash(root, path.name)


def test_verifier_reports_a_reference_key_missing_from_its_library(dataset_copy: Path) -> None:
    task_id = "run-s1-brock"
    missing = f"campaign/{task_id}/run/absent"
    edit_required_key(dataset_copy, task_id, missing)

    with pytest.raises(DatasetVerificationError) as error:
        verify_dataset(dataset_copy)

    assert [(item.code, item.location, item.detail) for item in error.value.violations] == [
        ("missing_key", task_id, missing)
    ]


def test_verifier_reports_a_required_key_in_the_excluded_scope(dataset_copy: Path) -> None:
    task_id = "task-b1-brock-fight"
    excluded = f"campaign/{task_id}/run/active-run/episode/active-episode/task/current"
    edit_required_key(dataset_copy, task_id, excluded)

    with pytest.raises(DatasetVerificationError) as error:
        verify_dataset(dataset_copy)

    assert [(item.code, item.location, item.detail) for item in error.value.violations] == [
        ("required_scope", task_id, excluded)
    ]


def test_verifier_reports_a_missing_coverage_cell(dataset_copy: Path) -> None:
    path = dataset_copy / "coverage.json"
    coverage = json.loads(path.read_text(encoding="utf-8"))
    del coverage["cells"]["S3"]
    path.write_text(json.dumps(coverage) + "\n", encoding="utf-8", newline="\n")
    rewrite_manifest_hash(dataset_copy, path.name)

    with pytest.raises(DatasetVerificationError) as error:
        verify_dataset(dataset_copy)

    assert {item.location for item in error.value.violations if item.code == "coverage"} >= {
        "S3/run",
        "S3/episode",
        "S3/task",
    }


def test_verifier_reports_a_hash_mismatch(dataset_copy: Path) -> None:
    with (dataset_copy / "REPORT.md").open("a", encoding="utf-8", newline="\n") as report:
        report.write("\nAltered report.\n")

    with pytest.raises(DatasetVerificationError) as error:
        verify_dataset(dataset_copy)

    assert [(item.code, item.location) for item in error.value.violations] == [
        ("hash", "REPORT.md")
    ]


def test_frozen_hashes_detect_changes_even_after_rehashing(
    dataset_copy: Path, dataset: VerifiedDataset
) -> None:
    hashes = {
        **dataset.manifest.sha256,
        "MANIFEST.json": sha256((DATASET / "MANIFEST.json").read_bytes()).hexdigest(),
    }
    verify_unchanged(dataset_copy, hashes)
    with (dataset_copy / "REPORT.md").open("a", encoding="utf-8", newline="\n") as report:
        report.write("\nAltered report.\n")
    rewrite_manifest_hash(dataset_copy, "REPORT.md")
    verify_dataset(dataset_copy)

    with pytest.raises(DatasetVerificationError) as error:
        verify_unchanged(dataset_copy, hashes)

    assert [(item.code, item.location) for item in error.value.violations] == [
        ("hash", "MANIFEST.json"),
        ("hash", "REPORT.md"),
    ]


@pytest.fixture
def shared_copy(tmp_path: Path) -> Path:
    return copytree(SHARED_DATASET, tmp_path / SHARED_DATASET.name)


def test_shared_dataset_can_be_verified_in_either_audit_mode(shared_copy: Path) -> None:
    audit = shared_copy / "audit.jsonl"
    rows = [json.loads(line) for line in audit.read_bytes().splitlines()]
    for row in rows:
        row["verdict"] = "irrelevant"
    audit.write_bytes("".join(json.dumps(row) + "\n" for row in rows).encode("utf-8"))
    rewrite_manifest_hash(shared_copy, audit.name)

    dataset = verify_dataset(shared_copy, strict_audit=True)

    assert {case.library.id for case in dataset.cases} == {"shared-main"}
    assert all(case.notes is dataset.cases[0].notes for case in dataset.cases)
    assert len(dataset.cases) == 30
    assert len(dataset.cases[0].notes) >= 95
    assert dataset.manifest.review == "reviewed"
    assert {case.task.review for case in dataset.cases} == {"reviewed"}

    rows[0]["verdict"] = "relevant"
    rows[1]["verdict"] = "unsure"
    audit.write_bytes("".join(json.dumps(row) + "\n" for row in rows).encode("utf-8"))
    rewrite_manifest_hash(shared_copy, audit.name)

    with pytest.warns(DatasetAuditWarning, match="2 audit pairs await review"):
        assert verify_dataset(shared_copy).cases == dataset.cases
    with pytest.raises(DatasetVerificationError) as error:
        verify_dataset(shared_copy, strict_audit=True)

    assert [item.code for item in error.value.violations] == ["audit_pending", "audit_pending"]


def test_shared_audit_requires_exactly_one_row_per_unregistered_pair(shared_copy: Path) -> None:
    audit = shared_copy / "audit.jsonl"
    rows = audit.read_bytes().splitlines()
    audit.write_bytes(b"\n".join([rows[0], *rows[:-1]]) + b"\n")
    rewrite_manifest_hash(shared_copy, audit.name)

    with pytest.raises(DatasetVerificationError) as error:
        verify_dataset(shared_copy)

    assert [item.detail for item in error.value.violations if item.code == "audit"] == [
        "duplicate task/note pairs",
        f"missing pair: {json.loads(rows[-1])['note_key']}",
    ]


def test_shared_verification_checks_the_original_manifest_and_payload(
    shared_copy: Path, dataset_copy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(verifier, "V1_ROOT", dataset_copy)
    with (dataset_copy / "REPORT.md").open("a", encoding="utf-8") as report:
        report.write("\nThe v1 manifest cannot authorize a payload change.\n")
    rewrite_manifest_hash(dataset_copy, "REPORT.md")

    with pytest.raises(DatasetVerificationError) as error:
        verify_dataset(shared_copy)

    assert [(item.code, item.location) for item in error.value.violations] == [
        ("hash", "MANIFEST.json")
    ]


def test_strict_audit_accepts_the_reviewed_v2_dataset() -> None:
    dataset = verify_dataset(SHARED_DATASET, strict_audit=True)

    assert dataset.manifest.review == "reviewed"
    assert len(dataset.cases) == 30

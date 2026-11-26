"""Verify a frozen memory-selection dataset without starting memlab or a model."""

import argparse
import re
from collections.abc import Iterable, Mapping
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Literal, NamedTuple, TypeVar
from warnings import warn

from pydantic import BaseModel, ConfigDict, Field

from evals.dataset.errors import DatasetError
from evals.dataset.io import contained_file
from evals.memory_select import Library, SelectionLevel, SelectReference, SelectTask
from pokemon_agent.mcpclient.memlab_notes import compose_note, parse_unit_note
from pokemon_agent.mcpclient.memlab_tool import MemoryEvent, UnitNote

V1_VERSION = "v20261125_2346"
V1_ROOT = Path(__file__).resolve().parents[1] / "dataset" / "memory_select" / V1_VERSION
V1_MANIFEST_HASH = "d7c509b521fb237cc75c4f5d475cbbadd5f1c62664157301f29c20ba46406bf0"
SHARED_LIBRARY = "shared-main"
SHARED_RUN = "shared-run"
SHARED_EPISODE = "shared-ep"
BAIT_SCOPE = re.compile(
    r"campaign/main/run/shared-run/episode/shared-ep/task/bait-(?:0[1-9]|[1-9][0-9])"
)
LEVELS: tuple[SelectionLevel, ...] = ("run", "episode", "task")
GOLDEN_CELLS = ("S1", "S4", "S5", "B1")
CELL_LIMITS = {
    "S1": (1, 2),
    "S2": (1, 1),
    "S3": (1, 1),
    "S4": (1, 2),
    "S5": (1, 1),
    "R1": (1, 1),
    "R2": (1, 1),
    "R3": (1, 1),
    "B1": (1, 1),
    "B2": (1, 1),
}


class Violation(NamedTuple):
    code: str
    location: str
    detail: str


class DatasetVerificationError(DatasetError):
    """All violations found in one verification pass."""

    def __init__(self, violations: Iterable[Violation]) -> None:
        self.violations = tuple(violations)
        super().__init__(
            "\n".join(f"[{item.code}] {item.location}: {item.detail}" for item in self.violations)
        )


class DatasetAuditWarning(UserWarning):
    """A complete shared dataset has audit pairs awaiting a design decision."""


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DatasetManifest(_Record):
    version: str
    task_count: int
    source: str
    review: Literal["draft", "reviewed", "retired"]
    contract_version: str
    domain_yaml: str
    domain_yaml_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    splits: dict[Literal["capability", "golden", "regression", "calibration"], list[str]]
    sha256: dict[str, str]


class _ReferenceRow(_Record):
    task_id: str
    reference: SelectReference


class _Coverage(_Record):
    cells: dict[str, dict[SelectionLevel, list[str]]]


class _SharedCoverage(_Coverage):
    hub_baits: list[str]


class _AuditRow(_Record):
    task_id: str
    note_key: str
    verdict: Literal["irrelevant", "relevant", "unsure"]


class DatasetCase(NamedTuple):
    task: SelectTask
    reference: SelectReference
    library: Library
    notes: tuple[UnitNote, ...]


class VerifiedDataset(NamedTuple):
    manifest: DatasetManifest
    cases: tuple[DatasetCase, ...]


_RecordType = TypeVar("_RecordType", bound=BaseModel)


def _read(
    root: Path, name: str, model: type[_RecordType], issues: list[Violation], *, lines: bool = False
) -> list[_RecordType]:
    try:
        raw = contained_file(root, name).read_bytes()
        contents = raw.decode("utf-8")
    except (DatasetError, OSError, ValueError) as error:
        issues.append(Violation("record", name, str(error)))
        return []
    if b"\r" in raw or contents.startswith("\ufeff"):
        issues.append(Violation("record", name, "expected LF and UTF-8 without BOM"))
    rows = contents.split("\n") if lines else [contents]
    records: list[_RecordType] = []
    for line, row in enumerate(rows, 1):
        if lines and line == len(rows) and not row:
            continue
        try:
            records.append(model.model_validate_json(row))
        except ValueError as error:
            issues.append(Violation("record", f"{name}:{line}", str(error)))
    return records


def _hash_issues(
    root: Path, expected: Mapping[str, str], *, include_manifest: bool
) -> Iterable[Violation]:
    if not root.is_dir():
        yield Violation("hash", root.name, "version directory does not exist")
    files = {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()}
    if not include_manifest:
        files.discard("MANIFEST.json")
    for name in sorted(files ^ expected.keys()):
        reason = "unlisted file" if name in files else "listed file is missing"
        yield Violation("hash", name, reason)
    for name in sorted(files & expected.keys()):
        try:
            actual = sha256(contained_file(root, name).read_bytes()).hexdigest()
        except (DatasetError, OSError) as error:
            yield Violation("hash", name, str(error))
            continue
        if actual != expected[name]:
            yield Violation("hash", name, f"expected {expected[name]}, got {actual}")


def verify_unchanged(root: Path, hashes: Mapping[str, str]) -> None:
    """Compare version files with a trusted older hash list and report all byte changes.

    Include the MANIFEST.json digest to also pin the bytes of the manifest itself.
    """
    issues = tuple(_hash_issues(root, hashes, include_manifest="MANIFEST.json" in hashes))
    if issues:
        raise DatasetVerificationError(issues)


def _manifest_issues(
    root: Path, manifest: DatasetManifest, tasks: Mapping[str, SelectTask], *, shared: bool
) -> Iterable[Violation]:
    name = "MANIFEST.json"
    if manifest.version != root.name:
        yield Violation("version", name, "version differs from directory")
    low, high = (30, 40) if shared else (26, 34)
    if manifest.task_count != len(tasks) or not low <= manifest.task_count <= high:
        yield Violation("membership", name, f"task count differs or is outside {low}–{high}")
    if manifest.splits.keys() != {"capability", "golden", "regression", "calibration"}:
        yield Violation("membership", name, "expected all four splits")
    for split, members in manifest.splits.items():
        ids = set(members)
        if len(ids) != len(members) or ids - tasks.keys():
            yield Violation("membership", name, f"{split} has duplicate or unknown IDs")
        if split in ("calibration", "capability") and ids != tasks.keys():
            yield Violation("membership", name, f"{split} must contain every task")
    if len(manifest.splits.get("golden", [])) != 10 or manifest.splits.get("regression", []):
        yield Violation("membership", name, "expected 10 golden and zero regression IDs")
    if any(task.review != manifest.review for task in tasks.values()):
        yield Violation("membership", name, "review status differs from tasks")


def _coverage_issues(
    coverage: _Coverage, tasks: Mapping[str, SelectTask], golden: set[str], *, shared: bool
) -> Iterable[Violation]:
    limits = dict(CELL_LIMITS)
    if shared:
        limits.pop("S5")
        limits["S4"] = (2, 3)
    if coverage.cells.keys() != limits.keys():
        yield Violation("coverage", "coverage.json", "unexpected or missing cells")
    for cell, (minimum, maximum) in limits.items():
        for level in LEVELS:
            label = f"{cell}/{level}"
            ids = coverage.cells.get(cell, {}).get(level, [])
            expected = {
                task.task_id
                for task in tasks.values()
                if task.level == level and (task.scenario == cell or cell in task.tags)
            }
            low, high = (0, 0) if cell == "R3" and level != "run" else (minimum, maximum)
            if not low <= len(ids) <= high or set(ids) != expected or len(ids) != len(set(ids)):
                yield Violation("coverage", label, f"expected {low}–{high} matching IDs")
            if cell in GOLDEN_CELLS and golden.isdisjoint(ids):
                yield Violation("membership", label, "missing from golden")


def _load_library(
    root: Path,
    library_id: str,
    manifest: DatasetManifest | None,
    issues: list[Violation],
    *,
    shared: bool,
    empty: bool = False,
) -> tuple[Library, tuple[UnitNote, ...]] | None:
    location = f"libraries/{library_id}"
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", library_id):
        issues.append(Violation("library", location, "invalid library ID"))
        return None
    libraries = _read(root, f"{location}/library.json", Library, issues)
    _read(root, f"{location}/events.jsonl", MemoryEvent, issues, lines=True)
    notes = _read(root, f"{location}/notes.jsonl", UnitNote, issues, lines=True)
    expected_count = bool(notes) if shared else (not notes if empty else 3 <= len(notes) <= 12)
    if not expected_count or len({note.scope for note in notes}) != len(notes):
        issues.append(Violation("library", location, "invalid count or duplicate scopes"))
    for note in notes:
        try:
            parse_unit_note(compose_note(note.description, note.stamp, note.body), note.scope)
        except ValueError as error:
            issues.append(Violation("note", f"{location}/{note.scope}", str(error)))
    if not libraries:
        return None
    [library] = libraries
    if (
        library.id != library_id
        or library.events != Path("events.jsonl")
        or library.notes != Path("notes.jsonl")
    ):
        issues.append(Violation("library", location, "ID or seed filenames differ"))
    if manifest and (library.contract_version, library.domain_yaml_hash) != (
        manifest.contract_version,
        manifest.domain_yaml_hash,
    ):
        issues.append(Violation("library", location, "contract or domain hash differs"))
    return library, tuple(notes)


def _reference_issues(case: DatasetCase) -> Iterable[Violation]:
    task, reference, notes = case.task, case.reference, case.notes
    label = task.task_id
    required = set(reference.must_select)
    forbidden = set(reference.must_not_select)
    optional = set(reference.acceptable)
    for key in sorted((required | forbidden | optional) - {note.scope for note in notes}):
        yield Violation("missing_key", label, key)
    for key in sorted(required & forbidden):
        yield Violation("reference", label, f"both required and forbidden: {key}")
    for key in sorted(key for key in required if task.scope_bounds.rejects(key)):
        yield Violation("required_scope", label, key)
    if bool(required) == reference.empty_expected:
        yield Violation("empty_expectation", label, "must_select disagrees with expectation")
    if reference.empty_expected != (task.scenario in {"S4", "S5"}):
        yield Violation("empty_expectation", label, "scenario disagrees with expectation")
    if not reference.rationale.strip() or len(required) > task.max_notes:
        yield Violation("reference", label, "missing rationale or required notes exceed cap")


def _v1_snapshot_issues() -> Iterable[Violation]:
    """Use the 938 manifest digest as the trust anchor for every original file."""
    issues: list[Violation] = []
    manifests = _read(V1_ROOT, "MANIFEST.json", DatasetManifest, issues)
    yield from issues
    if manifests:
        try:
            verify_unchanged(V1_ROOT, {**manifests[0].sha256, "MANIFEST.json": V1_MANIFEST_HASH})
        except DatasetVerificationError as error:
            yield from error.violations


def _shared_scope_issues(task: SelectTask) -> Iterable[Violation]:
    """Enforce the shared parents and a distinct current path for every question."""
    current = f"{task.task_id}--current"
    expected = {
        "run": (current, None, None),
        "episode": (SHARED_RUN, current, None),
        "task": (SHARED_RUN, SHARED_EPISODE, current),
    }
    actual = (task.run_id, task.episode_id, task.scope_task_id)
    if task.campaign_id != "main" or actual != expected[task.level]:
        yield Violation("shared_scope", task.task_id, "expected the level-specific current path")
    if task.scenario == "S5" or "S5" in task.tags:
        yield Violation("coverage", task.task_id, "S5 is folded into S4")


def _bait_issues(
    baits: list[str], note_keys: set[str], cases: Iterable[DatasetCase]
) -> Iterable[Violation]:
    """Validate bait syntax, membership, scope, and separation from relevant answers."""
    keys = set(baits)
    if len(keys) < 8 or len(keys) != len(baits):
        yield Violation("hub_bait", "coverage.json", "expected at least eight distinct baits")
    for key in sorted(keys | {key for key in note_keys if BAIT_SCOPE.fullmatch(key)}):
        if not BAIT_SCOPE.fullmatch(key) or key not in note_keys or key not in keys:
            yield Violation("hub_bait", "coverage.json", f"invalid or unregistered bait: {key}")
    for task, reference, _, _ in cases:
        if keys.intersection(reference.must_select) or keys.intersection(reference.acceptable):
            yield Violation("hub_bait", task.task_id, "bait registered as relevant")
        if any(task.scope_bounds.rejects(key) for key in keys):
            yield Violation("hub_bait", task.task_id, "bait outside the allowed scope")


def _audit_issues(
    root: Path, cases: Iterable[DatasetCase], note_keys: set[str], issues: list[Violation]
) -> list[Violation]:
    """Require one audit row per visible unregistered pair and collect pending judgments."""
    rows = _read(root, "audit.jsonl", _AuditRow, issues, lines=True)
    expected: set[tuple[str, str]] = set()
    for task, reference, _, _ in cases:
        bounds = task.scope_bounds
        unregistered = note_keys.difference(
            reference.must_select, reference.acceptable, reference.must_not_select
        )
        expected.update((task.task_id, key) for key in unregistered if not bounds.rejects(key))

    actual = {(row.task_id, row.note_key) for row in rows}
    if len(actual) != len(rows):
        issues.append(Violation("audit", "audit.jsonl", "duplicate task/note pairs"))
    for task_id, key in sorted(expected - actual):
        issues.append(Violation("audit", task_id, f"missing pair: {key}"))
    for task_id, key in sorted(actual - expected):
        issues.append(Violation("audit", task_id, f"unexpected pair: {key}"))
    return [
        Violation("audit_pending", row.task_id, f"{row.verdict}: {row.note_key}")
        for row in rows
        if row.verdict != "irrelevant"
    ]


def _shared_checks(
    root: Path,
    coverage: _SharedCoverage | None,
    cases: list[DatasetCase],
    notes: tuple[UnitNote, ...],
    issues: list[Violation],
) -> list[Violation]:
    """Gather structural issues and return unresolved review decisions separately."""
    note_keys = {note.scope for note in notes}
    for key in sorted(note_keys):
        if not key.startswith("campaign/main/"):
            issues.append(Violation("shared_scope", SHARED_LIBRARY, key))
    for level in LEVELS:
        if sum(case.task.level == level and case.reference.empty_expected for case in cases) < 2:
            issues.append(Violation("coverage", level, "need two empty answers"))
    if coverage is not None:
        issues.extend(_bait_issues(coverage.hub_baits, note_keys, cases))
    issues.extend(_v1_snapshot_issues())
    return _audit_issues(root, cases, note_keys, issues)


def _load_cases(
    root: Path,
    tasks: list[SelectTask],
    references: Mapping[str, SelectReference],
    manifest: DatasetManifest | None,
    issues: list[Violation],
    *,
    shared: bool,
) -> tuple[list[DatasetCase], tuple[UnitNote, ...]]:
    """Read a shared library once, or load each v1 question's own seed."""
    seed = None
    if shared:
        libraries = {path.name for path in (root / "libraries").glob("*") if path.is_dir()}
        if libraries != {SHARED_LIBRARY} or {task.library for task in tasks} != {SHARED_LIBRARY}:
            issues.append(Violation("library", "libraries", "expected only shared-main"))
        seed = _load_library(root, SHARED_LIBRARY, manifest, issues, shared=True)
    cases: list[DatasetCase] = []
    for task in tasks:
        if shared:
            issues.extend(_shared_scope_issues(task))
        library = (
            seed
            if shared
            else _load_library(
                root, task.library, manifest, issues, shared=False, empty=task.scenario == "S5"
            )
        )
        reference = references.get(task.task_id)
        if library is not None and reference is not None:
            case = DatasetCase(task, reference, *library)
            issues.extend(_reference_issues(case))
            cases.append(case)
    return cases, seed[1] if seed else ()


def _version_issues(root: Path) -> Iterable[Violation]:
    """Require a version directory name containing a valid release timestamp."""
    try:
        if not re.fullmatch(r"v\d{8}_\d{4}", root.name):
            raise ValueError("expected vYYYYMMDD_HHMM")
        datetime.strptime(root.name, "v%Y%m%d_%H%M")
    except ValueError as error:
        yield Violation("version", root.name, str(error))


def verify_dataset(root: Path, *, strict_audit: bool = False) -> VerifiedDataset:
    """Load frozen cases, raising on invalid files or pending decisions in strict mode.

    In draft mode, valid relevant or unsure judgments emit DatasetAuditWarning.
    Structural problems, including missing or duplicate audit rows, always fail.
    """
    issues = list(_version_issues(root))
    shared = root.name != V1_VERSION
    manifests = _read(root, "MANIFEST.json", DatasetManifest, issues)
    manifest = next(iter(manifests), None)
    coverage = _read(root, "coverage.json", _SharedCoverage if shared else _Coverage, issues)
    tasks = _read(root, "tasks.jsonl", SelectTask, issues, lines=True)
    references = _read(root, "references.jsonl", _ReferenceRow, issues, lines=True)
    by_id = {task.task_id: task for task in tasks}
    by_reference = {row.task_id: row.reference for row in references}
    if len(by_id) != len(tasks) or (not shared and len({t.library for t in tasks}) != len(tasks)):
        issues.append(Violation("membership", "tasks.jsonl", "duplicate tasks or libraries"))
    if len(by_reference) != len(references) or by_reference.keys() != by_id.keys():
        issues.append(Violation("reference", "references.jsonl", "expected one row per task"))
    if manifest:
        issues.extend(_hash_issues(root, manifest.sha256, include_manifest=False))
        issues.extend(_manifest_issues(root, manifest, by_id, shared=shared))
    coverage_record = next(iter(coverage), None)
    if coverage_record:
        golden = set(manifest.splits.get("golden", [])) if manifest else set()
        issues.extend(_coverage_issues(coverage_record, by_id, golden, shared=shared))
    cases, shared_notes = _load_cases(root, tasks, by_reference, manifest, issues, shared=shared)
    pending = []
    if shared:
        shared_coverage = coverage_record if isinstance(coverage_record, _SharedCoverage) else None
        pending = _shared_checks(root, shared_coverage, cases, shared_notes, issues)
    elif sum(case.reference.empty_expected for case in cases) < 6:
        issues.append(Violation("coverage", "references.jsonl", "need six empty answers"))
    if strict_audit:
        issues.extend(pending)
    if issues:
        raise DatasetVerificationError(issues)
    if pending:
        details = "\n".join(f"{row.location}: {row.detail}" for row in pending)
        warn(
            f"{len(pending)} audit pairs await review:\n{details}",
            DatasetAuditWarning,
            stacklevel=2,
        )
    assert manifest is not None and len(cases) == len(tasks)
    return VerifiedDataset(manifest, tuple(cases))


def main() -> None:
    """Report verification results and exit with status 1 on violations."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--strict-audit", action="store_true")
    args = parser.parse_args()
    try:
        dataset = verify_dataset(args.directory, strict_audit=args.strict_audit)
    except DatasetVerificationError as error:
        parser.exit(1, f"{error}\n")
    print(f"{dataset.manifest.version}: {len(dataset.cases)} cases verified")


if __name__ == "__main__":
    main()

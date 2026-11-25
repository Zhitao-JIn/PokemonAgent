"""Verify a frozen memory-selection dataset without starting memlab or a model."""

import argparse
import re
from collections.abc import Iterable, Mapping
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Literal, NamedTuple, TypeVar

from pydantic import BaseModel, ConfigDict, Field

from evals.dataset.errors import DatasetError
from evals.dataset.io import contained_file
from evals.memory_select import Library, SelectionLevel, SelectReference, SelectTask
from pokemon_agent.mcpclient.memlab_notes import compose_note, parse_unit_note
from pokemon_agent.mcpclient.memlab_tool import MemoryEvent, UnitNote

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
    root: Path, manifest: DatasetManifest, tasks: Mapping[str, SelectTask]
) -> Iterable[Violation]:
    name = "MANIFEST.json"
    if manifest.version != root.name:
        yield Violation("version", name, "version differs from directory")
    if manifest.task_count != len(tasks) or not 26 <= manifest.task_count <= 34:
        yield Violation("membership", name, "task count differs or is outside 26–34")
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
    coverage: _Coverage, tasks: Mapping[str, SelectTask], golden: set[str]
) -> Iterable[Violation]:
    if coverage.cells.keys() != CELL_LIMITS.keys():
        yield Violation("coverage", "coverage.json", "unexpected or missing cells")
    for cell, (minimum, maximum) in CELL_LIMITS.items():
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
    root: Path, task: SelectTask, manifest: DatasetManifest | None, issues: list[Violation]
) -> tuple[Library, tuple[UnitNote, ...]] | None:
    location = f"libraries/{task.library}"
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", task.library):
        issues.append(Violation("library", location, "invalid library ID"))
        return None
    libraries = _read(root, f"{location}/library.json", Library, issues)
    _read(root, f"{location}/events.jsonl", MemoryEvent, issues, lines=True)
    notes = _read(root, f"{location}/notes.jsonl", UnitNote, issues, lines=True)
    expected_count = len(notes) == 0 if task.scenario == "S5" else 3 <= len(notes) <= 12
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
        library.id != task.library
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


def verify_dataset(root: Path) -> VerifiedDataset:
    """Load and validate a directory, or raise DatasetVerificationError with every finding."""
    issues: list[Violation] = []
    try:
        if not re.fullmatch(r"v\d{8}_\d{4}", root.name):
            raise ValueError("expected vYYYYMMDD_HHMM")
        datetime.strptime(root.name, "v%Y%m%d_%H%M")
    except ValueError as error:
        issues.append(Violation("version", root.name, str(error)))
    manifests = _read(root, "MANIFEST.json", DatasetManifest, issues)
    manifest = next(iter(manifests), None)
    coverage = _read(root, "coverage.json", _Coverage, issues)
    tasks = _read(root, "tasks.jsonl", SelectTask, issues, lines=True)
    references = _read(root, "references.jsonl", _ReferenceRow, issues, lines=True)
    by_id = {task.task_id: task for task in tasks}
    by_reference = {row.task_id: row.reference for row in references}
    if len(by_id) != len(tasks) or len({task.library for task in tasks}) != len(tasks):
        issues.append(Violation("membership", "tasks.jsonl", "duplicate tasks or libraries"))
    if len(by_reference) != len(references) or by_reference.keys() != by_id.keys():
        issues.append(Violation("reference", "references.jsonl", "expected one row per task"))
    if manifest:
        issues.extend(_hash_issues(root, manifest.sha256, include_manifest=False))
        issues.extend(_manifest_issues(root, manifest, by_id))
    if coverage:
        golden = set(manifest.splits.get("golden", [])) if manifest else set()
        issues.extend(_coverage_issues(coverage[0], by_id, golden))
    cases = []
    for task in tasks:
        library = _load_library(root, task, manifest, issues)
        reference = by_reference.get(task.task_id)
        if library and reference:
            case = DatasetCase(task, reference, *library)
            issues.extend(_reference_issues(case))
            cases.append(case)
    if sum(case.reference.empty_expected for case in cases) < 6:
        issues.append(Violation("coverage", "references.jsonl", "need six empty answers"))
    if issues:
        raise DatasetVerificationError(issues)
    assert manifest is not None and len(cases) == len(tasks)
    return VerifiedDataset(manifest, tuple(cases))


def main() -> None:
    """Report verification results and exit with status 1 on violations."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        dataset = verify_dataset(args.directory)
    except DatasetVerificationError as error:
        parser.exit(1, f"{error}\n")
    print(f"{dataset.manifest.version}: {len(dataset.cases)} cases verified")


if __name__ == "__main__":
    main()

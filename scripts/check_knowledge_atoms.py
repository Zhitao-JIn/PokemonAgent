"""Check static knowledge Markdown and its evaluation references."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ROOT = Path(__file__).resolve().parents[1]
LEGACY_FILE = ROOT / "scripts/knowledge_legacy_uuids.txt"
ACTION_NAMES = (
    "move talk open_menu select confirm cancel buy sell heal catch fight switch use_item "
    "flee read pickup save observe"
)
ACTIONS = frozenset(ACTION_NAMES.split())
EVAL_FIELDS = ("sample_id", "goal", "success_criteria", "behavior", "rubric")
OVERLAP_SIZE = 12
ReadText = Callable[[Path], str]


class Header(BaseModel):
    """Strict JSON envelope matching the Meilisearch source reader."""

    model_config = ConfigDict(strict=True)
    uuid: str = Field(pattern=r"^[0-9a-f]{32}$")
    metadata: Metadata
    payload: dict[str, object]


class Metadata(BaseModel):
    """Required metadata from K2."""

    model_config = ConfigDict(strict=True)
    source: str
    topic: str = Field(pattern=r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$")
    scene: list[str]
    overlay: list[str]
    action: list[str]
    evidence: list[str] = Field(max_length=4)
    verified: Literal["world", "source", "unverified"]
    origin: list[str]


class Atom(BaseModel):
    """Parsed Markdown and its location."""

    file: str
    header: Header
    body: str


class Issue(BaseModel):
    """One named issue with its input location."""

    file: str
    code: str
    message: str


class Report(BaseModel):
    """One report shared by the text and JSON outputs."""

    atoms: int = 0
    unverified: int = 0
    legacy_downgraded: int = 0
    errors: list[Issue] = Field(default_factory=list)
    warnings: list[Issue] = Field(default_factory=list)

    def error(self, file: str, code: str, message: str) -> None:
        """Record a failed check against its input."""
        self.errors.append(Issue(file=file, code=code, message=message))

    def render(self) -> str:
        """Render counts followed by issues in scan order."""
        lines = [
            f"Atoms: {self.atoms}",
            f"Unverified: {self.unverified}",
            f"Legacy downgraded: {self.legacy_downgraded}",
            f"Errors: {len(self.errors)}",
            f"Warnings: {len(self.warnings)}",
        ]
        for label, issues in (("ERROR", self.errors), ("WARNING", self.warnings)):
            lines.extend(f"{label} {i.file} [{i.code}] {i.message}" for i in issues)
        return "\n".join(lines)


class QueryReference(BaseModel):
    """Subset of the query contract needed for UUID reconciliation."""

    class Label(BaseModel):
        """One atom UUID on a query's relevance list."""

        atom_uuid: str

    relevant: list[Label]


def _read_text(path: Path) -> str:
    """Read UTF-8 and normalize line endings like the indexing reader."""
    return path.read_text(encoding="utf-8")


def _load_atoms(root: Path, read: ReadText, report: Report) -> Iterator[Atom]:
    """Yield parsed Markdown, reporting malformed records by filename."""
    if not root.is_dir():
        report.error(str(root), "KnowledgeDirectoryMissing", "knowledge directory does not exist")
    for path in sorted(root.glob("*.md")):
        report.atoms += 1
        try:
            text = read(path)
            header, delimiter, body = text[4:].partition("\n---\n")
            if not text.startswith("---\n") or not delimiter:
                raise ValueError("expected JSON between Markdown frontmatter delimiters")
            yield Atom(file=path.name, header=Header.model_validate_json(header), body=body.strip())
        except (OSError, ValueError) as error:
            report.error(path.name, "InvalidFrontmatter", str(error))


def _check_tags(atom: Atom, scene: set[str], overlay: set[str]) -> Iterator[Issue]:
    """Check tag vocabularies and verification provenance."""
    metadata = atom.header.metadata
    for field, tags, allowed in (
        ("scene", metadata.scene, scene),
        ("overlay", metadata.overlay, overlay),
        ("action", metadata.action, ACTIONS),
    ):
        if invalid := set(tags) - allowed:
            yield Issue(file=atom.file, code="InvalidTag", message=f"{field}: {sorted(invalid)!r}")
    if metadata.verified != "unverified" and not any(value.strip() for value in metadata.origin):
        yield Issue(file=atom.file, code="MissingOrigin", message="verified atom needs origin")


def _check_identity_and_body(atom: Atom, seen: set[str]) -> Iterator[Issue]:
    """Check unique identity, body length and explicit map markers."""
    uuid = atom.header.uuid
    if uuid in seen:
        yield Issue(file=atom.file, code="DuplicateUUID", message=uuid)
    if atom.file != f"{uuid}.md":
        yield Issue(file=atom.file, code="UUIDFilenameMismatch", message=f"expected {uuid}.md")
    if len(atom.body) > 600:
        message = f"{len(atom.body)} characters (max 600)"
        yield Issue(file=atom.file, code="BodyTooLong", message=message)
    if atom.header.metadata.verified != "world" and re.search(r"map:|map_id", atom.body, re.I):
        message = "map: or map_id requires verified=world"
        yield Issue(file=atom.file, code="WorldVerificationRequired", message=message)


def _check_atoms(atoms: Sequence[Atom], report: Report) -> set[str]:
    """Check each atom and return UUIDs with matching filenames."""
    from pokemon_agent.world.interface import Facts, TaskScene

    scene = {value.value for value in TaskScene}
    overlay = {Facts(overlay=value).overlay_value for value in (*Facts.Overlay, None)}
    seen: set[str] = set()
    for atom in atoms:
        report.unverified += atom.header.metadata.verified == "unverified"
        report.errors.extend(_check_tags(atom, scene, overlay))
        report.errors.extend(_check_identity_and_body(atom, seen))
        seen.add(atom.header.uuid)
    return {atom.header.uuid for atom in atoms if atom.file == f"{atom.header.uuid}.md"}


def _json_lines(path: Path, read: ReadText, issues: list[Issue]) -> Iterator[tuple[str, str]]:
    """Yield nonblank source rows and record unreadable files."""
    try:
        lines = read(path).splitlines()
    except (OSError, UnicodeError) as error:
        issues.append(Issue(file=path.as_posix(), code="DatasetReadFailure", message=str(error)))
        return
    for number, line in enumerate(lines, start=1):
        if line.strip():
            yield f"{path.as_posix()}:{number}", line


def _grams(text: str, width: int) -> set[str]:
    """Return every distinct character window of the requested width."""
    return {text[start : start + width] for start in range(len(text) - width + 1)}


def _sample_fields(line: str, location: str, warnings: list[Issue]) -> Iterator[tuple[str, str]]:
    """Read available sample fields independently so missing fields do not hide matches."""
    try:
        sample = json.loads(line)
        if not isinstance(sample, dict):
            raise ValueError("expected a JSON object")
    except ValueError as error:
        warnings.append(Issue(file=location, code="InvalidEvalSample", message=str(error)))
        return
    for field in EVAL_FIELDS:
        value = sample.get(field)
        if isinstance(value, str):
            yield field, value
            continue
        if field == "rubric" and isinstance(value, list):
            yield from ((field, item) for item in value if isinstance(item, str))
            if all(isinstance(item, str) for item in value):
                continue
        warnings.append(Issue(file=location, code="EvalFieldUnavailable", message=field))


@dataclass
class EvalText:
    """Sample IDs and text windows indexed by their first source location."""

    sample_ids: dict[str, str]
    windows: dict[str, str]


def _eval_text(root: Path, read: ReadText, warnings: list[Issue]) -> EvalText:
    """Index complete sample IDs separately from the other fields."""
    text = EvalText({}, {})
    for path in sorted(root.rglob("samples.jsonl")):
        for location, line in _json_lines(path, read, warnings):
            for field, value in _sample_fields(line, location, warnings):
                if field == "sample_id":
                    if value:
                        text.sample_ids.setdefault(value, location)
                else:
                    for window in _grams(re.sub(r"\s+", "", value), OVERLAP_SIZE):
                        text.windows.setdefault(window, f"{location} {field}")
    return text


def _check_overlap(atom: Atom, text: EvalText, report: Report) -> None:
    """Compare complete IDs and classify shared windows by their character set."""
    for sample_id, location in text.sample_ids.items():
        if sample_id in atom.body:
            report.error(atom.file, "EvalSampleID", f"{sample_id!r} in {location}")
    matches = _grams(re.sub(r"\s+", "", atom.body), OVERLAP_SIZE).intersection(text.windows)
    ascii_matches = {window for window in matches if window.isascii()}
    for windows, issues, code in (
        (matches - ascii_matches, report.errors, "EvalTextOverlap"),
        (ascii_matches, report.warnings, "EvalTextOverlapAscii"),
    ):
        if windows:
            example = min(windows)
            message = f"{len(windows)} shared windows; {example!r} in {text.windows[example]}"
            issues.append(Issue(file=atom.file, code=code, message=message))


def _check_generalization(
    atoms: Sequence[Atom], root: Path, dataset: Path, read: ReadText, report: Report
) -> None:
    """Flag dataset names and exact sample overlap after removing whitespace."""
    text = _eval_text(root, read, report.warnings)
    versions = {path.name.lower() for path in root.glob("v*") if path.is_dir()}
    versions.update(path.parent.name.lower() for path in root.rglob("samples.jsonl"))
    versions.update(path.name.lower() for path in dataset.glob("v*_knowledge") if path.is_dir())
    for atom in atoms:
        body_lower = atom.body.lower()
        labels = sorted(label for label in {"sample", "eval", *versions} if label in body_lower)
        if labels:
            report.error(atom.file, "EvalLabel", ", ".join(labels))
        _check_overlap(atom, text, report)


def _check_references(root: Path, known: set[str], read: ReadText, report: Report) -> None:
    """Report missing atom UUIDs and malformed query rows."""
    for path in sorted(root.glob("v*_knowledge/queries.jsonl")):
        for location, line in _json_lines(path, read, report.errors):
            try:
                references = QueryReference.model_validate_json(line).relevant
            except ValueError as error:
                report.error(location, "InvalidQueryReferences", str(error))
                continue
            for uuid in sorted({reference.atom_uuid for reference in references} - known):
                report.error(location, "MissingAtomReference", uuid)


def _check_duplicates(atoms: Sequence[Atom], report: Report) -> None:
    """Warn once per pair at or above 0.6 character 5-gram Jaccard."""
    bodies = [(atom.file, _grams(atom.body, 5)) for atom in atoms]
    for (left, left_grams), (right, right_grams) in combinations(bodies, 2):
        union_size = len(left_grams | right_grams)
        overlap = len(left_grams & right_grams)
        if union_size and 5 * overlap >= 3 * union_size:
            message = f"{right}: Jaccard {overlap / union_size:.3f}"
            report.warnings.append(Issue(file=left, code="SimilarBody", message=message))


def _apply_legacy(report: Report, root: Path, atoms: Sequence[Atom], requested: set[str]) -> None:
    """Downgrade atom errors by UUID, recognizing malformed atoms by canonical filename."""
    identities = {
        path.name: path.stem
        for path in root.glob("*.md")
        if re.fullmatch(r"[0-9a-f]{32}", path.stem)
    }
    identities.update({atom.file: atom.header.uuid for atom in atoms})
    errors = report.errors.copy()
    report.errors.clear()
    for issue in errors:
        if identities.get(issue.file) in requested:
            report.warnings.append(issue.model_copy(update={"code": f"Legacy{issue.code}"}))
            report.legacy_downgraded += 1
        else:
            report.errors.append(issue)
    for uuid in sorted(requested - set(identities.values())):
        report.error(str(root), "UnknownLegacyUUID", uuid)


def check(
    knowledge_dir: Path,
    dataset_root: Path,
    eval_root: Path,
    *,
    legacy_uuids: Sequence[str] = (),
    read: ReadText = _read_text,
) -> Report:
    """Check the input directories read-only and return all detected issues."""
    report = Report()
    atoms = list(_load_atoms(knowledge_dir, read, report))
    known = _check_atoms(atoms, report)
    _check_generalization(atoms, eval_root, dataset_root, read, report)
    _check_references(dataset_root, known, read, report)
    _check_duplicates(atoms, report)
    if legacy_uuids:
        _apply_legacy(report, knowledge_dir, atoms, set(legacy_uuids))
    return report


def read_legacy_uuids(path: Path) -> set[str]:
    """Read full UUIDs from the list; a missing file supplies no exemptions."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return set()
    return {line for raw in lines if (line := raw.strip()) and not line.startswith("#")}


def main(argv: Sequence[str] | None = None) -> int:
    """Print the report and optionally write JSON to a new file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--knowledge-dir", type=Path, default=ROOT / "memory/knowledge_memory")
    parser.add_argument(
        "--dataset-root", type=Path, default=ROOT / "evals/memory_store_recall/dataset"
    )
    parser.add_argument("--eval-root", type=Path, default=ROOT / "evals/agent_goal_run/dataset")
    parser.add_argument("--json", type=Path, dest="json_path")
    parser.add_argument("--legacy-uuid", action="append", default=[], metavar="UUID")
    parser.add_argument("--legacy-file", type=Path, default=LEGACY_FILE)
    args = parser.parse_args(argv)
    try:
        legacy_uuids = read_legacy_uuids(args.legacy_file).union(args.legacy_uuid)
    except (OSError, UnicodeError) as error:
        print(f"ERROR {args.legacy_file} [LegacyFileReadFailure] {error}", file=sys.stderr)
        return 1
    report = check(
        args.knowledge_dir, args.dataset_root, args.eval_root, legacy_uuids=sorted(legacy_uuids)
    )
    print(report.render())
    if args.json_path is not None:
        try:
            with args.json_path.open("x", encoding="utf-8") as stream:
                stream.write(report.model_dump_json(indent=2) + "\n")
        except OSError as error:
            print(f"ERROR {args.json_path} [ReportWriteFailure] {error}", file=sys.stderr)
            return 1
    return int(bool(report.errors))


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    raise SystemExit(main())

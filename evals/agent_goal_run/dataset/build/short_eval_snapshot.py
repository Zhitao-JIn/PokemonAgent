"""Create a metadata-corrected immutable snapshot of the frozen short dataset."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from pydantic import JsonValue

SOURCE_VERSION = "v20261028_short_frozen"
TARGET_VERSION = "v20261101_short_frozen"


def _sha256(path: Path) -> str:
    """Return the content hash for a frozen dataset artifact."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_json(path: Path, value: JsonValue) -> None:
    """Write stable, human-readable UTF-8 JSON."""
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_snapshot(dataset_root: Path) -> Path:
    """Copy a frozen dataset and correct version labels without changing sample semantics."""
    source = dataset_root / SOURCE_VERSION
    target = dataset_root / TARGET_VERSION
    if target.exists():
        raise FileExistsError(f"refusing to overwrite frozen dataset: {target}")

    source_hashes = {
        path.relative_to(source).as_posix(): _sha256(path)
        for path in sorted(source.rglob("*"))
        if path.is_file()
    }
    shutil.copytree(source, target)

    sample_path = target / "samples.jsonl"
    samples = [json.loads(line) for line in sample_path.read_text(encoding="utf-8").splitlines()]
    for sample in samples:
        sample["dataset_version"] = TARGET_VERSION
    sample_path.write_text(
        "\n".join(
            json.dumps(sample, ensure_ascii=False, separators=(",", ":")) for sample in samples
        )
        + "\n",
        encoding="utf-8",
    )

    rubric_path = target / "rubric.json"
    rubric = json.loads(rubric_path.read_text(encoding="utf-8"))
    rubric["version"] = TARGET_VERSION
    _write_json(rubric_path, rubric)

    coverage_path = target / "coverage.md"
    coverage = coverage_path.read_text(encoding="utf-8")
    coverage = coverage.replace("# v20261021_retest4 覆盖表", f"# {TARGET_VERSION} 覆盖表", 1)
    coverage += (
        "\n\n此版本从 `v20261028_short_frozen` 复制，仅统一样本、量表与目录的版本标识；"
        "不改变任务、判据、起点或 split。20 条仍全部为 `val`，小集通过固定 sample ID 选择，"
        "不代表独立 held-out test 集。\n"
    )
    coverage_path.write_text(coverage, encoding="utf-8")

    output_hashes = {
        path.relative_to(target).as_posix(): _sha256(path)
        for path in sorted(target.rglob("*"))
        if path.is_file() and path.name != "revision.json"
    }
    revision = {
        "parent_version": SOURCE_VERSION,
        "change": "只统一样本、rubric、coverage 的版本标识；任务、判据、起点与 split 不变",
        "source_files": source_hashes,
        "output_files": output_hashes,
    }
    _write_json(target / "revision.json", revision)
    return target


def main() -> None:
    """Build the new snapshot next to its source version."""
    dataset_root = Path(__file__).resolve().parent.parent
    print(build_snapshot(dataset_root))


if __name__ == "__main__":
    main()

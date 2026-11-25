"""Exercise the knowledge checker through its public CLI and indexing reader."""

import json
from pathlib import Path

import pytest

from pokemon_agent.memory.meilisearch_documents import (
    load_knowledge_document,
    load_knowledge_source,
)
from scripts.check_knowledge_atoms import main

UUID = "a" * 32
OTHER_UUID = "b" * 32


@pytest.fixture
def inputs(tmp_path):
    knowledge, dataset, evals = (tmp_path / name for name in ("knowledge", "dataset", "eval"))
    for directory in (knowledge, dataset, evals):
        directory.mkdir()
    return knowledge, dataset, evals


def write_atom(path, body="移动后查看位置和画面。", **updates):
    metadata = {
        "source": "movement.md",
        "topic": "movement",
        "scene": ["walk"],
        "overlay": ["none"],
        "action": ["move"],
        "evidence": ["位置发生变化"],
        "verified": "unverified",
        "origin": [],
    }
    metadata.update(updates)
    atom = {"uuid": UUID, "metadata": metadata, "payload": {}}
    path.write_text(f"---\n{json.dumps(atom)}\n---\n{body}\n", encoding="utf-8")
    return path


def run_checker(inputs, tmp_path, *options):
    knowledge, dataset, evals = inputs
    report = tmp_path / "report.json"
    status = main(
        [
            "--knowledge-dir",
            str(knowledge),
            "--dataset-root",
            str(dataset),
            "--eval-root",
            str(evals),
            "--legacy-file",
            str(tmp_path / "legacy.txt"),
            "--json",
            str(report),
            *options,
        ]
    )
    return status, json.loads(report.read_text(encoding="utf-8"))


def write_query(dataset, uuid):
    version = dataset / "v1_knowledge"
    version.mkdir()
    (version / "queries.jsonl").write_text(
        json.dumps({"relevant": [{"atom_uuid": uuid}]}) + "\n", encoding="utf-8"
    )


def write_sample(root, **updates):
    version = root / "v1_short"
    version.mkdir()
    sample = {
        "sample_id": "short_001",
        "goal": "到达镇上的建筑",
        "success_criteria": "画面切换",
        "behavior": "观察出口",
        "rubric": ["choice"],
    }
    sample.update(updates)
    (version / "samples.jsonl").write_text(json.dumps(sample) + "\n", encoding="utf-8")


def test_checker_accepts_a_complete_atom_and_leaves_inputs_byte_identical(inputs, tmp_path, capsys):
    knowledge, dataset, evals = inputs
    write_atom(knowledge / f"{UUID}.md")
    (knowledge / "index.json").write_bytes(b"ignored")
    (knowledge / "index.jsonl").write_bytes(b"ignored")
    write_query(dataset, UUID)
    write_sample(evals)
    originals = {
        file: file.read_bytes() for root in inputs for file in root.rglob("*") if file.is_file()
    }

    status, report = run_checker(inputs, tmp_path)

    assert status == 0
    assert report == {
        "atoms": 1,
        "unverified": 1,
        "legacy_downgraded": 0,
        "errors": [],
        "warnings": [],
    }
    assert "Unverified: 1" in capsys.readouterr().out
    assert {
        file: file.read_bytes() for root in inputs for file in root.rglob("*") if file.is_file()
    } == originals


@pytest.mark.parametrize(
    ("updates", "code"),
    [
        ({"scene": ["missing_scene"], "overlay": ["pop_up"], "action": ["teleport"]}, "InvalidTag"),
        ({"action": "move"}, "InvalidFrontmatter"),
        ({"topic": ["one", "two"]}, "InvalidFrontmatter"),
        ({"evidence": ["one", "two", "three", "four", "five"]}, "InvalidFrontmatter"),
        ({"verified": "unknown"}, "InvalidFrontmatter"),
        ({"verified": "source"}, "MissingOrigin"),
    ],
)
def test_checker_rejects_invalid_tags_or_verification(inputs, tmp_path, updates, code):
    write_atom(inputs[0] / f"{UUID}.md", **updates)

    status, report = run_checker(inputs, tmp_path)

    assert status == 1
    assert {issue["code"] for issue in report["errors"]} == {code}
    if code == "InvalidTag":
        assert len(report["errors"]) == 3


def test_checker_requires_fields_that_indexing_defaults(inputs, tmp_path):
    path = write_atom(inputs[0] / f"{UUID}.md")
    path.write_bytes(path.read_bytes().replace(b'"scene": ["walk"], ', b""))

    status, report = run_checker(inputs, tmp_path)

    assert status == 1
    [issue] = report["errors"]
    assert issue["code"] == "InvalidFrontmatter"
    assert "metadata.scene" in issue["message"]


def test_checker_reports_duplicate_uuid_filename_mismatch_and_long_body(inputs, tmp_path):
    write_atom(inputs[0] / f"{UUID}.md", "字" * 601)
    write_atom(inputs[0] / f"{OTHER_UUID}.md", "另一个正文")

    status, report = run_checker(inputs, tmp_path)

    assert status == 1
    assert {issue["code"] for issue in report["errors"]} == {
        "DuplicateUUID",
        "UUIDFilenameMismatch",
        "BodyTooLong",
    }


@pytest.mark.parametrize(
    ("body", "verified", "status"),
    [
        ("确认 map_id 变化", "source", 1),
        ("确认 map: 变化", "unverified", 1),
        ("确认 map_id 变化", "world", 0),
    ],
)
def test_checker_requires_world_verification_for_coordinates(
    inputs, tmp_path, body, verified, status
):
    write_atom(inputs[0] / f"{UUID}.md", body, verified=verified, origin=["world:walk.state"])

    actual_status, report = run_checker(inputs, tmp_path)

    assert actual_status == status
    assert {issue["code"] for issue in report["errors"]} == (
        {"WorldVerificationRequired"} if status else set()
    )


@pytest.mark.parametrize("field", ["goal", "success_criteria", "behavior", "rubric"])
def test_checker_rejects_non_ascii_overlap_ignoring_whitespace(inputs, tmp_path, field):
    phrase = "一二三四五六七八九十甲乙"
    write_atom(inputs[0] / f"{UUID}.md", f"看到 {phrase[:6]} \n{phrase[6:]} 后停下")
    write_sample(inputs[2], **{field: [phrase] if field == "rubric" else phrase})

    status, report = run_checker(inputs, tmp_path)

    assert status == 1
    [issue] = report["errors"]
    assert issue["code"] == "EvalTextOverlap"
    assert issue["message"].endswith(field)


def test_checker_warns_for_ascii_overlap(inputs, tmp_path):
    write_atom(inputs[0] / f"{UUID}.md", "看见 Critical hit! 后停下")
    write_sample(inputs[2], behavior="屏幕显示 Critical   hit!")

    status, report = run_checker(inputs, tmp_path)

    assert status == 0
    assert report["errors"] == []
    [issue] = report["warnings"]
    assert issue["code"] == "EvalTextOverlapAscii"


@pytest.mark.parametrize(("body", "expected"), [("woods_route_004", 1), ("woods_route_", 0)])
def test_checker_requires_the_complete_sample_id(inputs, tmp_path, body, expected):
    write_atom(inputs[0] / f"{UUID}.md", body)
    write_sample(inputs[2], sample_id="woods_route_004")

    status, report = run_checker(inputs, tmp_path)

    assert status == expected
    assert [issue["code"] for issue in report["errors"]] == ["EvalSampleID"] * expected
    assert report["warnings"] == []


def test_checker_downgrades_errors_for_each_listed_legacy_uuid(inputs, tmp_path, capsys):
    write_atom(inputs[0] / f"{UUID}.md", "字" * 601 + "map_id")
    (inputs[0] / f"{OTHER_UUID}.md").write_text("坏掉的 frontmatter", encoding="utf-8")

    status, report = run_checker(
        inputs, tmp_path, "--legacy-uuid", UUID, "--legacy-uuid", OTHER_UUID
    )

    assert status == 0
    assert report["legacy_downgraded"] == 3
    assert "Legacy downgraded: 3" in capsys.readouterr().out
    assert report["errors"] == []
    assert {issue["code"] for issue in report["warnings"]} == {
        "LegacyBodyTooLong",
        "LegacyWorldVerificationRequired",
        "LegacyInvalidFrontmatter",
    }


def test_checker_rejects_unknown_legacy_uuid(inputs, tmp_path):
    write_atom(inputs[0] / f"{UUID}.md")

    status, report = run_checker(inputs, tmp_path, "--legacy-uuid", OTHER_UUID)

    assert status == 1
    assert report["legacy_downgraded"] == 0
    [issue] = report["errors"]
    assert issue["code"] == "UnknownLegacyUUID"
    assert issue["message"] == OTHER_UUID


def test_checker_reports_unavailable_fields_and_rejects_eval_labels(inputs, tmp_path):
    write_atom(inputs[0] / f"{UUID}.md", "SAMPLE / Eval / v1_short")
    write_sample(inputs[2], goal=None, behavior=9)

    status, report = run_checker(inputs, tmp_path)

    assert status == 1
    [issue] = report["errors"]
    assert issue["code"] == "EvalLabel"
    assert issue["message"] == "eval, sample, v1_short"
    assert {warning["message"] for warning in report["warnings"]} == {"goal", "behavior"}


def test_checker_reports_missing_query_references(inputs, tmp_path):
    knowledge, dataset, _ = inputs
    write_atom(knowledge / f"{UUID}.md")
    write_query(dataset, OTHER_UUID)

    status, report = run_checker(inputs, tmp_path)

    assert status == 1
    [issue] = report["errors"]
    assert issue["code"] == "MissingAtomReference"
    assert issue["message"] == OTHER_UUID


def test_checker_warns_at_jaccard_threshold_without_failing(inputs, tmp_path):
    knowledge, _, _ = inputs
    write_atom(knowledge / f"{UUID}.md", "abcdefg")
    second = write_atom(knowledge / f"{OTHER_UUID}.md", "abcdefghi")
    second.write_bytes(second.read_bytes().replace(UUID.encode(), OTHER_UUID.encode()))

    status, report = run_checker(inputs, tmp_path)

    assert status == 0
    [issue] = report["warnings"]
    assert issue["code"] == "SimilarBody"
    assert issue["message"].endswith("0.600")


def test_migrated_repository_atoms_load_as_meilisearch_documents():
    root = Path(__file__).resolve().parents[2]
    paths = sorted((root / "memory/knowledge_memory").glob("*.md"))

    documents = [load_knowledge_document(path) for path in paths]

    assert len(documents) == 25
    assert {document.id for document in documents} == {
        "14f6b066e1af4f30a08811a643d75ac6",
        "156c977b07474cbb8522b76abab20f31",
        "22e4f200f87140a0a0bb6d25817261a7",
        "296cfa5801a2467391c58e3ffa816840",
        "38eb5ece657148e19a8fb92bdce07dff",
        "39eb9303079e48cfb611461375079d5a",
        "43a3cb9d8d8d4320afa0ee37991b7ebb",
        "58a90b17652343d8a765923bc025bccc",
        "851e575bde874f39ba1bfb5247a0858f",
        "8f762decb7c445bf8968c33c28546526",
        "91c2ee6d605841e688e4662df910592e",
        "929b42457712471da71bb8be157936ed",
        "975b211879254c41b3b17cf57d62e3b3",
        "a28e7c47a369468badd1fffd526bed02",
        "ab83b50b3a2b4bda9c8e6ed0ab7f14e9",
        "b4e68608cece42e3b2746712ea4b3651",
        "d6a983980ce0450db9468a22704dde8b",
        "dbf19ba560724d2e892bcfab9f3b7078",
        "e208ed0ad8ce4301836aee27c347e074",
        "e54b64d8c97148949e779a0e665f21c5",
        "e81cf4a76f6d40a6897fdfff334e7a0f",
        "ecfdbe4026d14abaac938022f259a208",
        "f10a7bed36784749927d40a6c9c4bf56",
        "fa6541eb0add4896bb81fe7de6ba9003",
        "fbd62c6a37cc5d7c819798f0f1597156",
    }
    for path, document in zip(paths, documents, strict=True):
        source = load_knowledge_source(path)
        assert source is not None
        assert source.metadata["scene"] or source.metadata["action"], document.id
        assert document.tags_text.strip(), document.id
        assert document.verified in {"world", "source", "unverified"}, document.id


def test_checker_unions_the_legacy_file_and_command_line(inputs, tmp_path):
    """The file accepts comments and blanks; repeated UUIDs are idempotent."""
    write_atom(inputs[0] / f"{UUID}.md", "字" * 601)
    (inputs[0] / f"{OTHER_UUID}.md").write_text("坏掉的 frontmatter", encoding="utf-8")
    (tmp_path / "legacy.txt").write_text(f"# Exemptions\n\n{UUID}\n{UUID}\n", encoding="utf-8")

    status, report = run_checker(inputs, tmp_path, "--legacy-uuid", OTHER_UUID)

    assert status == 0
    assert report["legacy_downgraded"] == 2


def test_checker_rejects_an_unknown_uuid_from_the_legacy_file(inputs, tmp_path):
    """A stale file entry fails even without an explicit CLI exemption."""
    write_atom(inputs[0] / f"{UUID}.md")
    (tmp_path / "legacy.txt").write_text(f"{OTHER_UUID}\n", encoding="utf-8")

    status, report = run_checker(inputs, tmp_path)

    assert status == 1
    assert [issue["code"] for issue in report["errors"]] == ["UnknownLegacyUUID"]

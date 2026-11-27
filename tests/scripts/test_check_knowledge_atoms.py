"""Exercise the knowledge checker through its public CLI and indexing reader."""

import json

import pytest

from pokemon_agent.knowledge.atom_format import sidecar_path
from pokemon_agent.schemas.memory.datastore.knowledge_atom import Atom
from scripts.check_knowledge_atoms import main
from tests._doubles.knowledge import write_test_atom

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
    return write_test_atom(path, Atom(uuid=path.stem, title="Title", body=body, **metadata))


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


def test_checker_requires_fixed_search_header_and_sidecar_fields(inputs, tmp_path):
    path = write_atom(inputs[0] / f"{UUID}.md")
    path.write_bytes(path.read_bytes().replace(b" | scene: walk", b""))

    status, report = run_checker(inputs, tmp_path)

    assert status == 1
    [issue] = report["errors"]
    assert issue["code"] == "InvalidAtomFormat"
    assert "tag lines" in issue["message"]


def test_checker_reports_sidecar_uuid_mismatch_and_long_body(inputs, tmp_path):
    write_atom(inputs[0] / f"{UUID}.md", "字" * 601)
    other = sidecar_path(write_atom(inputs[0] / f"{OTHER_UUID}.md", "另一个正文"))
    other.write_bytes(other.read_bytes().replace(OTHER_UUID.encode(), UUID.encode()))

    status, report = run_checker(inputs, tmp_path)

    assert status == 1
    assert {issue["code"] for issue in report["errors"]} == {"InvalidAtomFormat", "BodyTooLong"}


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
    (inputs[0] / f"{OTHER_UUID}.md").write_text("坏掉的原子", encoding="utf-8")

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
        "LegacyInvalidAtomFormat",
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
    write_atom(knowledge / f"{OTHER_UUID}.md", "abcdefghi")

    status, report = run_checker(inputs, tmp_path)

    assert status == 0
    [issue] = report["warnings"]
    assert issue["code"] == "SimilarBody"
    assert issue["message"].endswith("0.600")


def test_checker_unions_the_legacy_file_and_command_line(inputs, tmp_path):
    """The file accepts comments and blanks; repeated UUIDs are idempotent."""
    write_atom(inputs[0] / f"{UUID}.md", "字" * 601)
    (inputs[0] / f"{OTHER_UUID}.md").write_text("坏掉的原子", encoding="utf-8")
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

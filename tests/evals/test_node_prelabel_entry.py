"""Show that candidate generation runs from baseline traces alone and emits no legacy labels."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from evals.common import node_prelabel
from evals.common.node_scan_models import Composition, RunInput

_ARTIFACTS = (
    "choose.jsonl",
    "judge.jsonl",
    "review.md",
    "gaps.md",
    "act_codes.md",
    "review_result.template.json",
)


def _write_event(trace_dir: Path, seq: int, kind: str, content: dict[str, object]) -> None:
    event = {
        "uuid": f"0000000{seq}-aaaa-bbbb-cccc-000000000000",
        "seq": seq,
        "kind": kind,
        "type": "synthetic",
        "started_at": float(seq),
        "ended_at": float(seq),
        "meta": {
            "run_id": "run-1",
            "source": "task.review_and_judge",
            "episode_id": "episode-1",
            "task_id": "task-1",
            "step": 1,
        },
        "content": content,
    }
    (trace_dir / f"{seq}.json").write_text(json.dumps(event), encoding="utf-8")


def _baseline_run(root: Path) -> RunInput:
    run_dir = root / "sample-1#t1"
    trace_dir = run_dir / "trace"
    trace_dir.mkdir(parents=True)
    _write_event(
        trace_dir,
        1,
        "choose_call",
        {
            "prompt": "choose the next key",
            "prompt_task": "choose",
            "prompt_version": "v1",
            "prompt_hash": "h1",
            "raw": '{"script":"walk_to"}',
        },
    )
    _write_event(trace_dir, 2, "choose_verdict", {"script": {"name": "walk_to", "args": {"x": 1}}})
    _write_event(
        trace_dir, 3, "act_call", {"code": "exit_required", "data": {"code": "exit_required"}}
    )
    return RunInput(
        baseline="synthetic", tier="short", sample_id="sample-1", time_index=1, directory=run_dir
    )


def test_candidate_generation_runs_from_baseline_traces_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = _baseline_run(tmp_path / "baseline")
    output = tmp_path / "candidates"
    composition = Composition(old_reused_samples=[], post_fix_target_samples=["sample-1"])
    monkeypatch.setattr(node_prelabel, "_load_inputs", lambda: (composition, []))
    monkeypatch.setattr(node_prelabel, "_select_runs", lambda _composition: [spec])
    monkeypatch.setattr(sys, "argv", ["node_prelabel", "--output", str(output)])

    exit_code = node_prelabel.main()

    assert exit_code == 0
    assert all((output / name).is_file() for name in _ARTIFACTS)
    rows = [json.loads(line) for line in (output / "choose.jsonl").read_text("utf-8").splitlines()]
    assert [row["rule_id"] for row in rows] == ["C0"]
    assert rows[0]["case"]["prompt_origin"] == "baseline_871"
    assert "legacy" not in rows[0]["case"]["tags"]
    assert all("legacy" not in (output / name).read_text("utf-8") for name in _ARTIFACTS)

"""`scripts/launch_check_report.py` 的示范测试：手造三种输出目录，只走公开入口。

三种目录对应三种结论：全通过、基础设施类失败（不阻塞决策）、决策类失败（不阻塞上线）。
预检用注入的假校验，不依赖真实 ROM / 模型权重。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from inspect_ai.log import EvalConfig, EvalDataset, EvalLog, EvalSample, EvalSpec, write_eval_log
from inspect_ai.scorer import CORRECT, INCORRECT, Score

from scripts.launch_check_report import Check, main, preflight

METRICS = {"redline_violation": False, "input_tokens": 12, "output_tokens": 6, "total_tokens": 18}


def _event(
    seq: int, kind: str, meta: dict[str, Any] | None = None, content: dict[str, Any] | None = None
) -> dict[str, Any]:
    """一条合法 trace 事件：封套八字段齐全，`meta` / `content` 是 JSON 字符串。"""
    return {
        "uuid": f"00000000-0000-7000-8000-{seq:012d}",
        "seq": seq,
        "kind": kind,
        "type": "lifecycle",
        "started_at": 1.0 + seq,
        "ended_at": 1.5 + seq,
        "meta": json.dumps(meta or {"source": "test"}, ensure_ascii=False),
        "content": json.dumps(content or {}, ensure_ascii=False),
    }


def _events(extra: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """一个样本的完整事件流：三层边界 + 知识召回 + 三层判定 + 四层记忆写入。"""
    events = [
        _event(1, "run_start"),
        _event(2, "episode_start"),
        _event(3, "task_start"),
        _event(
            4,
            "read_knowledge",
            {"source": "retrieve_task_knowledge"},
            {"query": "常青市 宝可梦中心", "refs": ["knowledge_pokemon_center_enter.md"]},
        ),
        _event(
            5,
            "judge_verdict",
            {"source": "task.review_and_judge"},
            {"termination": "goal_done", "judge_reason": "已进入宝可梦中心"},
        ),
        _event(6, "write_act_memory"),
        _event(7, "write_task_memory"),
        _event(8, "task_end"),
        _event(
            9,
            "judge_verdict",
            {"source": "review_and_judge"},
            {"termination": "goal_done", "judge_reason": "本局达成"},
        ),
        _event(10, "write_episode_memory"),
        _event(11, "episode_end"),
        _event(
            12,
            "judge_verdict",
            {"source": "run.review_and_judge"},
            {"termination": "goal_done", "judge_reason": "全程达成"},
        ),
        _event(13, "write_run_memory"),
        _event(14, "run_end"),
    ]
    return events + list(extra or [])


def _write_eval(root: Path, success: bool, run_status: str) -> None:
    """手造一份 Inspect 日志：一个样本、一个 time，score metadata 带 e2e_metrics。"""
    metrics = {
        "success": success,
        "run_status": run_status,
        "final_judge_success": success,
        "mechanical_outcome": "pass" if success else "fail",
        **METRICS,
    }
    log = EvalLog(
        status="success",
        eval=EvalSpec(
            task="agent_goal_run",
            created="2026-11-26T00:00:00+00:00",
            dataset=EvalDataset(),
            model="mockllm/model",
            config=EvalConfig(),
        ),
        samples=[
            EvalSample(
                id="s1",
                epoch=1,
                input="跑一局",
                target="goal",
                metadata={"sample_id": "s1"},
                scores={
                    "e2e_scorer": Score(
                        value=CORRECT if success else INCORRECT,
                        explanation="1/1",
                        metadata={
                            "sample_id": "s1",
                            "attempts": [
                                {
                                    "time_index": 1,
                                    "run_id": "r1",
                                    "work_dir": "runs/s1#t1",
                                    "e2e_metrics": metrics,
                                }
                            ],
                        },
                    )
                },
            )
        ],
    )
    write_eval_log(log, str(root / "round.eval"))


def _scenario(
    root: Path, *, success: bool, run_status: str, extra: list[dict[str, Any]] | None = None
) -> Path:
    """造一个 `<output>` 目录：cost_guard、inspect 日志、样本 run.json、trace 与运行日志。"""
    root.mkdir(parents=True)
    _write_eval(root, success, run_status)
    (root / "cost_guard.json").write_text(
        json.dumps(
            {
                "exit_code": 0,
                "spent_cny": 1.5,
                "limit_cny": 10.0,
                "capped": False,
                "cost_source": "balance",
            }
        ),
        encoding="utf-8",
    )
    work = root / "runs" / "s1#t1"
    (work / "trace").mkdir(parents=True)
    (work / "run.json").write_text(
        json.dumps({"run_id": "r1", "invalid": "", "error": ""}), encoding="utf-8"
    )
    for index, event in enumerate(_events(extra), start=1):
        event["seq"] = index
        (work / "trace" / f"{index:03d}.json").write_text(
            json.dumps(event, ensure_ascii=False), encoding="utf-8"
        )
    (root / "run.log").write_text("started\nfinished\n", encoding="utf-8")
    return root


def _edit_event(
    root: Path,
    kind: str,
    *,
    content: dict[str, Any],
    meta: dict[str, Any] | None = None,
    replacement_kind: str | None = None,
) -> None:
    """Change one event body in a hand-built run trace."""
    paths = sorted((root / "runs" / "s1#t1" / "trace").glob("*.json"))
    matches = [
        path for path in paths if json.loads(path.read_text(encoding="utf-8"))["kind"] == kind
    ]
    assert len(matches) == 1
    path = matches[0]
    event = json.loads(path.read_text(encoding="utf-8"))
    event["content"] = json.dumps(content, ensure_ascii=False)
    if meta is not None:
        event["meta"] = json.dumps(meta, ensure_ascii=False)
    if replacement_kind is not None:
        event["kind"] = replacement_kind
    path.write_text(json.dumps(event, ensure_ascii=False), encoding="utf-8")


def test_report_all_pass(tmp_path: Path, capsys: Any) -> None:
    """全通过的目录：P1–P8 与总判定都写 PASS，退出码 0。"""
    root = _scenario(tmp_path / "ok", success=True, run_status="ok")

    code = main(["--root", str(root)])
    out = capsys.readouterr().out

    assert code == 0
    assert "上线验收通过" in out
    assert "[FAIL]" not in out
    assert "召回 1 条" in out and "基础设施 0" in out


def test_p4_rejects_write_error_even_when_retry_left_no_memory_gap(
    tmp_path: Path, capsys: Any
) -> None:
    """A failed attempt remains a P4 failure even when the final write had no gap."""
    root = _scenario(tmp_path / "write_error", success=True, run_status="ok")
    _edit_event(
        root,
        "write_task_memory",
        content={"write_errors": ["McpToolError: first attempt failed"], "memory_gap": False},
    )

    code = main(["--root", str(root)])
    out = capsys.readouterr().out

    assert code == 1
    assert "[FAIL] P4 知识召回与记忆写入" in out
    assert "task=0" in out
    assert "McpToolError: first attempt failed" in out


def test_p4_rejects_memory_read_gap_but_accepts_empty_selection(
    tmp_path: Path, capsys: Any
) -> None:
    """A retrieval gap fails, while no selected notes without an error remains healthy."""
    empty = _event(
        15,
        "read_selection",
        {"source": "retrieve_task_background"},
        {
            "source": "memory_module",
            "selected_ids": [],
            "error": None,
            "memory_gap": False,
        },
    )
    healthy = _scenario(tmp_path / "empty_selection", success=True, run_status="ok", extra=[empty])

    healthy_code = main(["--root", str(healthy)])
    healthy_out = capsys.readouterr().out

    gap = _event(
        15,
        "read_selection",
        {"source": "retrieve_task_background"},
        {
            "source": "memory_module",
            "selected_ids": [],
            "error": None,
            "memory_gap": True,
        },
    )
    broken = _scenario(tmp_path / "read_gap", success=True, run_status="ok", extra=[gap])

    broken_code = main(["--root", str(broken)])
    broken_out = capsys.readouterr().out

    assert healthy_code == 0
    assert "[FAIL] P4" not in healthy_out
    assert broken_code == 1
    assert "[FAIL] P4 知识召回与记忆写入" in broken_out
    assert "read_selection：memory_gap=true" in broken_out


def test_p4_accepts_successful_summary_fallback_as_memory_evidence(
    tmp_path: Path, capsys: Any
) -> None:
    """A model-summary fallback is valid memory evidence when its write succeeded."""
    root = _scenario(tmp_path / "fallback", success=True, run_status="ok")
    _edit_event(
        root,
        "write_task_memory",
        replacement_kind="task_summary_fallback",
        content={
            "task_id": "t1",
            "act_count": 1,
            "summary_source": "mechanical",
            "cause": "summary_retries_exhausted",
            "write_result": "success",
            "failure_type": "",
        },
    )

    code = main(["--root", str(root)])
    out = capsys.readouterr().out

    assert code == 0
    assert "[FAIL] P4" not in out
    assert "task=1" in out


def test_p4_deduplicates_write_and_fallback_failure_for_same_record(
    tmp_path: Path, capsys: Any
) -> None:
    """A failed fallback emits one diagnostic when its write event reports the same failure."""
    fallback = _event(
        15,
        "task_summary_fallback",
        {"source": "task_summary_fallback", "task_id": "t1"},
        {
            "task_id": "t1",
            "act_count": 1,
            "summary_source": "mechanical",
            "cause": "summary_retries_exhausted",
            "write_result": "failure",
            "failure_type": "McpToolError",
        },
    )
    root = _scenario(
        tmp_path / "duplicate_failure", success=True, run_status="ok", extra=[fallback]
    )
    _edit_event(
        root,
        "write_task_memory",
        meta={"source": "task_summary_fallback", "task_id": "t1"},
        content={"write_errors": ["McpToolError"], "memory_gap": True},
    )

    code = main(["--root", str(root)])
    out = capsys.readouterr().out

    assert code == 1
    assert "[FAIL] P4 知识召回与记忆写入" in out
    assert out.count("记忆写入失败") == 1


def test_report_infrastructure_failure(tmp_path: Path, capsys: Any) -> None:
    """模型重试耗尽的样本：归为基础设施类失败，总判定不通过。"""
    failure = _event(
        15,
        "call_failed",
        {"source": "task.plan"},
        {"link": "plan", "exception": "MaxRetriesExceeded", "reason": "重试耗尽"},
    )
    root = _scenario(tmp_path / "infra", success=False, run_status="error", extra=[failure])

    code = main(["--root", str(root)])
    out = capsys.readouterr().out

    assert code == 1
    assert "基础设施 1，决策 0" in out
    assert "MaxRetriesExceeded" in out
    assert "上线验收通过" not in out


def test_report_decision_failure_does_not_block(tmp_path: Path, capsys: Any) -> None:
    """判定失败但链路无异常：归为决策类，不阻塞上线（决策类失败是评测要测的东西）。"""
    root = _scenario(tmp_path / "decision", success=False, run_status="ok")

    code = main(["--root", str(root)])
    out = capsys.readouterr().out

    assert code == 0
    assert "基础设施 0，决策 1" in out
    assert "上线验收通过" in out


def test_report_detects_uncaught_traceback(tmp_path: Path, capsys: Any) -> None:
    """运行日志里出现未捕获异常栈：P1 判 FAIL，退出码非 0。"""
    root = _scenario(tmp_path / "traceback", success=True, run_status="ok")
    (root / "run.log").write_text(
        "start\nTraceback (most recent call last):\n  ...\n", encoding="utf-8"
    )

    code = main(["--root", str(root)])
    out = capsys.readouterr().out

    assert code == 1
    assert "[FAIL] P1 退出码与异常栈" in out


def test_report_flags_missing_trace_layer(tmp_path: Path, capsys: Any) -> None:
    """样本缺 task 层收尾账：P3 判 FAIL 并指出缺哪一笔。"""
    root = _scenario(tmp_path / "broken", success=True, run_status="ok")
    for path in (root / "runs" / "s1#t1" / "trace").glob("*.json"):
        event = json.loads(path.read_text(encoding="utf-8"))
        if event["kind"] == "task_end":
            event["kind"] = "task_note"
            path.write_text(json.dumps(event, ensure_ascii=False), encoding="utf-8")

    code = main(["--root", str(root)])
    out = capsys.readouterr().out

    assert code == 1
    assert "[FAIL] P3 trace 三层边界与自洽" in out
    assert "缺 task 层 task_end/task_error" in out


def test_preflight_reports_json_and_pass_with_injected_checks(capsys: Any) -> None:
    """预检用注入的假校验：不碰真实 ROM / 模型权重，JSON 里列出样本与各项结论。"""
    code = preflight(
        "short",
        Path("config.json"),
        environment=lambda: Check("预检·venv 与导入路径", True, ("解释器 fake",)),
        assets=lambda version: (
            [Check("预检·ROM 与起点存档", True, ("rom ok",))],
            [{"sample_id": "s1", "tier": "short", "category": "battle"}],
        ),
        config=lambda path, profile: (
            Check("预检·配置与模型", True, ("cfg ok",)),
            {"version": "v-test"},
        ),
    )
    out = capsys.readouterr().out
    payload = json.loads(out.rsplit("\n", 2)[0])

    assert code == 0
    assert out.strip().endswith("PASS")
    assert payload["version"] == "v-test"
    assert payload["samples"] == [{"sample_id": "s1", "tier": "short", "category": "battle"}]
    assert [check["passed"] for check in payload["checks"]] == [True, True, True]


def test_preflight_fails_when_a_check_fails(capsys: Any) -> None:
    """任一预检项不通过：末行 FAIL，退出码 1。"""
    code = preflight(
        None,
        Path("config.json"),
        environment=lambda: Check("预检·venv 与导入路径", False, ("解释器不对",)),
        assets=lambda version: ([Check("预检·ROM 与起点存档", True, ("rom ok",))], []),
        config=lambda path, profile: (
            Check("预检·配置与模型", True, ("cfg ok",)),
            {"version": "v"},
        ),
    )
    out = capsys.readouterr().out

    assert code == 1
    assert out.strip().endswith("FAIL")

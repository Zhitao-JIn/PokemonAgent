"""T-TRACE：`context_read_audit.py` 数得对、判得对、层级映射不漏。

审计脚本是 spec I2 的离线判据：**"每层每作用域只装一次"这件事只能靠账证明**。
这里用合成 trace（同一份落盘形状）钉三件事：计数、越界退出码、映射表覆盖
`node_io` 里所有会发读账 / 吸收账的 source（漏一个，那个 source 的账就会静默落进
"未登记"而不是进层）。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from _harness_fixtures import node_io

from scripts import context_read_audit


def _event(
    kind: str,
    source: str,
    *,
    event_type: str = "memory_io",
    episode_id: str = "r1-ep1",
    task_id: str = "",
    run_id: str = "r1",
    content: dict | None = None,
) -> dict:
    return {
        "uuid": f"{kind}-{source}-{episode_id}-{task_id}",
        "seq": 0,
        "kind": kind,
        "type": event_type,
        "started_at": 0.0,
        "ended_at": 0.0,
        "meta": json.dumps(
            {
                "run_id": run_id,
                "branch": "main",
                "source": source,
                "episode_id": episode_id,
                "task_id": task_id,
                "step": 1,
            }
        ),
        "content": json.dumps(content or {}),
    }


def _write(tmp_path: Path, events: list[dict]) -> Path:
    trace = tmp_path / "trace"
    trace.mkdir()
    for number, event in enumerate(events):
        (trace / f"{number:04d}.json").write_text(
            json.dumps(event, ensure_ascii=False), encoding="utf-8"
        )
    return trace


def _config(tmp_path: Path, *, max_rounds: int = 2) -> Path:
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "loop": {
                    "memory_expansion": {
                        layer: {"max_rounds": max_rounds, "max_expanded": 3}
                        for layer in ("run", "episode", "task")
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    return path


def _mixed_events() -> list[dict]:
    return [
        # run 层（episode_id / task_id 位都放 run_id）
        _event("read_episode_memory", "run.perceive", episode_id="r1", task_id="r1"),
        _event("read_run_memory", "run.perceive", episode_id="r1", task_id="r1"),
        _event("read_knowledge", "run.retrieve_knowledge", episode_id="r1", task_id="r1"),
        _event(
            "absorb_working_set",
            "run.absorb_episode",
            episode_id="r1",
            task_id="r1",
            content={"query": "absorb origin=carried", "refs": ["r1-ep1"]},
        ),
        _event(
            "plan_call",
            "plan_run",
            event_type="model_call",
            episode_id="r1",
            task_id="r1",
            content={"input_tokens": "100"},
        ),
        # episode 层
        _event("read_task_memory", "retrieve_task_memories"),
        _event("read_episode_memory", "retrieve_episode_index"),
        _event("read_knowledge", "retrieve_knowledge_semantic_memory"),
        _event(
            "absorb_working_set",
            "absorb_task",
            content={"query": "absorb origin=carried", "refs": ["(r1-ep1, t1)"]},
        ),
        # task 层
        _event("read_act_memory", "retrieve_act_memories", task_id="t1"),
        _event("read_knowledge", "retrieve_task_knowledge", task_id="t1"),
        _event(
            "read_selection",
            "retrieve_task_background",
            task_id="t1",
            content={"purpose": "task.background"},
        ),
        _event(
            "select_expansion_call",
            "retrieve_task_background",
            event_type="model_call",
            task_id="t1",
            content={"input_tokens": "7"},
        ),
    ]


def test_counts_land_in_the_right_layer_and_scope(tmp_path: Path) -> None:
    events, skipped = context_read_audit.load_events(_write(tmp_path, _mixed_events()))

    result = context_read_audit.audit(events, context_read_audit.load_limits(_config(tmp_path)))

    assert skipped == 0
    run, episode, task = (result["layers"][layer] for layer in ("run", "episode", "task"))
    assert run["r1"]["read_knowledge"] == {"run.retrieve_knowledge": 1}
    assert run["r1"]["read_episode_memory"] == {"run.perceive": 1}
    assert run["r1"]["read_run_memory"] == {"run.perceive": 1}
    assert run["r1"]["absorb_working_set"] == {"carried": 1, "store_catchup": 0}
    assert run["r1"]["input_tokens"] == 100
    assert episode["r1-ep1"]["read_knowledge"] == {"retrieve_knowledge_semantic_memory": 1}
    assert episode["r1-ep1"]["read_task_memory"] == {"retrieve_task_memories": 1}
    assert episode["r1-ep1"]["absorb_working_set"] == {"carried": 1, "store_catchup": 0}
    assert task["r1-ep1/t1"]["read_act_memory"] == {"retrieve_act_memories": 1}
    assert task["r1-ep1/t1"]["read_knowledge"] == {"retrieve_task_knowledge": 1}
    assert task["r1-ep1/t1"]["read_selection"] == 1
    assert task["r1-ep1/t1"]["select_expansion_call"] == 1
    assert task["r1-ep1/t1"]["input_tokens"] == 7
    assert result["violations"] == []
    assert result["unknown"] == {}


def test_json_output_has_layers_scopes_and_violations(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    trace = _write(tmp_path, _mixed_events())
    config = _config(tmp_path)

    assert context_read_audit.main([str(trace), "--json", "--config", str(config)]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert set(payload) == {"layers", "violations", "unknown", "skipped_files"}
    assert payload["layers"]["task"]["r1-ep1/t1"]["read_act_memory"] == {"retrieve_act_memories": 1}
    assert payload["violations"] == []


def test_an_over_limit_read_makes_the_script_exit_nonzero(tmp_path: Path) -> None:
    events = [
        _event("read_act_memory", "retrieve_act_memories", task_id="t1"),
        _event("read_act_memory", "retrieve_act_memories", task_id="t1"),
        _event("read_selection", "retrieve_task_background", task_id="t1"),
        _event("read_selection", "retrieve_task_background", task_id="t1"),
        _event("read_selection", "retrieve_task_background", task_id="t1"),
    ]
    trace = _write(tmp_path, events)
    config = _config(tmp_path, max_rounds=2)

    result = context_read_audit.audit(
        context_read_audit.load_events(trace)[0], context_read_audit.load_limits(config)
    )

    assert {item["what"] for item in result["violations"]} == {
        "read_act_memory[retrieve_act_memories]",
        "read_selection",
    }
    assert context_read_audit.main([str(trace), "--config", str(config)]) == 1


def test_the_layer_map_covers_every_source_that_writes_read_or_absorb_accounts() -> None:
    """映射表漏一个 source，那些账就不会进任何层——所以这里按 `node_io` 的指纹反查。"""
    producers = {
        source
        for source, fingerprints in node_io.NODE_FINGERPRINTS.items()
        if any(kind in context_read_audit.AUDITED_KINDS for _type, kind in fingerprints)
    }
    # task 层的背景读口只发 selection / expansion 账（没有登记指纹），显式要求它在表里。
    producers |= {"retrieve_task_background"}

    missing = sorted(producers - set(context_read_audit.LAYER_BY_SOURCE))
    assert producers <= set(context_read_audit.LAYER_BY_SOURCE), (
        f"这些 source 会发读账 / 吸收账却没进映射表：{missing}"
    )
    assert set(context_read_audit.LAYER_BY_SOURCE) <= node_io.KNOWN_SOURCES

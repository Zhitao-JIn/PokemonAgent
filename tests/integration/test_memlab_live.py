"""A FakeLLM gameplay run connected to real MCP memory and live Haiku retrieval."""

import json
import os
from pathlib import Path
from tempfile import mkdtemp

import pytest
from _harness_fixtures.harness import GOAL, build_fake

from pokemon_agent.mcpclient import MemlabTool
from scripts.memlab_bench import ROOT, StopLiveRun, live_remote, llm_rows

pytestmark = pytest.mark.skipif(os.getenv("MEMLAB_LIVE") != "1", reason="requires live memlab")


def test_run_writes_all_events_and_unit_notes_through_live_memlab(tmp_path) -> None:
    fake = build_fake(
        tmp_path, run_id="r1", tasks_per_plan=1, episode=lambda _: True, run=lambda _: True
    )
    live_root = ROOT / "930-live"
    live_root.mkdir(parents=True, exist_ok=True)
    directory = Path(mkdtemp(prefix="integration-", dir=live_root))
    try:
        with live_remote(directory) as (remote, data):
            tool = MemlabTool(remote)
            runtime = fake.run_rt
            runtime.memlab = runtime.episode.memlab = runtime.episode.task.memlab = tool
            fake.harness.run("r1", [GOAL])
            events = remote.events_list("campaign/default/run/r1", limit=1000)
            before_retrieval = len(llm_rows(data))
            result = remote.agent_retrieve(
                "请返回 r1 的全部运行、局和任务总结，按要求打开每篇笔记。",
                "检查 /memories/units/campaign/default/run/r1 下的所有层级。"
                "需要返回每篇真实的 note.md，包括 run、episode 和 task。",
            )
            retrieval_rows = llm_rows(data)[before_retrieval:]
    except StopLiveRun as error:
        pytest.exit(str(error), returncode=2)
    traces = fake.trace.read_events()
    assert len(events) == sum(event.kind == "act_call" for event in traces)
    expected_scopes = {"campaign/default/run/r1"}
    for trace in traces:
        meta = json.loads(trace.meta)
        episode_scope = f"campaign/default/run/r1/episode/{meta['episode_id']}"
        if trace.kind == "episode_end":
            expected_scopes.add(episode_scope)
        if trace.kind == "task_end":
            expected_scopes.add(f"{episode_scope}/task/{meta['task_id']}")
    assert len(expected_scopes) >= 3
    assert result.error is None, result.error
    assert retrieval_rows and all(row["usage"]["input_tokens"] > 0 for row in retrieval_rows)
    assert {note.scope for note in result.notes} == expected_scopes
    assert len(result.notes) == len(expected_scopes)
    records = [json.loads(trace.content) for trace in traces if trace.kind == "read_selection"]
    assert sorted(record["purpose"] for record in records) == [
        "episode.background",
        "run.background",
        "task.background",
    ]
    assert all(
        record["source"] == "memory_module" and not record.get("error") for record in records
    )

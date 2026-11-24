"""合成旧种子经两份 JSONL 装入新的 MCP 替身。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from _harness_fixtures.harness import GOAL, build_fake
from _harness_fixtures.memlab import FakeMemlabMcpTool

from pokemon_agent.mcpclient.memlab_events import event_to_act
from pokemon_agent.mcpclient.memlab_notes import compose_note, render_unit_note, unit_scope
from scripts.convert_memory_seeds import convert_seed, load_seed


def _write_json(folder: Path, uuid: str, payload: dict[str, Any], text: str = "") -> None:
    folder.mkdir(parents=True, exist_ok=True)
    record = {"uuid": uuid, "metadata": {}, "payload": payload, "text": text}
    (folder / f"{uuid}.json").write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")


def _write_md(folder: Path, uuid: str, payload: dict[str, Any], text: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    head = json.dumps({"uuid": uuid, "metadata": {}, "payload": payload}, ensure_ascii=False)
    (folder / f"{uuid}.md").write_text(f"---\n{head}\n---\n{text}\n", encoding="utf-8")


@pytest.fixture(scope="module")
def legacy_seed(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Any]:
    root = tmp_path_factory.mktemp("legacy")
    fake = build_fake(root / "run", run_id="r1")
    fake.harness.run("r1", [GOAL])
    memory, seed = fake.memory, root / "seed"
    for n, act in enumerate(memory.acts):
        _write_json(seed / "step_memory", f"a{n}", act.model_dump(mode="json"))
    for n, task in enumerate(memory.tasks):
        _write_json(seed / "task_memory", f"t{n}", task.model_dump(mode="json"), task.summary)
    for n, item in enumerate(memory.episodes):
        body = item.model_dump(mode="json", exclude={"markdown"})
        _write_md(seed / "episode_memory", f"e{n}", body, item.markdown)
    for n, item in enumerate(memory.runs):
        _write_md(
            seed / "run_memory",
            f"r{n}",
            item.model_dump(mode="json", exclude={"markdown"}),
            item.markdown,
        )
    (seed / "step_memory" / "index.json").write_text("{}", encoding="utf-8")
    return seed, memory


def test_seed_reconciles_and_loads_every_record(
    legacy_seed: tuple[Path, Any], tmp_path: Path
) -> None:
    seed, memory = legacy_seed
    output = tmp_path / "out"
    remote = FakeMemlabMcpTool()

    counts = convert_seed(seed, output)
    load_seed(output, remote)

    assert counts == {
        "act": len(memory.acts),
        "task": len(memory.tasks),
        "episode": len(memory.episodes),
        "run": len(memory.runs),
    }
    assert set(p.name for p in output.iterdir()) == {"events.jsonl", "notes.jsonl"}
    assert {event_to_act(e).model_dump_json() for e in remote.events} == {
        a.model_copy(update={"before_frame": None, "after_frame": None}).model_dump_json()
        for a in memory.acts
    }
    expected = {
        unit_scope(m, memory.runs[0].campaign_id): compose_note(*render_unit_note(m))
        for m in [*memory.tasks, *memory.episodes, *memory.runs]
    }
    assert {k: n.text for k, n in remote.notes.items()} == expected

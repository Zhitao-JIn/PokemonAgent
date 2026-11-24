"""将旧记忆种子转换为 events.jsonl 和 notes.jsonl，校验往返后供 MCP 装载。"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from pokemon_agent.mcpclient.memlab_events import act_to_event, event_to_act
from pokemon_agent.mcpclient.memlab_notes import (
    compose_note,
    parse_unit_note,
    render_unit_note,
    unit_scope,
)
from pokemon_agent.mcpclient.memlab_tool import MemlabOperations, MemoryEvent, UnitNote
from pokemon_agent.schemas.memory import (
    DEFAULT_CAMPAIGN_ID,
    ActMemory,
    EpisodeMemory,
    RunMemory,
    TaskMemory,
)

Row = TypeVar("Row", bound=BaseModel)


def _records(folder: Path, model: type[Row]) -> Iterator[tuple[Row, Path]]:
    for source in sorted(folder.glob("*")):
        if source.name == "index.json" or source.suffix not in {".md", ".json"}:
            continue
        raw = source.read_text(encoding="utf-8")
        if source.suffix == ".md":
            header, boundary, body = raw[4:].partition("\n---\n")
            if not raw.startswith("---\n") or not boundary:
                raise ValueError(f"{source}: missing frontmatter")
            payload = json.loads(header)["payload"]
            payload["markdown"] = body.removesuffix("\n")
        else:
            payload = json.loads(raw)["payload"]
        yield model.model_validate(payload), source


def _rows(path: Path, model: type[Row]) -> Iterator[Row]:
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            yield model.model_validate_json(line)


def _write(path: Path, rows: list[Row]) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(row.model_dump_json() + "\n")


def convert_seed(
    source: Path, output: Path, *, campaign_id: str = DEFAULT_CAMPAIGN_ID
) -> dict[str, int]:
    """校验两份产物与各族源记录；输出目录须为空，重复事件或作用域报错。"""
    if not source.is_dir():
        raise FileNotFoundError(source)
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(output)
    runs = [item for item, _ in _records(source / "run_memory", RunMemory)]
    campaigns = {run.run_id: run.campaign_id for run in runs}
    tasks = [item for item, _ in _records(source / "task_memory", TaskMemory)]
    episodes = [item for item, _ in _records(source / "episode_memory", EpisodeMemory)]
    acts, events = {}, []
    for act, path in _records(source / "step_memory", ActMemory):
        when = datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat()
        event = act_to_event(act, campaigns.get(act.run_id, campaign_id), when)
        if event.id in acts:
            raise ValueError(f"duplicate event {event.id}")
        acts[event.id] = act
        events.append(event)
    units, notes = {}, []
    for memory in [*tasks, *episodes, *runs]:
        scope = unit_scope(memory, campaigns.get(memory.run_id, campaign_id))
        if scope in units:
            raise ValueError(f"duplicate scope {scope}")
        units[scope] = memory
        description, stamp, body = render_unit_note(memory)
        notes.append(UnitNote(scope=scope, description=description, stamp=stamp, body=body))
    output.mkdir(parents=True, exist_ok=True)
    _write(output / "events.jsonl", sorted(events, key=lambda e: (e.scope, e.seq)))
    _write(output / "notes.jsonl", notes)
    for event in _rows(output / "events.jsonl", MemoryEvent):
        expected = acts.pop(event.id).model_copy(update={"before_frame": None, "after_frame": None})
        if event_to_act(event) != expected:
            raise ValueError(f"event round trip failed: {event.id}")
    for note in _rows(output / "notes.jsonl", UnitNote):
        restored = parse_unit_note(
            compose_note(note.description, note.stamp, note.body), note.scope
        )
        exclude = {"first_frame", "last_frame", "pointers"}
        if restored.model_dump(exclude=exclude) != units.pop(note.scope).model_dump(
            exclude=exclude
        ):
            raise ValueError(f"note round trip failed: {note.scope}")
    if acts or units:
        raise ValueError("seed output is incomplete")
    return {"act": len(events), "task": len(tasks), "episode": len(episodes), "run": len(runs)}


def load_seed(source: Path, remote: MemlabOperations) -> None:
    """按文件序装载；遇拒收报告原始错误，已接受事件可安全重放。"""
    from itertools import islice

    events = _rows(source / "events.jsonl", MemoryEvent)
    while batch := list(islice(events, 1000)):
        result = remote.events_ingest(batch)
        if result.rejected or result.stored + result.existing != len(batch):
            raise ValueError(f"incomplete seed ingest: {result}")
    for note in _rows(source / "notes.jsonl", UnitNote):
        remote.units_note(note.scope, note.description, note.body, note.stamp)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--campaign-id", default=DEFAULT_CAMPAIGN_ID)
    args = parser.parse_args()
    print(json.dumps(convert_seed(args.source, args.output, campaign_id=args.campaign_id)))


if __name__ == "__main__":
    main()

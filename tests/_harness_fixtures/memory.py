"""知识召回替身与 memlab 写入观察夹具。"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from pokemon_agent.mcpclient import MemlabTool
from pokemon_agent.mcpclient.memlab_notes import render_unit_note
from pokemon_agent.schemas.harness import FromHarnessToMemoryToolRecallReq, FromHarnessToMemoryToolRecallResp
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToMemlabToolIngestReq, FromHarnessToMemlabToolIngestResp,
    FromHarnessToMemlabToolUnitsNoteReq, FromHarnessToMemlabToolUnitsNoteResp, RetrievedNote,
)
from pokemon_agent.schemas.memory import ActMemory, TaskMemory, EpisodeMemory, RunMemory
from .memlab import FakeMemlabMcpTool

SUBTASK = "子任务"
"""假拆解给出的每个 task 的目标文字（task 层判定据此认出自己）。"""

_MOCK_DELAY_SECONDS = 0.003
"""每个假件返回前垫的延迟（2026-09-27）。

目的有二：让 rehearsal/测试里的账本带上**非零的真实形状**——模型账的
payload 双时刻（真 `brain.py` 在 provider 前后取时，假件在这里同形盖戳，
练的是 `render._payload_time` 提取路径）与检索 req 的计时字段不再是 0；
也让 UI 时间线上相邻的账拉开一点间隔。
"""

Policy = Callable[[int], bool]
"""第 n 次（从 1 起）被问"完成了没有"时的回答。"""


class MemoryToolPortDouble:
    def recall(self, req: FromHarnessToMemoryToolRecallReq) -> FromHarnessToMemoryToolRecallResp:
        assert req.query.strip()
        time.sleep(_MOCK_DELAY_SECONDS)
        return FromHarnessToMemoryToolRecallResp()


class _Memory(MemoryToolPortDouble):
    """记录测试中交给 memlab 的动作与总结，便于核对原始写入参数。"""

    def __init__(self, _snapshot_dir: Path | None = None) -> None:
        self.acts: list[ActMemory] = []
        self.tasks: list[TaskMemory] = []
        self.episodes: list[EpisodeMemory] = []
        self.runs: list[RunMemory] = []


class FixtureMemlabTool(MemlabTool):
    def __init__(self, memory: _Memory | None = None) -> None:
        self.remote = FakeMemlabMcpTool()
        self.submitted = memory
        super().__init__(self.remote)

    def ingest(self, req: FromHarnessToMemlabToolIngestReq) -> FromHarnessToMemlabToolIngestResp:
        result = super().ingest(req)
        if self.submitted is not None and not result.rejected:
            self.submitted.acts.extend(req.acts)
        return result

    def units_note(self, req: FromHarnessToMemlabToolUnitsNoteReq) -> FromHarnessToMemlabToolUnitsNoteResp:
        result = super().units_note(req)
        if self.submitted is not None:
            if isinstance(req.memory, TaskMemory):
                self.submitted.tasks.append(req.memory)
            elif isinstance(req.memory, EpisodeMemory):
                _upsert(self.submitted.episodes, req.memory, "episode_id")
            else:
                _upsert(self.submitted.runs, req.memory, "run_id")
        return result


def _upsert(records: list, memory: TaskMemory | EpisodeMemory | RunMemory, identity: str) -> None:
    """按身份字段替换同一作用域的旧记录，镜像 memlab 的 scope 级 upsert。"""
    for index, existing in enumerate(records):
        if getattr(existing, identity) == getattr(memory, identity):
            records[index] = memory
            return
    records.append(memory)


def memory_note(memory: TaskMemory | EpisodeMemory | RunMemory) -> RetrievedNote:
    description, _stamp, _body = render_unit_note(memory)
    identity = "run_id" if isinstance(memory, RunMemory) else (
        "episode_id" if isinstance(memory, EpisodeMemory) else "task_id"
    )
    return RetrievedNote(
        id=getattr(memory, identity),
        scope=None,
        title=description,
        description=description,
        text=description,
        memory=None,
    )

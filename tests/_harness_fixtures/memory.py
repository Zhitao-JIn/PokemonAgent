"""用假大脑 / 假世界 / 假记忆把**真的三张图**跑一遍，交回落盘账本——给 `test_node_io.py` 当样本。

图、harness、`TraceTool` 渲染与落盘都是真的；只有模型、PyBoy、记忆库是假的。
这样核对脚本面对的是**真实形状**的账，而不是手写的近似品：harness 改了发账顺序，
这里立刻跟着变。

三个判定按目标文字分层：task 的目标恒为 `SUBTASK`，run 的目标以"依次完成"开头，
其余是 episode 的目标。每层给一个"第 n 次被问时判不判完成"的函数。
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolExpandReq,
    FromHarnessToMemoryToolExpandResp,
    FromHarnessToMemoryToolIndexReq,
    FromHarnessToMemoryToolIndexResp,
    FromHarnessToMemoryToolMemorizedRecord,
    FromHarnessToMemoryToolMemorizeReq,
    FromHarnessToMemoryToolMemorizeResp,
    FromHarnessToMemoryToolRecallItem,
    FromHarnessToMemoryToolRecallReq,
    FromHarnessToMemoryToolRecallResp,
)
from pokemon_agent.schemas.memory import (
    ActMemory,
    EpisodeMemory,
    MemoryIndexRow,
    RunMemory,
    TaskMemory,
)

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
    """Default no-record implementations for narrow harness memory doubles."""

    def index(self, _req: FromHarnessToMemoryToolIndexReq) -> FromHarnessToMemoryToolIndexResp:
        return FromHarnessToMemoryToolIndexResp(rows=[])

    def expand(self, req: FromHarnessToMemoryToolExpandReq) -> FromHarnessToMemoryToolExpandResp:
        return FromHarnessToMemoryToolExpandResp(items=[], missing=list(req.ids))


class _Memory(MemoryToolPortDouble):
    """只记在内存里的记忆库。"""

    def __init__(self, _snapshot_dir: Path | None = None) -> None:
        self.acts: list = []
        self.tasks: list = []
        self.episodes: list = []
        self.runs: list = []

    def recall(self, req: FromHarnessToMemoryToolRecallReq) -> FromHarnessToMemoryToolRecallResp:
        time.sleep(_MOCK_DELAY_SECONDS)
        items: list = []
        episode_id = req.conditions.get("episode_id")
        if req.conditions.get("runs") == "all":
            return FromHarnessToMemoryToolRecallResp(
                items=[
                    FromHarnessToMemoryToolRecallItem(
                        kind="run",
                        uuid=f"r{i}",
                        score=None,
                        content=memory.markdown,
                        payload=memory.model_dump(exclude={"markdown"}),
                    )
                    for i, memory in enumerate(self.runs)
                ]
            )
        if episode_id:
            items += [
                {
                    "kind": "act",
                    "uuid": f"a{i}",
                    "score": None,
                    "content": a.action,
                    "payload": a.model_dump(),
                }
                for i, a in enumerate(self.acts)
                if a.episode_id == episode_id
            ]
            items += [
                {
                    "kind": "task",
                    "uuid": f"t{i}",
                    "score": None,
                    "content": m.summary,
                    "payload": m.model_dump(),
                }
                for i, m in enumerate(self.tasks)
                if m.episode_id == episode_id
            ]
        if req.conditions:
            hits = [
                m
                for m in self.episodes
                if all(getattr(m, k) == v for k, v in req.conditions.items())
            ]
            items += [
                {
                    "kind": "episode",
                    "uuid": f"e{i}",
                    "score": None,
                    "content": m.markdown,
                    "payload": m.model_dump(exclude={"markdown"}),
                }
                for i, m in enumerate(hits)
            ]
        return FromHarnessToMemoryToolRecallResp(
            items=[FromHarnessToMemoryToolRecallItem(**item) for item in items]
        )

    def memorize(
        self, req: FromHarnessToMemoryToolMemorizeReq
    ) -> FromHarnessToMemoryToolMemorizeResp:
        stored = []
        for record in req.records:
            count = len(self.acts) + len(self.tasks) + len(self.episodes) + len(self.runs)
            uuid_ = f"{record.kind}-{count}"
            if record.kind == "act":
                self.acts.append(ActMemory.model_validate(record.payload))
            elif record.kind == "task":
                self.tasks.append(TaskMemory.model_validate(record.payload))
            elif record.kind == "run":
                self.runs.append(
                    RunMemory(
                        **record.payload,
                    )
                )
            elif record.kind == "episode":
                self.episodes.append(
                    EpisodeMemory(
                        **record.payload,
                    )
                )
            stored.append(FromHarnessToMemoryToolMemorizedRecord(kind=record.kind, uuid=uuid_))
        return FromHarnessToMemoryToolMemorizeResp(stored=stored)

    def index(self, req: FromHarnessToMemoryToolIndexReq) -> FromHarnessToMemoryToolIndexResp:
        key, value = next(iter(req.scope.items()))
        kind_by_key = {
            "campaign_id": "run",
            "run_id": "episode",
            "episode_id": "task",
            "task_id": "act",
        }
        records = {
            "run": self.runs,
            "episode": self.episodes,
            "task": self.tasks,
            "act": self.acts,
        }[kind_by_key[key]]
        rows = []
        for position, memory in enumerate(records):
            if str(getattr(memory, key, "")) != value:
                continue
            rows.append(
                MemoryIndexRow(
                    id=f"{kind_by_key[key]}-{position}",
                    kind=kind_by_key[key],
                    parent_id=str(
                        getattr(
                            memory,
                            {
                                "run": "campaign_id",
                                "episode": "run_id",
                                "task": "episode_id",
                                "act": "task_id",
                            }[kind_by_key[key]],
                            "",
                        )
                    ),
                    run_id=getattr(memory, "run_id", ""),
                    episode_id=getattr(memory, "episode_id", ""),
                    task_id=getattr(memory, "task_id", ""),
                    goal=getattr(memory, "goal", getattr(memory, "run_goal", "")),
                    summary=getattr(memory, "summary", ""),
                    index=getattr(memory, "index", {"headline": "", "keys": [], "evidence": []}),
                    child_count=len(getattr(memory, "pointers", [])),
                    has_detail=True,
                    created_order=len(rows),
                )
            )
        return FromHarnessToMemoryToolIndexResp(rows=rows)

    def expand(self, req: FromHarnessToMemoryToolExpandReq) -> FromHarnessToMemoryToolExpandResp:
        items = []
        missing = []
        for requested_id in req.ids:
            found = None
            for kind, records in (
                ("act", self.acts),
                ("task", self.tasks),
                ("episode", self.episodes),
                ("run", self.runs),
            ):
                for position, memory in enumerate(records):
                    if requested_id == f"{kind}-{position}":
                        if kind == "act":
                            content = memory.action
                        elif kind == "task":
                            content = memory.summary
                        else:
                            content = memory.markdown
                        found = FromHarnessToMemoryToolRecallItem(
                            kind=kind,
                            uuid=requested_id,
                            score=None,
                            content=content,
                            payload=memory.model_dump(exclude={"markdown"})
                            if kind in {"run", "episode"}
                            else memory.model_dump(),
                        )
                        break
                if found:
                    break
            if found:
                items.append(found)
            else:
                missing.append(requested_id)
        return FromHarnessToMemoryToolExpandResp(items=items, missing=missing)

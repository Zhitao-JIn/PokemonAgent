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

from pokemon_agent.brain import ExpansionChoice
from pokemon_agent.mcpclient import MemlabTool
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolSelectExpansionReq,
    FromHarnessToBrainToolSelectExpansionResp,
    FromHarnessToMemoryToolExpandReq,
    FromHarnessToMemoryToolExpandResp,
    FromHarnessToMemoryToolIndexReq,
    FromHarnessToMemoryToolIndexResp,
    FromHarnessToMemoryToolMemorizedRecord,
    FromHarnessToMemoryToolMemorizeRecord,
    FromHarnessToMemoryToolMemorizeReq,
    FromHarnessToMemoryToolMemorizeResp,
    FromHarnessToMemoryToolRecallItem,
    FromHarnessToMemoryToolRecallReq,
    FromHarnessToMemoryToolRecallResp,
    FromHarnessToMemoryToolRunExistsReq,
    FromHarnessToMemoryToolRunExistsResp,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToMemlabToolIngestReq,
    FromHarnessToMemlabToolIngestResp,
    FromHarnessToMemlabToolUnitsNoteReq,
    FromHarnessToMemlabToolUnitsNoteResp,
)
from pokemon_agent.schemas.memory import (
    ActMemory,
    EpisodeMemory,
    MemoryIndexRow,
    MemoryTreeNode,
    RunMemory,
    TaskMemory,
)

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
    """Default no-record implementations for narrow harness memory doubles."""

    def run_exists(
        self, _req: FromHarnessToMemoryToolRunExistsReq
    ) -> FromHarnessToMemoryToolRunExistsResp:
        return FromHarnessToMemoryToolRunExistsResp(exists=False)

    def index(self, _req: FromHarnessToMemoryToolIndexReq) -> FromHarnessToMemoryToolIndexResp:
        return FromHarnessToMemoryToolIndexResp(rows=[])

    def expand(self, req: FromHarnessToMemoryToolExpandReq) -> FromHarnessToMemoryToolExpandResp:
        return FromHarnessToMemoryToolExpandResp(items=[], missing=list(req.ids))


class SelectorDouble:
    def select_expansion(
        self, req: FromHarnessToBrainToolSelectExpansionReq
    ) -> FromHarnessToBrainToolSelectExpansionResp:
        expanded = set(req.expanded)
        return FromHarnessToBrainToolSelectExpansionResp(
            choice=ExpansionChoice(
                expand=[entry.id for entry in req.catalog if entry.id not in expanded],
                reason="test fixed selector",
            )
        )


class _Memory(MemoryToolPortDouble):
    """只记在内存里的记忆库。"""

    def __init__(self, _snapshot_dir: Path | None = None) -> None:
        self.acts: list = []
        self.tasks: list = []
        self.episodes: list = []
        self.runs: list = []
        self.index_requests: list[FromHarnessToMemoryToolIndexReq] = []

    def recall(self, req: FromHarnessToMemoryToolRecallReq) -> FromHarnessToMemoryToolRecallResp:
        time.sleep(_MOCK_DELAY_SECONDS)
        assert req.query.strip()
        return FromHarnessToMemoryToolRecallResp()

    def memorize(
        self, req: FromHarnessToMemoryToolMemorizeReq
    ) -> FromHarnessToMemoryToolMemorizeResp:
        stored = []
        existing_records = []
        for record in req.records:
            identity_field = {"run": "run_id", "episode": "episode_id"}.get(record.kind)
            records_by_kind = {
                "act": self.acts,
                "task": self.tasks,
                "episode": self.episodes,
                "run": self.runs,
            }
            existing = None
            if identity_field is not None:
                existing = next(
                    (
                        item
                        for item in records_by_kind[record.kind]
                        if getattr(item, identity_field) == record.payload[identity_field]
                    ),
                    None,
                )
            if existing is not None:
                existing_records.append(
                    FromHarnessToMemoryToolMemorizedRecord(
                        kind=record.kind,
                        uuid=f"{record.kind}-{records_by_kind[record.kind].index(existing)}",
                    )
                )
                continue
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
        return FromHarnessToMemoryToolMemorizeResp(stored=stored, existing=existing_records)

    def index(self, req: FromHarnessToMemoryToolIndexReq) -> FromHarnessToMemoryToolIndexResp:
        self.index_requests.append(req)
        key, value = next(iter(req.scope.items()))
        kind_by_key = {
            "campaign_id": "run",
            "run_id": "episode",
            "episode_id": "task",
            "task_id": "act",
        }
        kind = kind_by_key[key]
        records = {
            "run": self.runs,
            "episode": self.episodes,
            "task": self.tasks,
            "act": self.acts,
        }[kind]
        rows = []
        for position, memory in enumerate(records):
            if str(getattr(memory, key, "")) != value:
                continue
            if kind == "run":
                stamp = {
                    "termination": memory.termination,
                    "episodes": memory.episodes,
                    "succeeded": memory.succeeded,
                }
            elif kind == "episode":
                stamp = {
                    "termination": memory.termination,
                    "steps": memory.steps,
                    "acts_used": memory.acts_used,
                }
            elif kind == "task":
                stamp = {
                    "termination": memory.termination,
                    "steps_used": memory.steps_used,
                    "total_acts": memory.total_acts,
                }
            else:
                stamp = {"step": memory.step}
            child_count = 0
            if kind in {"run", "episode"}:
                child_kind, parent_key = {
                    "run": ("episode", "run_id"),
                    "episode": ("task", "episode_id"),
                }[kind]
                identity = getattr(memory, f"{kind}_id")
                child_count = sum(
                    getattr(child, parent_key) == identity
                    for child in getattr(self, f"{child_kind}s")
                )
            rows.append(
                MemoryIndexRow(
                    id=f"{kind}-{position}",
                    kind=kind,
                    parent_id=str(
                        getattr(
                            memory,
                            {
                                "run": "campaign_id",
                                "episode": "run_id",
                                "task": "episode_id",
                                "act": "task_id",
                            }[kind],
                            "",
                        )
                    ),
                    run_id=getattr(memory, "run_id", ""),
                    episode_id=getattr(memory, "episode_id", ""),
                    task_id=getattr(memory, "task_id", ""),
                    campaign_id=getattr(memory, "campaign_id", ""),
                    episode_goal_id=getattr(memory, "episode_goal_id", ""),
                    task_goal_id=getattr(memory, "task_goal_id", ""),
                    goal=getattr(memory, "goal", getattr(memory, "run_goal", "")),
                    summary=getattr(memory, "summary", ""),
                    index=getattr(memory, "index", {"headline": "", "keys": [], "evidence": []}),
                    stamp=stamp,
                    child_count=child_count,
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


class FixtureMemlabTool(MemlabTool):
    """Use real conversion and expose submitted records to existing fixture assertions."""

    def __init__(self, memory: _Memory | None = None) -> None:
        self.remote = FakeMemlabMcpTool()
        self.submitted = memory
        super().__init__(self.remote)

    def ingest(self, req: FromHarnessToMemlabToolIngestReq) -> FromHarnessToMemlabToolIngestResp:
        result = super().ingest(req)
        if self.submitted is not None and not result.rejected:
            self.submitted.memorize(
                FromHarnessToMemoryToolMemorizeReq(
                    records=[
                        FromHarnessToMemoryToolMemorizeRecord(kind="act", payload=act.model_dump())
                        for act in req.acts
                    ]
                )
            )
        return result

    def units_note(
        self, req: FromHarnessToMemlabToolUnitsNoteReq
    ) -> FromHarnessToMemlabToolUnitsNoteResp:
        result = super().units_note(req)
        if self.submitted is not None:
            kind = {TaskMemory: "task", EpisodeMemory: "episode", RunMemory: "run"}[
                type(req.memory)
            ]
            self.submitted.memorize(
                FromHarnessToMemoryToolMemorizeReq(
                    records=[
                        FromHarnessToMemoryToolMemorizeRecord(
                            kind=kind, payload=req.memory.model_dump()
                        )
                    ]
                )
            )
        return result


def memory_node(
    memory: TaskMemory | EpisodeMemory | RunMemory,
    *,
    expanded: bool = False,
    children: list[MemoryTreeNode] | None = None,
) -> MemoryTreeNode:
    """Build a valid folded/expanded tree node from an existing test memory."""
    kind = {"task": "task", "episode": "episode", "run": "run"}[
        memory.__class__.__name__.replace("Memory", "").lower()
    ]
    identity = getattr(memory, f"{kind}_id")
    stamp = {
        "task": {
            "termination": memory.termination,
            "steps_used": getattr(memory, "steps_used", 0),
            "total_acts": getattr(memory, "total_acts", 0),
        },
        "episode": {
            "termination": memory.termination,
            "steps": getattr(memory, "steps", 0),
            "acts_used": getattr(memory, "acts_used", 0),
        },
        "run": {
            "termination": memory.termination,
            "episodes": getattr(memory, "episodes", 0),
            "succeeded": getattr(memory, "succeeded", 0),
        },
    }[kind]
    row = MemoryIndexRow(
        id=f"uuid-{kind}-{identity}",
        kind=kind,
        parent_id=str(
            getattr(
                memory,
                {"task": "episode_id", "episode": "run_id", "run": "campaign_id"}[kind],
                "",
            )
        ),
        campaign_id=getattr(memory, "campaign_id", ""),
        run_id=getattr(memory, "run_id", ""),
        episode_id=getattr(memory, "episode_id", ""),
        task_id=getattr(memory, "task_id", ""),
        episode_goal_id=getattr(memory, "episode_goal_id", ""),
        task_goal_id=getattr(memory, "task_goal_id", ""),
        goal=getattr(memory, "goal", getattr(memory, "run_goal", "")),
        summary=memory.summary,
        index=memory.index,
        stamp=stamp,
        child_count=len(children or []),
        has_detail=True,
        created_order=0,
    )
    normalized_children = [
        child.model_copy(update={"row": child.row.model_copy(update={"parent_id": row.id})})
        for child in children or []
    ]
    body = memory.model_copy(update={"first_frame": None, "last_frame": None}) if expanded else None
    return MemoryTreeNode(row=row, body=body, children=normalized_children)

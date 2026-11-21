"""recall / memorize 能力实现：分工的知识检索、目录展开与统一记忆口。

**一份实现，两模式共用**（MCP 化定案 2026-09-29）：进程内模式下 `MemoryTool`
直调这里；MCP 模式下 `mcp_servers/memory_server.py` 的 tool 调这里——分族分流、
知识检索、目录展开与 kind 判别落族的逻辑只有这一份，不存在"进程内一套、server 一套"。

**四类动作**：

- `recall(query, limit)`：knowledge 语义检索；
- `memorize(records)`：统一记忆口。records 按 `kind` 判别落族
  （act / task / episode / run），metadata 拼装与 step 单调前置校验。
- `index(scope)`：按一个层级 id 返回直接子级目录行；`expand(ids)` 按 uuid 返回完整条目。

**MemoryStorePort 的存储方法在本模块之后是内部接口**：能力面（recall/memorize/index/expand）
是对外契约，存储原语不再是跨层 Port。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from pokemon_agent.memory import (
    EmbeddingProviderPort,
    KnowledgeStorePort,
    LocalMemoryStore,
    RerankerProviderPort,
)
from pokemon_agent.memory.errors import MemoryRecordParseError
from pokemon_agent.memory.retrieval import RRF_K
from pokemon_agent.schemas.memory import (
    ActMemory,
    ActStamp,
    EpisodeMemory,
    EpisodeStamp,
    MemoryIndexRow,
    RunMemory,
    RunStamp,
    TaskMemory,
    TaskStamp,
)
from pokemon_agent.schemas.memory.datastore.task_memory import MemoryIndex

# kind（对外身份）→ store 子目录名
_KIND_DIRS: dict[str, str] = {
    "act": "step_memory",
    "task": "task_memory",
    "episode": "episode_memory",
    "run": "run_memory",
}


class MemoryWriteResult(list[dict[str, Any]]):
    """Stored rows with the idempotency matches reported separately."""

    def __init__(self, stored: list[dict[str, Any]], existing: list[dict[str, Any]]) -> None:
        super().__init__(stored)
        self.existing = existing


def _natural_key(value: str | None) -> tuple:
    """自然序排序键：数字段按数值、其余按字面（`r1-ep2` < `r1-ep10`）；None 排最后。"""
    if value is None:
        return (1,)
    parts = re.split(r"(\d+)", value)
    return (0, *((0, int(p), "") if p.isdigit() else (1, 0, p) for p in parts if p))


class MemoryCapability:
    """统一编排动态记忆读写与独立注入的静态知识检索。"""

    def __init__(
        self,
        embedding_provider: EmbeddingProviderPort,
        reranker_provider: RerankerProviderPort,
        memory_root: str | Path,
        *,
        knowledge_store: KnowledgeStorePort,
        rrf_k: int = RRF_K,
        fuse_multiplier: int,
        fuse_floor: int,
    ) -> None:
        self._root = Path(memory_root)
        self._knowledge_store = knowledge_store
        self._stores: dict[str, LocalMemoryStore] = {
            kind: LocalMemoryStore(
                embedding_provider,
                reranker_provider,
                dirname,
                self._root,
                rrf_k=rrf_k,
                fuse_multiplier=fuse_multiplier,
                fuse_floor=fuse_floor,
            )
            for kind, dirname in _KIND_DIRS.items()
        }
        self._step_max: dict[tuple[str, str], int] = {}

    def run_exists(self, run_id: str) -> bool:
        """Return whether any persisted run-owned memory kind has this run id."""
        assert run_id, "run_exists() needs a non-empty run_id"
        for kind in ("act", "task", "episode", "run"):
            store = self._store(kind)
            store.refresh_changed()
            if store.filter({"run_id": run_id}):
                return True
        return False

    def index(self, scope: dict[str, str]) -> list[dict[str, Any]]:
        """Return direct children selected by one hierarchy key.

        Scope must contain exactly one supported non-empty key; violations raise
        AssertionError. Invalid persisted rows raise `MemoryRecordParseError` with kind and UUID.
        """
        allowed = {"campaign_id", "run_id", "episode_id", "task_id"}
        assert len(scope) == 1, "index scope must contain exactly one key"
        key, value = next(iter(scope.items()))
        assert key in allowed, f"unsupported index scope: {key!r}"
        assert value, "index scope value must be non-empty"
        kind_by_key = {
            "campaign_id": "run",
            "run_id": "episode",
            "episode_id": "task",
            "task_id": "act",
        }
        kind = kind_by_key[key]
        store = self._store(kind)
        store.refresh_changed()
        rows: list[tuple[tuple, str, dict[str, Any], str]] = []
        for uuid_ in store.filter({key: value}):
            indexed = store.get_metadata(uuid_) if kind == "act" else None
            if indexed is not None and indexed.verified:
                try:
                    metadata = indexed.values
                    step = int(metadata["step"])
                    row = MemoryIndexRow(
                        id=uuid_,
                        kind="act",
                        parent_id=metadata["task_id"],
                        run_id=metadata["run_id"],
                        episode_id=metadata["episode_id"],
                        task_id=metadata["task_id"],
                        task_goal_id=metadata["task_goal_id"],
                        index=MemoryIndex(),
                        stamp=ActStamp(step=step),
                        child_count=0,
                        has_detail=True,
                        created_order=0,
                    )
                except (KeyError, TypeError, ValueError, ValidationError) as exc:
                    raise MemoryRecordParseError(kind, uuid_, str(exc)) from exc
                rows.append(((step,), uuid_, row.model_dump(), ""))
                continue
            try:
                record = store.get(uuid_)
            except (json.JSONDecodeError, UnicodeDecodeError, TypeError, AssertionError) as exc:
                raise MemoryRecordParseError(kind, uuid_, str(exc)) from exc
            if record is None:
                continue
            _meta, payload, text = record
            try:
                if kind == "run":
                    memory = RunMemory(**payload, markdown=text)
                    row = MemoryIndexRow(
                        id=uuid_,
                        kind=kind,
                        parent_id=memory.campaign_id,
                        campaign_id=memory.campaign_id,
                        run_id=memory.run_id,
                        goal=memory.run_goal,
                        summary=memory.summary,
                        index=memory.index,
                        stamp=RunStamp(
                            termination=memory.termination,
                            episodes=memory.episodes,
                            succeeded=memory.succeeded,
                        ),
                        child_count=self._child_count("run", memory.run_id, run_id=memory.run_id),
                        has_detail=bool(memory.markdown.strip()),
                        created_order=0,
                    )
                    order = (_natural_key(memory.run_id),)
                elif kind == "episode":
                    memory = EpisodeMemory(**payload, markdown=text)
                    row = MemoryIndexRow(
                        id=uuid_,
                        kind=kind,
                        parent_id=memory.run_id,
                        run_id=memory.run_id,
                        episode_id=memory.episode_id,
                        episode_goal_id=memory.episode_goal_id,
                        goal=memory.goal,
                        summary=memory.summary,
                        index=memory.index,
                        stamp=EpisodeStamp(
                            termination=memory.termination,
                            steps=memory.steps,
                            acts_used=memory.acts_used,
                        ),
                        child_count=self._child_count(
                            "episode", memory.episode_id, run_id=memory.run_id
                        ),
                        has_detail=bool(memory.markdown.strip()),
                        created_order=0,
                    )
                    order = (_natural_key(memory.run_id), _natural_key(memory.episode_id))
                elif kind == "task":
                    memory = TaskMemory.model_validate(payload)
                    row = MemoryIndexRow(
                        id=uuid_,
                        kind=kind,
                        parent_id=memory.episode_id,
                        run_id=memory.run_id,
                        episode_id=memory.episode_id,
                        task_id=memory.task_id,
                        task_goal_id=memory.task_goal_id,
                        goal=memory.goal,
                        summary=memory.summary,
                        index=memory.index,
                        stamp=TaskStamp(
                            termination=memory.termination,
                            steps_used=memory.steps_used,
                            total_acts=memory.total_acts,
                        ),
                        child_count=0,
                        has_detail=bool(memory.summary.strip()),
                        created_order=0,
                    )
                    order = (memory.total_acts,)
                else:
                    memory = ActMemory.model_validate(payload)
                    expected = {
                        "run_id": memory.run_id,
                        "episode_id": memory.episode_id,
                        "task_id": memory.task_id,
                        "task_goal_id": memory.task_goal_id,
                        "step": str(memory.step),
                    }
                    if indexed is not None and all(
                        indexed.values.get(field) == value for field, value in expected.items()
                    ):
                        store.mark_verified(uuid_)
                    row = MemoryIndexRow(
                        id=uuid_,
                        kind=kind,
                        parent_id=memory.task_id,
                        run_id=memory.run_id,
                        episode_id=memory.episode_id,
                        task_id=memory.task_id,
                        task_goal_id=memory.task_goal_id,
                        index=MemoryIndex(),
                        stamp=ActStamp(step=memory.step),
                        child_count=0,
                        has_detail=True,
                        created_order=0,
                    )
                    order = (memory.step,)
            except ValidationError as exc:
                raise MemoryRecordParseError(kind, uuid_, str(exc)) from exc
            rows.append((order, uuid_, row.model_dump(), text))
        rows.sort(key=lambda item: item[0])
        return [
            dict(row, created_order=position)
            for position, (_order, _uuid, row, _text) in enumerate(rows)
        ]

    def expand(self, ids: list[str]) -> tuple[list[dict[str, Any]], list[str]]:
        """Expand UUIDs in request order into complete recall-shaped records.

        UUIDs absent from the dynamic stores and static knowledge are returned in
        `missing`; found records are complete and are not truncated.
        """
        items: list[dict[str, Any]] = []
        missing: list[str] = []
        refreshed: set[str] = set()
        for requested_id in ids:
            found = None
            for kind in ("act", "task", "episode", "run"):
                store = self._store(kind)
                if kind not in refreshed:
                    store.refresh_changed()
                    refreshed.add(kind)
                got = store.get(requested_id)
                if got is not None:
                    _metadata, payload, text = got
                    found = (kind, payload, text)
                    break
            if found is None:
                knowledge = self._knowledge_item(requested_id, None) if requested_id else None
                if knowledge is None:
                    missing.append(requested_id)
                else:
                    items.append(knowledge)
                continue
            kind, payload, text = found
            if kind == "act":
                content = str(payload.get("action", ""))
            elif kind == "task":
                content = TaskMemory.model_validate(payload).summary
            else:
                content = text
            items.append(
                {
                    "kind": kind,
                    "uuid": requested_id,
                    "score": None,
                    "content": content,
                    "payload": payload,
                }
            )
        return items, missing

    # ---- 内部：store 便捷访问与单调校验 ----

    @property
    def root(self) -> Path:
        """记忆库落盘根——健康检查要报它：一眼确认"连的是不是我以为的那个库"。"""
        return self._root

    def _store(self, kind: str) -> LocalMemoryStore:
        return self._stores[kind]

    def _child_count(self, kind: str, identity: str, *, run_id: str) -> int:
        """Count stored direct children instead of trusting derived pointers."""
        child_kind, parent_key = {"run": ("episode", "run_id"), "episode": ("task", "episode_id")}[
            kind
        ]
        store = self._store(child_kind)
        store.refresh_changed()
        return len(store.filter({"run_id": run_id, parent_key: identity}))

    def _check_step_monotonic(
        self,
        run_id: str,
        episode_id: str,
        step: int,
        max_cache: dict[tuple[str, str], int],
        kind: str,
    ) -> None:
        """append 单调前置：step ≥ 该局已有最大 step。缓存 miss 从索引现查填满。"""
        identity = (run_id, episode_id)
        if identity not in max_cache:
            store = self._store(kind)
            existing = [
                int(payload.get("step", 0))
                for _u, _m, payload, _t in store.get_many(
                    store.filter({"run_id": run_id, "episode_id": episode_id})
                )
            ]
            max_cache[identity] = max(existing, default=0)
        assert step >= max_cache[identity], (
            f"memorize got a stale record: run {run_id} episode {episode_id} "
            f"step {step} < max {max_cache[identity]}"
        )

    def _advance_step_cache(
        self,
        run_id: str,
        episode_id: str,
        step: int,
        max_cache: dict[tuple[str, str], int],
    ) -> None:
        """put 成功后推进该局的 max 缓存——同实例后续写入的单调检查以它为准。

        调用时机在 put 之后：put 抛异常时缓存不推进（盘上没多出记录，缓存也不该动）。
        此时完整路径必然已在缓存中（前面的 `_check_step_monotonic` 已填充）。
        """
        identity = (run_id, episode_id)
        max_cache[identity] = max(max_cache[identity], step)

    # ---- recall：knowledge 语义检索 ----

    def recall(
        self,
        query: str,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """只对 knowledge 做语义检索，返回 items：`[{kind, uuid, score, content, payload}]`。

        query 必须非空；limit 为 None 时不截断，给定正整数时限制返回数量。
        """
        assert query.strip(), "knowledge recall requires a non-empty query"
        assert limit is None or limit > 0, "limit must be positive or None"
        retrieval_limit = 10**6 if limit is None else limit
        return self._recall_knowledge(query, retrieval_limit)

    def _recall_knowledge(self, query: str, limit: int) -> list[dict[str, Any]]:
        """按知识后端的顺序和分数返回仍有 Markdown 源文件的命中。"""
        items: list[dict[str, Any]] = []
        for hit in self._knowledge_store.search(query, limit):
            item = self._knowledge_item(hit.uuid, hit.score)
            if item is not None:
                items.append(item)
        return items

    def _knowledge_item(self, uuid_: str, score: float | None) -> dict[str, Any] | None:
        """把静态知识来源转成 recall / expand 共用的返回形状。"""
        source = self._knowledge_store.get(uuid_)
        if source is None:
            return None
        return {
            "kind": "knowledge",
            "uuid": uuid_,
            "score": score,
            "content": source.text,
            "payload": {"source": source.metadata.get("source", ""), "text": source.text},
        }

    # ---- memorize：按 kind 判别落族 ----

    def memorize(self, records: list[dict[str, Any]]) -> MemoryWriteResult:
        """统一记忆口。每条 record：`{"kind": ..., "payload": {...}}`。

        按 kind 分发落族（metadata 拼装等规则随迁自原 MemoryTool）；
        返回 `stored`：真落库条目的摘要（kind + uuid），被判重跳过的不在其中。
        """
        stored: list[dict[str, Any]] = []
        existing: list[dict[str, Any]] = []
        for record in records:
            kind = record.get("kind")
            payload = record.get("payload")
            if kind not in _KIND_DIRS:
                raise ValueError(f"memorize got unsupported kind: {kind!r}")
            assert payload is not None, "memorize record needs a payload"
            if kind in {"run", "episode", "task"}:
                schema = {"run": RunMemory, "episode": EpisodeMemory, "task": TaskMemory}[kind]
                memory = schema(**payload)
                if kind == "run":
                    conditions = {"run_id": memory.run_id}
                elif kind == "episode":
                    conditions = {"run_id": memory.run_id, "episode_id": memory.episode_id}
                else:
                    conditions = {
                        "run_id": memory.run_id,
                        "episode_id": memory.episode_id,
                        "task_id": memory.task_id,
                    }
                store = self._store(kind)
                store.refresh_changed()
                prior = store.get_many(store.filter(conditions))
                if prior:
                    existing.append({"kind": kind, "uuid": prior[0][0]})
                    continue
            if kind == "act":
                uuid_ = self._memorize_act(payload)
            elif kind == "task":
                uuid_ = self._memorize_task(payload)
            elif kind == "episode":
                uuid_ = self._memorize_episode(payload)
            elif kind == "run":
                uuid_ = self._memorize_run(payload)
            if uuid_:
                stored.append({"kind": kind, "uuid": uuid_})
        return MemoryWriteResult(stored, existing)

    def _memorize_act(self, payload: dict[str, Any]) -> str:
        """落一条 act 记忆（原 store_act_memory：metadata 拼装 + step 单调）。"""
        entry = ActMemory.model_validate(payload)
        self._check_step_monotonic(
            entry.run_id, entry.episode_id, entry.step, self._step_max, "act"
        )
        map_id = entry.before.place.map_id if entry.before.place is not None else ""
        uuid_ = self._store("act").put(
            metadata={
                "run_id": entry.run_id,
                "episode_id": entry.episode_id,
                "task_id": entry.task_id,
                "task_goal_id": entry.task_goal_id,
                "step": str(entry.step),
                "map_id": str(map_id),
            },
            payload=entry.model_dump(),
            text="",
        )
        self._advance_step_cache(entry.run_id, entry.episode_id, entry.step, self._step_max)
        self._store("act").mark_verified(uuid_)
        return uuid_

    def _memorize_task(self, payload: dict[str, Any]) -> str:
        """落一条 task 记忆（metadata 只收等值坐标；text = summary）。"""
        memory = TaskMemory.model_validate(payload)
        return self._store("task").put(
            metadata={
                "run_id": memory.run_id,
                "episode_id": memory.episode_id,
                "task_id": memory.task_id,
                "task_goal_id": memory.task_goal_id,
                "summary_source": memory.summary_source,
            },
            payload=memory.model_dump(),
            text=memory.summary,
        )

    def _memorize_episode(self, payload: dict[str, Any]) -> str:
        """落一条跨局摘要（markdown/summary 自洽校验）。"""
        memory = EpisodeMemory(**payload)
        assert memory.episode_id, "episode memorize needs a non-empty episode_id"
        assert bool(memory.markdown.strip()) == bool(memory.summary.strip()), (
            "正文要么整条完整、要么整条为空——markdown 与 summary 必须同真同假"
        )
        store = self._store("episode")
        return store.put(
            metadata={
                "run_id": memory.run_id,
                "episode_id": memory.episode_id,
                "run_goal": memory.run_goal,
                "episode_goal_id": memory.episode_goal_id,
                "success": str(memory.success),
                "quality_score": f"{memory.quality_score:.2f}",
                "summary_source": memory.summary_source,
                "scene": "|".join(memory.applicable_scenes),
            },
            payload=memory.model_dump(exclude={"markdown"}),
            text=memory.markdown,
        )

    def _memorize_run(self, payload: dict[str, Any]) -> str:
        """落一条 run 记忆；调用方保证 run_id 非空、markdown 与 summary 同真同假。"""
        memory = RunMemory(**payload)
        assert memory.run_id, "run memorize needs a non-empty run_id"
        assert bool(memory.markdown.strip()) == bool(memory.summary.strip()), (
            "正文要么整条完整、要么整条为空——markdown 与 summary 必须同真同假"
        )
        return self._store("run").put(
            metadata={
                "run_id": memory.run_id,
                "campaign_id": memory.campaign_id,
                "run_goal": memory.run_goal,
                "summary_source": memory.summary_source,
            },
            payload=memory.model_dump(exclude={"markdown"}),
            text=memory.markdown,
        )

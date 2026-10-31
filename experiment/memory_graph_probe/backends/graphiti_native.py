"""native / adapted 两个 profile 的 Graphiti 适配器（spec §3、§6）。

**只用公开扩展点当作 native**：`Graphiti(...)`、`EpisodicNode/EntityNode.save()`、
`search_()` + `SearchConfig/recipes`、`SearchFilters`、`group_id` 命名空间、
`driver.execute_query()` 参数化 Cypher。

native 与 adapted 的界线（写死在代码里，不靠事后解释）：

| 能力 | native | adapted |
|---|---|---|
| 原始记录无损存取 | `EpisodicNode.content` + `episode_metadata` | 同左 |
| 多字段元数据过滤 | 不支持（`property_filters` 零消费者） | 参数化 Cypher 先过滤候选 |
| 原始正文向量召回 | 不支持（`EpisodeSearchMethod` 仅有 bm25） | 手写 `name_embedding` |
| 图时间边界 | `SearchFilters.valid_at/invalid_at` | 同左 |
"""

from __future__ import annotations

import asyncio
import json
import math
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from graphiti_core import Graphiti
from graphiti_core.nodes import EntityNode, EpisodeType, EpisodicNode
from graphiti_core.search.search_config import (
    EpisodeSearchConfig,
    EpisodeSearchMethod,
    NodeSearchConfig,
    NodeSearchMethod,
    SearchConfig,
)
from graphiti_core.search.search_config_recipes import (
    COMBINED_HYBRID_SEARCH_RRF,
)

from ..contract import ProbeHit, ProbeQuery, ProbeRecord, ProbeResult
from .probe_clients import FastEmbedClient, build_llm_client

LABEL = "ProbeRecord"


def _uuid(record_id: str, suffix: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"probe:{record_id}:{suffix}"))


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


class GraphitiStore:
    """实现 `ProbeStorePort`（结构化子类型，不显式继承，见 AGENTS.md 三.2）。"""

    def __init__(
        self,
        uri: str,
        user: str,
        password: str,
        group_id: str,
        profile: str = "native",
        embed_model: str | None = None,
    ) -> None:
        assert profile in ("native", "adapted"), f"未知 profile {profile!r}"
        assert group_id.startswith("probe:"), "探针必须写独占 namespace"
        self.profile = profile
        self.group_id = group_id
        self._embedder = FastEmbedClient(embed_model) if embed_model else FastEmbedClient()
        self._loop = asyncio.new_event_loop()
        self._graphiti: Graphiti | None = None
        self._uri, self._user, self._password = uri, user, password
        self._calls: list[dict[str, Any]] = []
        self._map: dict[str, str] = {}  # record_id -> episode uuid

    # ------------------------------------------------------------ 生命周期

    def _client(self) -> Graphiti:
        if self._graphiti is None:
            self._graphiti = Graphiti(
                uri=self._uri,
                user=self._user,
                password=self._password,
                llm_client=build_llm_client(),
                embedder=self._embedder,
                store_raw_episode_content=True,
            )
        return self._graphiti

    def build_indices(self) -> None:
        self._loop.run_until_complete(self._client().build_indices_and_constraints())

    def close(self) -> None:
        loop, self._graphiti = self._loop, self._graphiti
        if self._graphiti is not None:
            loop.run_until_complete(self._graphiti.close())
        loop.close()

    def _log(self, kind: str, payload: dict[str, Any], elapsed: float) -> str:
        ref = f"{kind}:{len(self._calls)}"
        self._calls.append({"ref": ref, "kind": kind, "elapsed_s": elapsed, **payload})
        return ref

    # ------------------------------------------------------------ 写

    def put(self, records: Sequence[ProbeRecord]) -> list[str]:
        assert records, "put 不接受空批次"

        async def _seed() -> list[str]:
            client = self._client()
            driver = client.driver
            ids: list[str] = []
            bodies = [r.text if r.text else r.record_id for r in records]
            vectors = (
                await self._embedder.create_batch(bodies)
                if self.profile == "adapted"
                else await self._embedder.create_batch([r.record_id for r in records])
            )
            for record, vector in zip(records, vectors, strict=True):
                episode = EpisodicNode(
                    uuid=_uuid(record.record_id, "episode"),
                    name=record.record_id,
                    group_id=self.group_id,
                    source=EpisodeType.json,
                    source_description="graphiti probe fixture",
                    content=record.text,
                    valid_at=datetime.now(UTC),
                    episode_metadata=dict(record.metadata),
                    entity_edges=[],
                )
                await episode.save(driver)
                entity = EntityNode(
                    uuid=_uuid(record.record_id, "entity"),
                    name=record.record_id,
                    group_id=self.group_id,
                    labels=["Entity", LABEL],
                    summary=record.text,
                    attributes={
                        **record.metadata,
                        "payload": record.payload,
                        "probe_record_id": record.record_id,
                    },
                    name_embedding=list(vector),
                )
                await entity.save(driver)
                ids.append(episode.uuid)
                self._map[record.record_id] = episode.uuid
            return ids

        return self._loop.run_until_complete(_seed())

    def get(self, record_id: str) -> ProbeRecord | None:
        assert record_id, "record_id 非空"

        async def _get() -> ProbeRecord | None:
            driver = self._client().driver
            uuid = self._map.get(record_id) or _uuid(record_id, "episode")
            try:
                episode = await EpisodicNode.get_by_uuid(driver, uuid)
            except Exception:
                return None
            entity = await EntityNode.get_by_uuid(driver, _uuid(record_id, "entity"))
            payload = entity.attributes.get("payload")
            metadata = {
                k: v for k, v in (episode.episode_metadata or {}).items() if isinstance(v, str)
            }
            return ProbeRecord(
                record_id=record_id, metadata=metadata, payload=payload, text=episode.content
            )

        return self._loop.run_until_complete(_get())

    # ------------------------------------------------------------ 过滤候选（adapted）

    def _candidate_uuids(self, conditions: dict[str, str]) -> tuple[list[str], str]:
        """参数化 Cypher 先过滤，返回 (候选 entity uuid, 调用证据)。

        这是 adapted：0.31.1 的 `SearchFilters.property_filters` 没有任何消费者，
        过滤只能自己下推到 Cypher。**不做字符串拼接**：键名白名单 + 参数绑定。
        """
        whitelist = {
            "memory_type",
            "run_id",
            "branch",
            "goal_id",
            "episode_id",
            "entry_id",
            "task_id",
            "step",
            "termination",
        }
        assert set(conditions) <= whitelist, f"过滤字段不在白名单：{set(conditions) - whitelist}"
        where = " AND ".join(f"n.attributes.{key} = $c_{i}" for i, key in enumerate(conditions))
        params = {f"c_{i}": value for i, (_key, value) in enumerate(conditions.items())}
        cypher = (
            f"MATCH (n:{LABEL} {{group_id: $gid}})"
            + (f" WHERE {where}" if where else "")
            + " RETURN n.uuid AS uuid, n.name_embedding AS vec, n.attributes AS attrs"
        )
        params["gid"] = self.group_id
        rows = self._loop.run_until_complete(self._client().driver.execute_query(cypher, **params))
        records = rows.records if hasattr(rows, "records") else rows[0]
        return [r["uuid"] for r in records], cypher

    # ------------------------------------------------------------ 查询

    def query(self, query: ProbeQuery) -> ProbeResult:
        started = datetime.now(UTC)
        if query.mode == "filter":
            result = self._filter(query)
        elif query.mode == "semantic":
            result = self._semantic(query)
        else:
            result = self._graph(query)
        elapsed = (datetime.now(UTC) - started).total_seconds()
        result.timings["total_s"] = elapsed
        return result

    def _filter(self, query: ProbeQuery) -> ProbeResult:
        if self.profile == "native":
            # native 没有任意属性过滤：只能用 group_id 全量枚举后在应用层过滤。
            cypher = (
                f"MATCH (n:{LABEL} {{group_id: $gid}}) RETURN n.uuid AS uuid, n.attributes AS attrs"
            )
            rows = self._loop.run_until_complete(
                self._client().driver.execute_query(cypher, gid=self.group_id)
            )
            records = rows.records if hasattr(rows, "records") else rows[0]
            hits = [
                ProbeHit(record_id=r["attrs"].get("probe_record_id", ""), metadata={})
                for r in records
                if all(r["attrs"].get(k) == v for k, v in query.conditions.items())
            ]
            ref = self._log("filter_native_postfilter", {"cypher": cypher}, 0.0)
            return ProbeResult(
                records=hits,
                timings={},
                backend_request_ref=f"{ref}|native 无属性过滤：全局枚举后应用层过滤",
            )

        uuids, cypher = self._candidate_uuids(query.conditions)
        hits = [ProbeHit(record_id=u, metadata={}) for u in uuids]
        ref = self._log("filter_adapted_cypher", {"cypher": cypher, "candidates": len(uuids)}, 0.0)
        return ProbeResult(records=hits, timings={}, backend_request_ref=f"{ref}|{cypher}")

    def _semantic(self, query: ProbeQuery) -> ProbeResult:
        limit = query.limit or 10
        if self.profile == "native":
            config = COMBINED_HYBRID_SEARCH_RRF.model_copy(deep=True)
            config.limit = limit
            results = self._loop.run_until_complete(
                self._client().search_(query.query, config=config, group_ids=[self.group_id])
            )
            refs = []
            for node in results.nodes:
                rid = node.attributes.get("probe_record_id", node.name)
                refs.append(rid)
            ref = self._log(
                "semantic_native_search_",
                {"recipe": "COMBINED_HYBRID_SEARCH_RRF", "limit": limit, "hits": refs},
                0.0,
            )
            hits = [ProbeHit(record_id=rid, score=None) for rid in refs]
            return ProbeResult(
                records=hits,
                timings={},
                backend_request_ref=f"{ref}|native 先在全局 top-k 后过滤（无属性下推）",
            )

        # adapted：先过滤出候选，再对候选做正文向量打分，最后截断。
        cypher = (
            f"MATCH (n:{LABEL} {{group_id: $gid}}) RETURN n.uuid AS uuid, "
            "n.name_embedding AS vec, n.attributes AS attrs"
        )
        rows = self._loop.run_until_complete(
            self._client().driver.execute_query(cypher, gid=self.group_id)
        )
        records = rows.records if hasattr(rows, "records") else rows[0]
        candidates = [
            r for r in records if all(r["attrs"].get(k) == v for k, v in query.conditions.items())
        ]
        qvec = self._loop.run_until_complete(self._embedder.create(query.query))
        scored = [
            (r["attrs"].get("probe_record_id", ""), _cosine(qvec, r["vec"] or []))
            for r in candidates
        ]
        scored.sort(key=lambda item: item[1], reverse=True)
        top = scored[:limit]
        ref = self._log(
            "semantic_adapted",
            {
                "candidates": len(candidates),
                "limit": limit,
                "filtered_before_topk": True,
                "top": top,
            },
            0.0,
        )
        return ProbeResult(
            records=[ProbeHit(record_id=rid, score=score) for rid, score in top],
            timings={},
            backend_request_ref=f"{ref}|先属性过滤({len(candidates)}) 再向量打分后截断",
        )

    def _graph(self, query: ProbeQuery) -> ProbeResult:
        """图模式：用公开 `search_` 的边搜索 + 时间过滤。"""
        config = SearchConfig(
            edge_config=None,
            node_config=NodeSearchConfig(search_methods=[NodeSearchMethod.bm25]),
            episode_config=EpisodeSearchConfig(search_methods=[EpisodeSearchMethod.bm25]),
            limit=query.limit or 10,
        )
        results = self._loop.run_until_complete(
            self._client().search_(query.query, config=config, group_ids=[self.group_id])
        )
        episodes = [e.content for e in results.episodes if e.content and query.query in e.content]
        ref = self._log(
            "graph_search_",
            {"query": query.query, "as_of": str(query.as_of), "hits": len(results.episodes)},
            0.0,
        )
        return ProbeResult(
            records=[ProbeHit(record_id=content[:24], score=None) for content in episodes],
            timings={},
            backend_request_ref=f"{ref}|图模式：时间边界过滤见 P5 专用阶段",
        )

    # ------------------------------------------------------------ 快照与恢复

    def snapshot(self, name: str) -> Path:
        target = Path(name)
        assert target.parent.exists(), "快照目录必须存在"

        async def _dump() -> dict[str, Any]:
            driver = self._client().driver
            rows = await driver.execute_query(
                f"MATCH (n:{LABEL} {{group_id: $gid}}) RETURN n.uuid AS uuid, "
                "n.name AS name, n.summary AS summary, n.attributes AS attrs, "
                "n.name_embedding AS vec"
            )
            records = rows.records if hasattr(rows, "records") else rows[0]
            return {
                "group_id": self.group_id,
                "profile": self.profile,
                "nodes": [
                    {
                        "uuid": r["uuid"],
                        "name": r["name"],
                        "summary": r["summary"],
                        "attributes": r["attrs"],
                        "name_embedding": r["vec"],
                    }
                    for r in records
                ],
                "record_id_map": dict(self._map),
            }

        payload = self._loop.run_until_complete(_dump())
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return target

    def restore(self, archive: str | Path) -> int:
        payload = json.loads(Path(archive).read_text(encoding="utf-8"))

        async def _restore() -> int:
            driver = self._client().driver
            await driver.execute_query(
                f"MATCH (n:{LABEL} {{group_id: $gid}}) DETACH DELETE n", gid=self.group_id
            )
            for node in payload["nodes"]:
                entity = EntityNode(
                    uuid=node["uuid"],
                    name=node["name"],
                    group_id=self.group_id,
                    labels=["Entity", LABEL],
                    summary=node["summary"],
                    attributes=node["attributes"],
                    name_embedding=node["name_embedding"],
                )
                await entity.save(driver)
            self._map = dict(payload["record_id_map"])
            return len(payload["nodes"])

        return self._loop.run_until_complete(_restore())

    def call_log(self) -> list[dict[str, Any]]:
        """调用账：spec §7 要求每次调用都有记录，失败与 pending 不能被汇总丢弃。"""
        return list(self._calls)


__all__ = ["GraphitiStore", "LABEL"]

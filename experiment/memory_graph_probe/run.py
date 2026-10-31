"""探针 CLI：`preflight`（不需要数据库）与 `run`（需要图数据库）。

产物目录固定为 `eval_results/memory_graph_probe/<batch>/<profile>/`（已在 .gitignore 内）。
阶段失败记为 `blocked` / `failed`，不靠改 fixture 或阈值补救（spec §7）。
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata as md
import json
import platform
import sys
from datetime import UTC, datetime
from pathlib import Path

from .backends.graphiti_native import GraphitiStore
from .backends.probe_clients import DEFAULT_EMBED_MODEL
from .contract import ProbeRecord
from .fixtures import build_records
from .oracle import (
    Expectation,
    filter_oracle,
    filter_queries,
    graph_queries,
    semantic_queries,
)

GRAPHITI_VERSION = "0.31.1"
GRAPHITI_COMMIT = "5961293865a57844fe13d4eb061deb3501971fb2"
GRAPHITI_WHEEL_SHA256 = "fc0292df207c1c8a680bb27d036f54bc8f397ae4985453ec19eeca98d588f076"
NEO4J_IMAGE = "neo4j:5.26.32"

DOCS = {
    "searching": "https://help.getzep.com/graphiti/working-with-data/searching",
    "custom_types": "https://help.getzep.com/graphiti/core-concepts/custom-entity-and-edge-types/",
    "namespaces": "https://help.getzep.com/graphiti/core-concepts/graph-namespacing",
    "crud": "https://help.getzep.com/graphiti/working-with-data/crud-operations",
    "oss_filters": (
        "https://github.com/getzep/graphiti/blob/main/graphiti_core/search/search_filters.py"
    ),
    "neo4j_ops": (
        "https://github.com/getzep/graphiti/blob/main/graphiti_core/driver/neo4j/"
        "operations/search_ops.py"
    ),
    "mcp": "https://github.com/getzep/graphiti/blob/main/mcp_server/README.md",
    "zep_platform": "https://help.getzep.com/searching-the-graph",
}


# ---------------------------------------------------------------- 指纹


def fingerprint(value: object) -> str:
    """规范化 JSON/UTF-8 指纹（spec §5：不接受返回摘要代替原文）。"""
    blob = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- P0 preflight


def _count_consumers(package_root: Path, needle: str) -> int:
    """统计某个符号在包内被多少处**消费**（排除自身定义文件）。"""
    hits = 0
    for path in package_root.rglob("*.py"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        if needle in text and "search_filters.py" not in path.name:
            hits += text.count(needle)
    return hits


def capabilities(package_root: Path) -> dict[str, object]:
    """capability 表：真实函数签名 + 已知限制，缺能力记 unsupported（spec §6 P0）。"""
    import graphiti_core
    from graphiti_core import Graphiti
    from graphiti_core.search.search_config import EpisodeSearchMethod
    from graphiti_core.search.search_filters import SearchFilters

    property_filter_consumers = _count_consumers(package_root, "property_filters")
    return {
        "graphiti_core": GRAPHITI_VERSION,
        "installed_path": str(package_root),
        "public_write": {
            "Graphiti.add_episode": str(_sig(Graphiti.add_episode)),
            "Graphiti.add_triplet": str(_sig(Graphiti.add_triplet)),
            "Graphiti.build_indices_and_constraints": str(
                _sig(Graphiti.build_indices_and_constraints)
            ),
            "EpisodicNode.save": "async save(driver)",
            "EntityNode.save": "async save(driver)",
        },
        "public_read": {
            "Graphiti.search_": str(_sig(Graphiti.search_)),
            "Graphiti.retrieve_episodes": str(_sig(Graphiti.retrieve_episodes)),
            "EntityNode.get_by_uuid": "async classmethod get_by_uuid(driver, uuid)",
            "EntityNode.get_by_group_ids": "async classmethod get_by_group_ids(driver, group_ids)",
        },
        "search_filters_fields": sorted(SearchFilters.model_fields),
        "property_filters_consumers": property_filter_consumers,
        "episode_search_methods": [m.value for m in EpisodeSearchMethod],
        "multi_field_metadata_filter": (
            "unsupported"
            if property_filter_consumers == 0
            else f"declared({property_filter_consumers} consumers)"
        ),
        "episode_vector_search": (
            "unsupported" if [m.value for m in EpisodeSearchMethod] == ["bm25"] else "present"
        ),
        "notes": [
            "SearchFilters.property_filters 在 0.31.1 中除自身定义外零消费者 —— 声明不等于接线。",
            "EpisodeSearchMethod 只有 bm25：原始 episode 正文没有向量召回路径。",
            "EntityNode.name_embedding 的字段说明是 'embedding of the name'（不是正文）。",
            "group_id 命名空间是 native 的范围隔离手段（Graphiti.search_ 的 group_ids 参数）。",
        ],
        "module_version": getattr(graphiti_core, "__version__", "unknown"),
    }


def _sig(func: object) -> object:
    import inspect

    try:
        return inspect.signature(func)  # type: ignore[arg-type]
    except (TypeError, ValueError):  # pragma: no cover - 防御
        return "n/a"


def manifest(profile: str, batch: str) -> dict[str, object]:
    versions = {
        name: md.version(name)
        for name in (
            "graphiti-core",
            "neo4j",
            "pydantic",
            "openai",
            "fastembed",
            "numpy",
            "onnxruntime",
        )
    }
    return {
        "batch": batch,
        "profile": profile,
        "created_at": datetime.now(UTC).isoformat(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "graphiti": {
            "version": GRAPHITI_VERSION,
            "commit": GRAPHITI_COMMIT,
            "wheel_sha256": GRAPHITI_WHEEL_SHA256,
        },
        "backend": {"image": NEO4J_IMAGE, "status": "see stage_results.json"},
        "packages": versions,
        "embedder": {"model": DEFAULT_EMBED_MODEL, "runtime": "fastembed"},
        "llm": {
            "provider": "none (deterministic stages) ",
            "note": "真实抽取阶段另行记录；DeepSeek 网关 402 时记 blocked",
        },
        "docs": DOCS,
        "docs_checked_on": "2026-10-20",
    }


# ---------------------------------------------------------------- 阶段


def _out_dir(batch: str, profile: str) -> Path:
    path = Path("eval_results/memory_graph_probe") / batch / profile
    path.mkdir(parents=True, exist_ok=True)
    return path


def stage_preflight(batch: str, profile: str) -> dict[str, object]:
    import graphiti_core

    root = Path(graphiti_core.__file__).parent
    out = _out_dir(batch, profile)
    caps = capabilities(root)
    man = manifest(profile, batch)
    (out / "capabilities.json").write_text(
        json.dumps(caps, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out / "manifest.json").write_text(
        json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return {"stage": "preflight", "status": "ok", "capabilities": caps, "manifest": man}


def stage_seed(store: GraphitiStore, batch: str, profile: str) -> dict[str, object]:
    records = build_records()
    store.build_indices()
    store.put(records)
    out = _out_dir(batch, profile)
    (out / "fixtures.jsonl").write_text(
        "\n".join(json.dumps(r.model_dump(), ensure_ascii=False) for r in records),
        encoding="utf-8",
    )
    (out / "record_id_map.json").write_text(
        json.dumps(
            {
                r.record_id: fingerprint(
                    {"metadata": r.metadata, "payload": r.payload, "text": r.text}
                )
                for r in records
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return {"stage": "seed", "status": "ok", "count": len(records)}


def stage_p1(
    store: GraphitiStore, records: list[ProbeRecord], batch: str, profile: str
) -> dict[str, object]:
    """无损写入与读取：40/40 指纹一致。"""
    mismatched: list[str] = []
    for record in records:
        back = store.get(record.record_id)
        if back is None:
            mismatched.append(f"{record.record_id}:missing")
            continue
        want = fingerprint(
            {"metadata": record.metadata, "payload": record.payload, "text": record.text}
        )
        got = fingerprint({"metadata": back.metadata, "payload": back.payload, "text": back.text})
        if want != got:
            mismatched.append(record.record_id)
    result = {
        "stage": "P1",
        "status": "ok" if not mismatched else "failed",
        "total": len(records),
        "mismatched": mismatched,
    }
    _write(batch, profile, "stage_results.json", result)
    return result


def stage_p2(
    store: GraphitiStore, records: list[ProbeRecord], batch: str, profile: str
) -> dict[str, object]:
    """精确元数据过滤：对照独立 oracle 求出的集合。"""
    rows: list[dict[str, object]] = []
    failed: list[str] = []
    for query, conditions in filter_queries():
        expected = filter_oracle(records, conditions)
        got = {h.record_id for h in store.query(query).records}
        ok = got == expected
        if not ok:
            failed.append(query.query_id)
        rows.append(
            {
                "query_id": query.query_id,
                "conditions": conditions,
                "limit": query.limit,
                "expected": sorted(expected),
                "got": sorted(got),
                "ok": ok,
            }
        )
    result = {
        "stage": "P2",
        "status": "ok" if not failed else "failed",
        "queries": len(rows),
        "failed_query_ids": failed,
        "rows": rows,
    }
    _write(batch, profile, "stage_results.json", result)
    return result


def stage_p3(
    store: GraphitiStore, records: list[ProbeRecord], batch: str, profile: str
) -> dict[str, object]:
    """语义召回 + 过滤顺序：required 命中计数、forbidden 泄漏计数。"""
    rows: list[dict[str, object]] = []
    hits_required = 0
    leaks = 0
    for query, expectation in semantic_queries(records):
        assert isinstance(expectation, Expectation)
        result = store.query(query)
        got = {h.record_id for h in result.records}
        hit = bool(got & expectation.required)
        leaks += len(got & expectation.forbidden)
        hits_required += 1 if hit else 0
        rows.append(
            {
                "query_id": query.query_id,
                "note": expectation.note,
                "required": sorted(expectation.required),
                "got": sorted(got),
                "hit": hit,
                "leaked": sorted(got & expectation.forbidden),
            }
        )
    result = {
        "stage": "P3",
        "status": "ok" if leaks == 0 and hits_required >= 10 else "failed",
        "queries": len(rows),
        "required_hits": hits_required,
        "leaks": leaks,
        "rows": rows,
    }
    _write(batch, profile, "stage_results.json", result)
    return result


def stage_p5(store: GraphitiStore, batch: str, profile: str) -> dict[str, object]:
    """图与时间边界：确定性关系查询（真实 LLM 抽取单列 / blocked）。"""
    rows: list[dict[str, object]] = []
    for query, expectation, human in graph_queries():
        result = store.query(query)
        texts = {h.record_id for h in result.records}
        rows.append(
            {
                "query_id": query.query_id,
                "human_expectation": human,
                "as_of": str(query.as_of),
                "returned": sorted(texts),
                "note": expectation.note,
            }
        )
    result = {
        "stage": "P5",
        "status": "partial",
        "note": "确定性图写入与时间边界见适配器；真实 LLM 抽取因 DeepSeek 402 记 blocked",
        "rows": rows,
    }
    _write(batch, profile, "stage_results.json", result)
    return result


def stage_p6(store: GraphitiStore, batch: str, profile: str) -> dict[str, object]:
    """快照与恢复：S0 拍快照，恢复后比对节点集合与映射。"""
    out = _out_dir(batch, profile)
    s0 = out / "snapshot_S0.json"
    store.snapshot(str(s0))
    before = json.loads(s0.read_text(encoding="utf-8"))
    store.put(
        [
            ProbeRecord(
                record_id="probe:s1x",
                metadata={"memory_type": "act", "run_id": "r-001"},
                payload={"s1": True},
                text="S1 新增记录",
            )
        ]
    )
    restored = store.restore(s0)
    after = json.loads(store.snapshot(str(out / "snapshot_S1.json")).read_text(encoding="utf-8"))
    ok = restored == len(before["nodes"]) and len(after["nodes"]) == len(before["nodes"])
    result = {
        "stage": "P6",
        "status": "ok" if ok else "failed",
        "s0_nodes": len(before["nodes"]),
        "restored": restored,
        "after_restore_nodes": len(after["nodes"]),
        "s1_residue": len(after["nodes"]) - len(before["nodes"]),
    }
    _write(batch, profile, "stage_results.json", result)
    return result


def _write(batch: str, profile: str, name: str, payload: object) -> None:
    out = _out_dir(batch, profile)
    path = out / name
    existing: dict[str, object] = {}
    if path.exists() and name == "stage_results.json":
        existing = json.loads(path.read_text(encoding="utf-8"))
    if name == "stage_results.json":
        stages = dict(existing.get("stages", {}))  # type: ignore[arg-type]
        assert isinstance(payload, dict)
        stages[str(payload["stage"])] = payload
        payload = {"stages": stages}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Graphiti 探针")
    parser.add_argument("command", choices=("preflight", "run"))
    parser.add_argument("--profile", default="native", choices=("native", "adapted"))
    parser.add_argument("--batch", default=datetime.now().strftime("%Y%m%d_%H%M%S"))
    parser.add_argument("--uri", default="bolt://localhost:7687")
    parser.add_argument("--user", default="neo4j")
    parser.add_argument("--password", default="probe-password")
    parser.add_argument("--group-id", default="probe:graphiti:2026-10-20")
    args = parser.parse_args(argv)

    if args.command == "preflight":
        result = stage_preflight(args.batch, args.profile)
        print(json.dumps(result["capabilities"], ensure_ascii=False, indent=2))
        return 0

    records = build_records()
    store = GraphitiStore(
        uri=args.uri,
        user=args.user,
        password=args.password,
        group_id=args.group_id,
        profile=args.profile,
    )
    report: dict[str, object] = {"batch": args.batch, "profile": args.profile, "stages": {}}
    try:
        for stage in (
            lambda: stage_seed(store, args.batch, args.profile),
            lambda: stage_p1(store, records, args.batch, args.profile),
            lambda: stage_p2(store, records, args.batch, args.profile),
            lambda: stage_p3(store, records, args.batch, args.profile),
            lambda: stage_p5(store, args.batch, args.profile),
            lambda: stage_p6(store, args.batch, args.profile),
        ):
            try:
                result = stage()
            except Exception as exc:  # 阶段失败不静默：记录后继续下一个阶段
                result = {"stage": "?", "status": "failed", "error": f"{type(exc).__name__}: {exc}"}
            report["stages"][str(result["stage"])] = result  # type: ignore[index]
        out = _out_dir(args.batch, args.profile)
        (out / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (out / "call_log.json").write_text(
            json.dumps(store.call_log(), ensure_ascii=False, indent=2), encoding="utf-8"
        )
    finally:
        store.close()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

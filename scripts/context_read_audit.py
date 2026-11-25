"""按 trace 核对**每层每个作用域读了几次记忆**——spec I2 的离线审计。

用法：`python scripts/context_read_audit.py <trace 目录> [--json] [--config config.json]`

读的是本仓库的 trace 落盘形状（`{uuid, seq, kind, type, started_at, ended_at, meta, content}`，
`meta` / `content` 是 JSON 字符串），解析方式与 `scripts/token_usage_by_provider.py` 同一套
（复用它的 `object_value`）。

汇总口径：

- **作用域**：run = `meta.run_id`；episode = `meta.episode_id`；task = `(episode_id, task_id)`。
  层由 `meta.source` 决定（`LAYER_BY_SOURCE`），覆盖三层所有会产生读账 / 吸收账的单元。
- **计数**：`read_knowledge`（按 source）、四种 `read_*_memory`、`read_selection` 轮数、
  `read_expansion`、`select_expansion_call`、`absorb_working_set`（按 origin）。
- **token**：`model_call` 账的 `input_tokens` 按层求和；trace 里没有这个字段时输出 `n/a`
  （不按 0 记账——"没记"和"花了 0"是两件事）。

越界判定（每个作用域内）：同一 **`(source, kind)`** 的 `read_knowledge` 与四种
`read_*_memory` 各 ≤ 1（"每个单元在自己的作用域里最多装一次"——收尾链的读账来自别的
source，不会和装载撞在一起）；`read_selection` 轮数与 `select_expansion_call` 次数 ≤
`config.loop.memory_expansion.<层>.max_rounds`。`store_catchup` 只计数、不算越界
（它是"结算没带记忆"的补读，不是遗漏）。任一越界 → 逐条打印并以退出码 1 结束。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

if __package__:
    from .token_usage_by_provider import object_value
else:
    from token_usage_by_provider import object_value

LAYERS = ("run", "episode", "task")

READ_KINDS = (
    "read_act_memory",
    "read_task_memory",
    "read_episode_memory",
    "read_run_memory",
)
"""四种"首次装载"读账——每个作用域各 ≤ 1。"""

LAYER_BY_SOURCE: dict[str, str] = {
    # run
    "run.perceive": "run",
    "retrieve_run_background": "run",
    "run.retrieve_knowledge": "run",
    "run.absorb_episode": "run",
    # episode
    "absorb_task": "episode",
    "retrieve_task_memories": "episode",
    "retrieve_episode_index": "episode",
    "retrieve_episode_background": "episode",
    "retrieve_knowledge_semantic_memory": "episode",
    # task
    "retrieve_act_memories": "task",
    "retrieve_task_background": "task",
    "retrieve_task_knowledge": "task",
    # 收尾链：`node_io` 的指纹里登记过 `read_episode_memory`（当前实现只写不读），
    # 真出现时也要能归层，不能落进 unknown。
    "run.act": "run",
    "leave_chapter": "episode",
}
"""会发读账 / 吸收账的单元 → 它属于哪一层。**漏一个，计数就会落进 unknown。**"""

AUDITED_KINDS = frozenset(
    {
        *READ_KINDS,
        "read_knowledge",
        "read_selection",
        "read_expansion",
        "select_expansion_call",
        "absorb_working_set",
    }
)


def load_events(root: Path) -> tuple[list[dict[str, Any]], int]:
    """读一个 trace 目录下的全部事件，返回 `(事件, 跳过的非事件文件数)`。"""
    if not root.is_dir():
        raise ValueError(f"不是目录：{root}")
    events: list[dict[str, Any]] = []
    skipped = 0
    for path in sorted(root.rglob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(payload, dict) or not {"kind", "type", "meta"} <= set(payload):
            skipped += 1
            continue
        events.append(payload)
    return events, skipped


def load_limits(path: Path) -> dict[str, int]:
    """读 `loop.memory_expansion.<层>.max_rounds`。"""
    data = object_value(json.loads(path.read_text(encoding="utf-8-sig")))
    expansion = object_value(object_value(data.get("loop", {})).get("memory_expansion", {}))
    limits: dict[str, int] = {}
    for layer in LAYERS:
        section = object_value(expansion.get(layer, {}))
        limits[layer] = int(str(section.get("max_rounds", 0)))
    return limits


def _layer_of(source: str, meta: dict[str, Any]) -> str:
    """读账 / 吸收账按 source 定层；其余（调用账）按 meta 坐标的书写约定定层。"""
    if source in LAYER_BY_SOURCE:
        return LAYER_BY_SOURCE[source]
    episode_id = str(meta.get("episode_id", ""))
    task_id = str(meta.get("task_id", ""))
    if task_id and task_id == episode_id:
        return "run"  # run 级账：episode_id 位放 run_id、task_id 同值
    if task_id:
        return "task"
    return "episode"


def _scope_of(layer: str, meta: dict[str, Any]) -> str:
    if layer == "run":
        return str(meta.get("run_id", ""))
    if layer == "episode":
        return str(meta.get("episode_id", ""))
    return f"{meta.get('episode_id', '')}/{meta.get('task_id', '')}"


def _int_or_none(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    if isinstance(value, str) and value.isascii() and value.isdigit():
        return int(value)
    return None


def _blank_scope() -> dict[str, Any]:
    return {
        "read_knowledge": {},
        **{kind: {} for kind in READ_KINDS},
        "read_selection": 0,
        "memlab_read_selection": 0,
        "read_expansion": 0,
        "select_expansion_call": 0,
        "absorb_working_set": {"carried": 0, "store_catchup": 0},
        "input_tokens": None,
    }


def audit(events: list[dict[str, Any]], limits: dict[str, int]) -> dict[str, Any]:
    """把一批事件折成"层 → 作用域 → 计数"，并算出越界清单。"""
    layers: dict[str, dict[str, dict[str, Any]]] = {layer: {} for layer in LAYERS}
    unknown: dict[str, dict[str, int]] = {}
    tokens_seen = dict.fromkeys(LAYERS, False)

    for event in events:
        meta = object_value(event.get("meta", "{}"))
        source = str(meta.get("source", ""))
        kind = str(event.get("kind", ""))
        layer = _layer_of(source, meta)
        scope = _scope_of(layer, meta)
        if kind in AUDITED_KINDS:
            if source not in LAYER_BY_SOURCE:
                unknown.setdefault(kind, {})
                unknown[kind][source] = unknown[kind].get(source, 0) + 1
            else:
                bucket = layers[layer].setdefault(scope, _blank_scope())
                content = object_value(event.get("content", "{}"))
                if kind == "absorb_working_set":
                    origin = (
                        str(content.get("query", "")).removeprefix("absorb origin=") or "unknown"
                    )
                    origins = bucket["absorb_working_set"]
                    origins[origin] = origins.get(origin, 0) + 1
                elif kind == "read_selection" and content.get("source") == "memory_module":
                    bucket["read_selection"] += 1
                    bucket["memlab_read_selection"] += 1
                elif kind in ("read_selection", "read_expansion", "select_expansion_call"):
                    bucket[kind] = bucket.get(kind, 0) + 1
                else:
                    by_source = bucket[kind]
                    by_source[source] = by_source.get(source, 0) + 1
        if str(event.get("type", "")) == "model_call" and layer in layers:
            content = object_value(event.get("content", "{}"))
            value = _int_or_none(content.get("input_tokens"))
            if value is None:
                continue
            bucket = layers[layer].setdefault(scope, _blank_scope())
            bucket["input_tokens"] = (bucket["input_tokens"] or 0) + value
            tokens_seen[layer] = True

    violations: list[dict[str, Any]] = []
    for layer in LAYERS:
        for scope, bucket in sorted(layers[layer].items()):
            for kind in ("read_knowledge", *READ_KINDS):
                for source, count in sorted(bucket[kind].items()):
                    if count > 1:
                        violations.append(_violation(layer, scope, f"{kind}[{source}]", count, 1))
            memlab_calls = bucket["memlab_read_selection"]
            if memlab_calls > 1:
                violations.append(
                    _violation(layer, scope, "memlab_read_selection", memlab_calls, 1)
                )
            limit = limits.get(layer, 0)
            for kind in ("read_selection", "select_expansion_call"):
                count = bucket[kind] - memlab_calls if kind == "read_selection" else bucket[kind]
                if count > limit:
                    violations.append(_violation(layer, scope, kind, count, limit))
    for layer in LAYERS:
        if not tokens_seen[layer]:
            for bucket in layers[layer].values():
                bucket["input_tokens"] = None
    return {"layers": layers, "violations": violations, "unknown": unknown}


def _violation(layer: str, scope: str, what: str, count: int, limit: int) -> dict[str, Any]:
    return {"layer": layer, "scope": scope, "what": what, "count": count, "limit": limit}


def render_text(result: dict[str, Any], skipped: int) -> str:
    """人读的汇总：按层分组，每作用域一行；越界另起一段逐条列。"""
    lines: list[str] = []
    for layer in LAYERS:
        scopes = result["layers"][layer]
        lines.append(f"## {layer}")
        if not scopes:
            lines.append("  (无读账)")
            continue
        for scope, bucket in sorted(scopes.items()):
            knowledge = (
                ",".join(f"{k}={v}" for k, v in sorted(bucket["read_knowledge"].items())) or "-"
            )
            memory = " ".join(
                f"{kind}[{','.join(f'{k}={v}' for k, v in sorted(bucket[kind].items())) or '-'}]"
                for kind in READ_KINDS
            )
            origins = ",".join(f"{k}={v}" for k, v in sorted(bucket["absorb_working_set"].items()))
            tokens = "n/a" if bucket["input_tokens"] is None else str(bucket["input_tokens"])
            lines.append(
                f"  {scope}: knowledge[{knowledge}] {memory} "
                f"selection={bucket['read_selection']} expansion={bucket['read_expansion']} "
                f"select_call={bucket['select_expansion_call']} absorb[{origins}] "
                f"input_tokens={tokens}"
            )
    if result["unknown"]:
        lines.append("## 未登记的 source（计数落不进层）")
        for kind, sources in sorted(result["unknown"].items()):
            lines.append(f"  {kind}: {', '.join(f'{s}@{n}' for s, n in sorted(sources.items()))}")
    lines.append(f" skipped_files={skipped}")
    if result["violations"]:
        lines.append("## 越界")
        for item in result["violations"]:
            lines.append(
                f"  {item['layer']}/{item['scope']}: "
                f"{item['what']}={item['count']} > {item['limit']}"
            )
    else:
        lines.append("## 越界")
        lines.append("  (none)")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """跑一次审计；有越界返回 1。"""
    parser = argparse.ArgumentParser(description="按 trace 核对每层每作用域的读账次数")
    parser.add_argument("trace_dir", type=Path)
    parser.add_argument("--json", action="store_true", help="输出结构化结果")
    parser.add_argument("--config", type=Path, default=Path("config.json"))
    args = parser.parse_args(argv)
    try:
        events, skipped = load_events(args.trace_dir)
        limits = load_limits(args.config)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    result = audit(events, limits)
    if args.json:
        print(json.dumps({**result, "skipped_files": skipped}, ensure_ascii=False, indent=2))
    else:
        print(render_text(result, skipped))
    return 1 if result["violations"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

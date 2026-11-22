"""Meilisearch 前缀索引清理：默认 dry-run，--apply 才删除。

顶层 `run` 只写流程骨架；HTTP、时钟、语料目录都经注入参数进入，测试可整体换成
假实现。只删 `<index_prefix>-` 开头的索引，其余索引一律不碰。

【流程图】

@startuml
start
:parse_args → load_config;
if (前缀为空 / 配置缺失 / 密钥缺失) then (是)
  :拒绝运行并输出一行 JSON;
else (否)
  :GET /indexes 分页取全;
  :按前缀过滤;
  if (--keep-current) then (是)
    :复算当前索引 uid 并保留;
  else (否)
  endif
  if (--apply) then (是)
    :逐个 delete_index 并等任务成功;
  else (否)
    :只列出;
  endif
  :输出一行 JSON 状态;
endif
stop
@enduml

【数据流图】

@startuml
config.json --> load_config : --config 覆盖
load_config --> CleanupTarget : prefix / url / key 变量名 / 超时
环境变量 --> CleanupTarget : 密钥（唯一取值处）
CleanupTarget --> 列表索引 : GET /indexes（分页）
列表索引 --> IndexPage : results / total
IndexPage --> 过滤 : uid 前缀匹配
knowledge_memory/*.md --> current_index_uid : 语料 + embedder 设置
current_index_uid --> 过滤 : kept uid
过滤 --> CleanupStatus : 一行 JSON（无密钥值）
CleanupStatus --> delete_index : --apply 时的 uid 列表
@enduml
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import httpx
from pydantic import BaseModel, ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pokemon_agent.memory import (  # noqa: E402
    HuggingFaceEmbedder,
    KnowledgeBackendUnavailable,
    KnowledgeDocument,
    KnowledgeIndexSettings,
    MeilisearchClient,
    MemoryRecordParseError,
    knowledge_index_uid,
    load_knowledge_document,
)
from pokemon_agent.settings import (  # noqa: E402
    ConfigFileError,
    ConfigValidationError,
    ResolvedConfig,
    load_config,
    resolve_path,
)

PAGE_SIZE = 20
EXIT_OK = 0
EXIT_REFUSED = 1


class MeilisearchCleanupError(Exception):
    """本脚本的失败根类型；不把外部模块的错误词汇透给调用方。"""


class CleanupRefusal(MeilisearchCleanupError):
    """前置条件不满足；消息可直接给人读。"""


class BackendReadError(MeilisearchCleanupError):
    """列出索引失败。"""


class CleanupTarget(BaseModel):
    """脚本自用的清理参数（从生效配置投影出来的类型化形状）。"""

    url: str
    api_key_env: str
    index_prefix: str
    request_timeout_s: float
    sync_timeout_s: float


class IndexEntry(BaseModel):
    """GET /indexes 返回的单个索引在本脚本内只取 uid。"""

    uid: str


class IndexPage(BaseModel):
    """GET /indexes 的分页响应形状。"""

    results: list[IndexEntry]
    total: int


class CleanupStatus(BaseModel):
    """清理结果的一行 JSON 输出；刻意不含密钥值。"""

    index_prefix: str
    matched: list[str]
    kept: str | None
    targets: list[str]
    deleted: list[str]
    dry_run: bool
    reason: str


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """解析选项；--apply 才删除，--keep-current 保留当前语料对应的索引。"""
    parser = argparse.ArgumentParser(description="按前缀列出 / 删除 Meilisearch 索引")
    parser.add_argument("--config", action="append", type=Path)
    parser.add_argument("--apply", action="store_true", help="真正删除；默认只打印")
    parser.add_argument("--keep-current", action="store_true", help="保留当前语料对应的索引 uid")
    return parser.parse_args(argv)


def _cleanup_target(resolved: ResolvedConfig) -> CleanupTarget:
    """从生效配置投影出脚本自用的清理参数。"""
    memory = resolved.config.memory
    backend = memory.meilisearch
    return CleanupTarget(
        url=backend.url,
        api_key_env=backend.api_key_env,
        index_prefix=backend.index_prefix,
        request_timeout_s=backend.request_timeout_s,
        sync_timeout_s=backend.sync_timeout_s,
    )


def _list_indexes(
    target: CleanupTarget, key: str, transport: httpx.BaseTransport | None
) -> list[str]:
    """分页取全 GET /indexes；外部响应在 HTTP 边界就地转成类型化 uid 列表。"""
    headers = {"Authorization": f"Bearer {key}"}
    uids: list[str] = []
    offset = 0
    with httpx.Client(
        base_url=target.url,
        headers=headers,
        timeout=target.request_timeout_s,
        transport=transport,
        trust_env=False,
    ) as client:
        while True:
            try:
                response = client.get("/indexes", params={"limit": PAGE_SIZE, "offset": offset})
                response.raise_for_status()
                page = IndexPage.model_validate_json(response.content)
            except ValidationError as exc:
                raise BackendReadError(
                    f"索引列表响应格式不合法：{exc.error_count()} 处字段错误"
                ) from exc
            except (httpx.HTTPError, httpx.InvalidURL) as exc:
                raise BackendReadError(f"列出索引失败：{type(exc).__name__}") from exc
            uids.extend(entry.uid for entry in page.results)
            offset += PAGE_SIZE
            if not page.results or offset >= page.total:
                break
    return uids


def current_index_uid(resolved: ResolvedConfig, corpus_dir: Path | None = None) -> str | None:
    """按当前语料与 embedder 设置复算 store 会用的索引 uid；空语料没有索引。"""
    directory = corpus_dir or resolve_path(resolved.config.paths, "memory") / "knowledge_memory"
    try:
        documents: list[KnowledgeDocument] = [
            load_knowledge_document(path) for path in sorted(directory.glob("*.md"))
        ]
    except (MemoryRecordParseError, OSError) as exc:
        raise CleanupRefusal(f"无法读取知识语料：{exc}") from exc
    if not documents:
        return None
    embedder = HuggingFaceEmbedder(**resolved.config.memory.embedder.model_dump())
    settings = KnowledgeIndexSettings(embedders={"default": embedder})
    return knowledge_index_uid(resolved.config.memory.meilisearch.index_prefix, settings, documents)


def _delete_indexes(
    target: CleanupTarget,
    key: str,
    uids: list[str],
    *,
    transport: httpx.BaseTransport | None,
    clock: Callable[[], float],
) -> list[str]:
    """复用 MeilisearchClient.delete_index 逐个删除并等任务成功。"""
    client = MeilisearchClient(target.url, key, target.request_timeout_s, transport=transport)
    deleted: list[str] = []
    for uid in uids:
        try:
            client.delete_index(uid, clock() + target.sync_timeout_s)
        except KnowledgeBackendUnavailable as exc:
            raise MeilisearchCleanupError(f"删除索引 {uid} 失败：{exc}") from exc
        deleted.append(uid)
    return deleted


def _emit(status: CleanupStatus) -> None:
    """只输出一行 JSON；人能读的原因在 reason 字段里。"""
    print(status.model_dump_json())


def _refuse(reason: str, *, prefix: str = "") -> int:
    """拒绝运行：输出一行带人读原因的状态 JSON，返回非零退出码。"""
    _emit(
        CleanupStatus(
            index_prefix=prefix,
            matched=[],
            kept=None,
            targets=[],
            deleted=[],
            dry_run=True,
            reason=f"拒绝运行：{reason}",
        )
    )
    return EXIT_REFUSED


def run(
    argv: Sequence[str] | None = None,
    *,
    transport: httpx.BaseTransport | None = None,
    environ: Mapping[str, str] | None = None,
    clock: Callable[[], float] = time.monotonic,
    corpus_dir: Path | None = None,
) -> int:
    """顶层流程：读配置 → 校验 → 列索引 → 过滤 → 打印或删除。"""
    args = parse_args(argv)
    env: Mapping[str, str] = environ if environ is not None else os.environ

    # 步骤 1：配置与前置条件
    try:
        resolved = load_config(args.config)
    except (ConfigFileError, ConfigValidationError) as exc:
        return _refuse(f"配置缺失或校验失败（前缀为空也会在此被拦下）：{exc}")
    target = _cleanup_target(resolved)
    if not target.index_prefix.strip():
        return _refuse("index_prefix 为空，拒绝运行")
    key = (env.get(target.api_key_env) or "").strip()
    if not key:
        return _refuse(f"环境变量 {target.api_key_env} 未设置或为空", prefix=target.index_prefix)

    # 步骤 2：列索引、算保留项、按前缀过滤
    try:
        uids = _list_indexes(target, key, transport)
        kept = current_index_uid(resolved, corpus_dir) if args.keep_current else None
    except MeilisearchCleanupError as exc:
        return _refuse(str(exc), prefix=target.index_prefix)
    prefix = f"{target.index_prefix}-"
    matched = sorted({uid for uid in uids if uid.startswith(prefix)})
    targets = [uid for uid in matched if uid != kept]

    # 步骤 3：默认只列，--apply 才删
    status = CleanupStatus(
        index_prefix=target.index_prefix,
        matched=matched,
        kept=kept,
        targets=targets,
        deleted=[],
        dry_run=not args.apply,
        reason="dry-run：只列出，未删除" if not args.apply else "",
    )
    if args.apply:
        try:
            status.deleted = _delete_indexes(target, key, targets, transport=transport, clock=clock)
        except MeilisearchCleanupError as exc:
            status.reason = f"删除中断：{exc}"
            _emit(status)
            return EXIT_REFUSED
        status.reason = f"已删除 {len(status.deleted)} 个前缀匹配的索引"
    _emit(status)
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    """入口只做装配：真实 HTTP、真实环境、真实时钟、配置里的语料目录。"""
    return run(
        argv,
        transport=None,
        environ=os.environ,
        clock=time.monotonic,
        corpus_dir=None,
    )


if __name__ == "__main__":
    raise SystemExit(main())

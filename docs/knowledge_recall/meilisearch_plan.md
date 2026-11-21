# 静态 Knowledge 召回换用 Meilisearch · plan

依据 `docs/knowledge_recall/meilisearch_spec.md`（e653c94）。日期 2026-11-21。号待主 session 取号后回填：M-CP1 = ?、M-CP2 = ?、M-CP3 = ?；M-CP4 不取号（用户本机操作）。

## 顺序
M-CP2 可立即开工（只依赖 spec，测试用假 HTTP）；M-CP3 排在 M-CP2 合入之后；M-CP1 排在 910 合入之后并随内容批持续；M-CP4 需 M-CP2、M-CP3 合入且数据集 ≥100 条 query。

## M-CP2：MeilisearchKnowledgeStore 与装配（gpt，首次派工附全文规则）
范围（全部做完才算完成，不能拆分，不能独立全绿以外的中间状态）：
1. 新增 `MeilisearchKnowledgeStore`：启动全量同步（扫 `<root>/knowledge_memory/*.md` → 文档 → addDocuments → 等任务 succeeded）、`search(query, limit)` 走 `hybrid`+`rankingScoreThreshold`+`showRankingScore`，`get/filter/count/refresh_changed`，`put/rank` 抛具名错误；索引 uid 按 spec M4。
2. 新增 `KnowledgeBackendUnavailable`（memory 自有错误根）；服务不可达快速失败并留痕。
3. `MemoryCapability` 增必填参数 `knowledge_store`；`_recall_knowledge` 改用它，`score` 填 `_rankingScore`；删除 `_KIND_DIRS["knowledge"]` 的本地 store 路径及 `LocalMemoryStore` 对 `knowledge_memory` 的支持（若仍有他处使用则保留并报告）。
4. 配置：`MemoryConfig` 增 `meilisearch.{url, api_key_env, index_prefix, request_timeout_s}`、`embedder.{model, revision, pooling}`、`semantic_ratio`、`ranking_score_threshold`，`config.json` 同步，字段必填、有校验。
5. 装配：只在 `memory_server.py` 的 `make_capability(root)`；每个 root 的知识目录各自对应索引。
6. 测试：假 Meilisearch HTTP 服务（测试替身）；所有现有 `MemoryCapability(` 构造点传入 `knowledge_store`；覆盖空结果、不可达、阈值、同步增量。

允许清单（精确路径，超出即停）：
- 新增：`pokemon_agent/memory/meilisearch_client.py`、`pokemon_agent/memory/meilisearch_documents.py`、`pokemon_agent/memory/meilisearch_store.py`、`tests/_doubles/meilisearch_server.py`、`tests/memory/test_meilisearch_store.py`、`tests/memory/test_meilisearch_documents.py`
- 修改：`pokemon_agent/memory/recall.py`、`pokemon_agent/memory/errors.py`、`pokemon_agent/memory/store.py`、`pokemon_agent/memory/__init__.py`、`pokemon_agent/mcp_servers/memory_server.py`、`pokemon_agent/settings/schema/memory.py`、`config.json`
- 修改测试：`tests/_doubles/memory_server.py`、`tests/harness/memory_reads/test_golden_reads.py`、`tests/mcp_servers/test_mcp_health.py`、`tests/mcp_servers/test_mcp_memory_e2e.py`、`tests/memory/capability/test_capability_default_root.py`、`tests/memory/capability/test_capability_index_expand.py`、`tests/memory/capability/test_capability_memorize.py`、`tests/memory/capability/test_capability_recall.py`、`tests/memory/test_index_stamp.py`、`tests/memory/test_memory_parse_errors.py`、`tests/memory/test_pc_knowledge_recall.py`、`tests/memory/test_recall_limit.py`、`tests/memory/test_run_exists.py`、`tests/memory/test_run_memory_family.py`、`tests/memory/test_run_scoped_identity.py`
- 不新增依赖（HTTP 用已在用的 `httpx`）。

## M-CP3：启动/探活/清理脚本（workbuddy，M-CP2 合入后）
`scripts/meilisearch_up`（启动/探活，固定版本与 `--no-analytics`）、前缀清理脚本（用户执行）、运行说明；允许清单待 M-CP2 合入后定。

## M-CP1：数据集框架与全游戏 query 扩展（gpt，910 合入后）
在 910 基础上加类别（专名/改写/无答案/变长）、关键帧层、阈值扫描与延迟指标；随内容批持续维护；允许清单待 910 合入后定。

## M-CP4：校准与冻结（用户本机）
起服务、下模型、按 spec M5/M6 做消融与阈值校准、冻结、记录；重排另立事项。

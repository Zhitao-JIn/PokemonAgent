# 静态 Knowledge 召回换用 Meilisearch · spec

状态：草案，待用户确认。日期 2026-11-21。选型由用户定（Meilisearch 自托管，原生混合检索）。依据 `docs/knowledge_recall/{intent,spec}.md` 与 2026-11-21 代码核对（main 6ba2f35）。

## M1 范围
- 只替换静态 Knowledge 的检索实现。动态记忆（act/task/episode/run）继续用 `LocalMemoryStore` + FastEmbed，不动。
- 沿用 `MemoryStorePort` 与 memory MCP 调用链；`recall(query, limit)` 返回形状不变，harness 与 `mcpclient` 不改。
- Markdown 仍是知识源；Meilisearch 索引由源文件构建；一条原子一份文档，文档 id = frontmatter `uuid`（32 位十六进制，文件名同）。
- 排序、本地 embedding、关键词索引、低分截断由 Meilisearch 负责；项目不实现 FastEmbed 接线、RRF、分路阈值、独立重排（针对 knowledge）。

## M2 接入点
- 替换点：`MemoryCapability._recall_knowledge`（`pokemon_agent/memory/recall.py`），现调 `LocalMemoryStore.search`，`score` 恒为 None。改后 `score` 填 `_rankingScore`（契约允许 float|None，消费方不读）。
- 新增 `MeilisearchKnowledgeStore`（`pokemon_agent/memory/` 下）：实现 `MemoryStorePort` 只读子集 `search/get/filter/count/refresh_changed`；`put/rank` 抛具名错误。
- 注入：`MemoryCapability` 构造时接收 knowledge store，装配只在 memory server 的 `main`（`mcp_servers/memory_server.py`）。
- 错误：memory 模块自有 `KnowledgeBackendUnavailable`；不可达即快速失败并留痕，不静默回退本地。
- 空结果：`limit` 是最大条数，可返回 0/1/多条。三层 `retrieve_*` 已按列表处理；须验证知识块为空时 layered_context 渲染正常。
- 配置（`settings/schema/memory.py`、`config.json` 的 `memory` 段，并入 eval 指纹）：`knowledge_backend: local|meilisearch`（验收前保留 local 作对照）、`meilisearch.{url, api_key_env, index_prefix, request_timeout_s}`、`embedder.{model, revision, pooling}`、`semantic_ratio`、`ranking_score_threshold`。

## M3 文档字段
`id`、`source`、`topic`、`title`（首个 `##`）、`body`、`tags_text`（scene/overlay/action/evidence，911 迁移后有）、`verified`、`content_hash`。
- `searchableAttributes`: title, tags_text, body；`filterableAttributes`: topic, verified。
- embedder `documentTemplate` 暂定 `{{doc.title}}\n{{doc.body}}`。
- 查询只取 `id`、`source`；正文从 Markdown 读（源文件为唯一真相）。

## M4 索引构建与更新
- 启动：扫知识目录 → 解析 frontmatter → `addDocuments` → 等任务 succeeded 才放行 `recall`。
- 增量：对比索引内 `id+content_hash` 与文件，只 upsert 变更、delete 删除（等价于现 `refresh_changed`）。
- embedder 设置变更触发整库重嵌入（官方行为）。
- 评测：索引 uid = `knowledge-<语料哈希>-<设置指纹>`；`eval_services(knowledge_source, knowledge_exclude_topics)` 生成的各临时语料各自一个索引，相同语料复用。

## M5 拟固定的版本与参数
| 项 | 拟定 | 状态 |
|---|---|---|
| Meilisearch | v1.55.x 官方二进制，`--no-analytics`，`127.0.0.1:7700`，主密钥走环境变量；补丁号派工前核定 | v1.55.0 发布说明：阈值检索遇首个低于门槛的结果即停；官方变更日志列最新 v1.57（2026-11-16），GitHub latest 快照显示 v1.55，矛盾待核 |
| Embedder | `huggingFace`，`BAAI/bge-small-zh-v1.5`（与现行同型号，只换检索实现），`revision` 固定提交哈希，`pooling: useModel`（核对为 CLS） | 官方文档未列该型号，是否可加载须实测；备选 `paraphrase-multilingual-MiniLM-L12-v2` |
| 查询 | `hybrid{embedder, semanticRatio}`、`rankingScoreThreshold`、`limit=recall_limit`、`showRankingScore` | 初始 `semanticRatio` 0.5；阈值在 [0.3,0.7] 扫描后定 |
| 分词 | Charabia（中文 jieba 词典切分） | 英文专名（`walk_to`、`PKMN`、`args.times`）切分待实测 |

## M6 评测与验收
- 复用 910 的求解器（只经 memory MCP `recall`，与后端无关）：同一数据集、同一语料快照，先跑 local（910 基线=对照）再跑 meilisearch。
- 数据集升新版本（不原地改），query 加类别：游戏专名 / 语义改写 / 无答案（画面无关目标、站外话题、近似无对应原子） / 变长（应召回 1 条、2–3 条）。
- 指标新增：无答案的空返回率与误返回条数；平均返回条数、按返回条数算的 Precision/Recall；阈值扫描曲线（Recall–空返回率）。
- 专项：①混合模式结果是否按分数单调（"首个低于门槛即停"会截掉后面更高分）；②知识块为空时的渲染；③服务不可达的失败路径。
- 校准纪律：按样本（非按 query）切开发/验证集；只在开发集扫参数，冻结后在验证集与后续内容批 query 上检验。
- 通过判据（待校准后定数）：无答案空返回率、专名与改写 Recall@5、MRR 不低于 local 基线的约定幅度；块长度不劣于基线。

## M7 风险
1. 无交叉编码器精排，MRR 可能下降；由评测决定去留，本 spec 不引入替代。
2. bge-small-zh 在 Meilisearch 的 candle 里可能无法加载，退备选型号需重评。
3. 官方文档未写混合模式下语义命中 `_rankingScore` 的算法，阈值能否稳定区分无答案靠实测。
4. 多一个常驻进程：需启动/探活/版本固定/HF 缓存目录说明；首次启动联网下载模型（实测阶段、用户本机）。

## M8 拆分
| 检查点 | 内容 | 建议执行方 | 前置 |
|---|---|---|---|
| M-CP1 | 数据集升版 + 指标扩展（无答案/变长/阈值扫描） | gpt 起草标注，设计抽检 | 910 基线数字回填并合入 |
| M-CP2 | `MeilisearchKnowledgeStore` + 同步 + 配置 + 装配；测试用假 HTTP，不起服务 | gpt | 本 spec 确认 |
| M-CP3 | 启动/探活脚本 + 运行说明 + A/B 评测入口 | workbuddy | M-CP2 |
| M-CP4 | 用户本机：起服务、下模型、A/B 与阈值校准，决定切换；切换后删除 knowledge 的本地检索路径与 `index.jsonl` 依赖（P-2） | 用户 | M-CP1–3 |

## M9 不做
不调真实 LLM；不改动态记忆；不引入重排器；不改 harness/mcpclient；不改 `memory/knowledge_memory/` 原子内容（内容批另线）。

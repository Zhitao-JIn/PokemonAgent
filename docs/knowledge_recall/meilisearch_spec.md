# 静态 Knowledge 召回换用 Meilisearch · spec

状态：已与用户逐节核对（M1–M7 确认；M8/M9 随本次修订定稿）。日期 2026-11-21。选型由用户定（Meilisearch 自托管，原生混合检索）。依据 `docs/knowledge_recall/{intent,spec}.md` 与 2026-11-21 代码核对（main 6ba2f35）。

## 已定决策（用户，2026-11-21）
- 直接替换：无 `knowledge_backend` 开关，无本地回退，无本地基线与 A/B；910 基线数字不再需要。
- 删除 knowledge 的本地检索路径与 `index.jsonl` 依赖，随 M-CP2 一并做（P-2）。
- 重排：先实现 Meilisearch 混合检索，是否追加重排待 M-CP4 数据决定，另立事项，M-CP2 不预留接口。
- 数据集维护与扩展并入 M-CP1，覆盖全游戏。

## M1 范围
- 只替换静态 Knowledge 的检索实现。动态记忆（act/task/episode/run）继续用 `LocalMemoryStore` + FastEmbed，不动。
- 沿用 `MemoryStorePort` 与 memory MCP 调用链；`recall(query, limit)` 返回形状不变，harness 与 `mcpclient` 不改。
- Markdown 仍是知识源；Meilisearch 索引由源文件构建；一条原子一份文档，文档 id = frontmatter `uuid`（32 位十六进制，文件名同）。
- 排序、本地 embedding、关键词索引、低分截断由 Meilisearch 负责；项目不实现 FastEmbed 接线、RRF、分路阈值、独立重排（针对 knowledge）。

## M2 接入点
- 替换点：`MemoryCapability._recall_knowledge`（`pokemon_agent/memory/recall.py`），现调 `LocalMemoryStore.search`，`score` 恒为 None。改后 `score` 填 `_rankingScore`（契约允许 float|None；harness、mcpclient、直连均不读，910 求解器不用）。
- 新增 `MeilisearchKnowledgeStore`（`pokemon_agent/memory/meilisearch_{client,documents,store}.py`）：实现新增的窄端口 `KnowledgeStorePort`（`ports.py`，只含 capability 对静态知识的读取：`search` 返回带 `_rankingScore` 的命中、`get` 读 Markdown 原文、`count`、`refresh_changed`），只读。不扩展 `MemoryStorePort` 的原因：其 `search` 只返回 uuid、无处携带分数，且扩展会牵动所有动态记忆实现，范围远大于静态知识。
- 注入：`MemoryCapability` 的 `knowledge_store` 为必填构造参数；装配只在 memory server 的 `main`（`mcp_servers/memory_server.py`）。所有现有 `MemoryCapability(` 构造点（16 个测试文件与 `tests/_doubles/memory_server.py`）同步传入。
- 错误：memory 模块自有 `KnowledgeBackendUnavailable`；服务不可达即快速失败并留痕，不静默回退。
- 空结果：`limit` 是最大条数，可返回 0/1/多条。三层 `retrieve_*` 已按列表处理；须验证知识块为空时 layered_context 渲染正常。
- 配置（`settings/schema/memory.py`、`config.json` 的 `memory` 段，并入 eval 指纹，字段全部必填）：`meilisearch.{url, api_key_env, index_prefix, request_timeout_s}`、`embedder.{model, revision, pooling}`、`semantic_ratio`、`ranking_score_threshold`。删除知识检索专用的旧字段若有。
- 删除范围：`MemoryCapability` 不再为 knowledge 构造 `LocalMemoryStore`、不再走其检索与 `index.jsonl`；`LocalMemoryStore` 本身保持通用 md kind 能力不动（含 `knowledge_memory` 这个 kind 名，现有 store 测试依赖）；动态记忆路径不动。

## M3 文档字段
`id`、`source`、`topic`、`title`（首个 `##`）、`body`、`tags_text`（scene/overlay/action/evidence，911 迁移后有）、`verified`、`content_hash`。
- `searchableAttributes`: title, tags_text, body；`filterableAttributes`: topic, verified。
- embedder `documentTemplate`：`{{doc.title}}\n{{doc.tags_text}}\n{{doc.body}}`（元数据前缀进嵌入）。
- `verified` 保留但不作召回过滤；现有 15 条原子记 `unverified`。`triggers` 字段待 M-CP1 评测后再议。
- 查询只取 `id`、`source`；正文从 Markdown 读（源文件为唯一真相）。

## M4 索引构建与更新
- 同步：Store 构造时不联网；首次 `search`/`refresh_changed` 时连接、扫知识目录 → 解析 frontmatter → `addDocuments` → 等任务 succeeded，之后放行。连接或同步失败即抛 `KnowledgeBackendUnavailable`（每次调用都重试连接）。依据：不起服务时所有测试与不涉及 recall 的进程启动照常通过。
- 不做热更新：改知识后重启 memory 服务。
- 索引 uid = `<index_prefix>-<设置指纹>-<语料哈希>`；embedder 或检索设置变更即新索引（整库重嵌入）。旧索引由清理脚本按前缀删除，用户执行。
- 评测：`eval_services(knowledge_source, knowledge_exclude_topics)` 生成的各临时语料各自一个索引，相同语料复用。

## M5 版本与参数
| 项 | 定 | 备注 |
|---|---|---|
| Meilisearch | v1.55.x 官方二进制，`--no-analytics`，`127.0.0.1:7700`，主密钥走环境变量；补丁号派工前核定 | v1.55.0：阈值检索遇首个低于门槛的结果即停；官方变更日志列 v1.57，GitHub latest 快照显示 v1.55，矛盾待核 |
| Embedder | `huggingFace`，默认 `BAAI/bge-base-zh-v1.5`，与 `bge-small-zh-v1.5` 对比；`revision` 固定提交哈希，`pooling: useModel`（核对为 CLS） | 官方文档未列这两个型号，是否可加载须实测；备选 `paraphrase-multilingual-MiniLM-L12-v2` |
| 查询 | `hybrid{embedder, semanticRatio}`、`rankingScoreThreshold`、`limit=recall_limit`、`showRankingScore` | 初始 `semanticRatio` 0.5；阈值在 [0.3,0.7] 扫描后定 |
| 分词 | Charabia（中文 jieba） | 英文专名（`walk_to`、`PKMN`、`args.times`）切分待实测 |
- 消融（M-CP4）：纯关键词（ratio=0）/纯语义（ratio=1）/混合、有无 tags_text 前缀、base 与 small。
- 参数冻结前提：数据集 ≥100 条 query（按样本切开发/验证）。

## M6 评测与验收
- 复用 910 求解器（只经 memory MCP `recall`，与后端无关）；不做本地对照。
- 数据集（M-CP1）：覆盖全游戏、随内容批增长；query 加类别：游戏专名 / 语义改写 / 无答案（画面无关目标、站外话题、近似无对应原子） / 变长（应召回 1 条、2–3 条）；含关键帧层。
- 指标：Recall@5、MRR、平均返回条数、无答案空返回率与误返回条数、阈值扫描曲线（Recall–空返回率）、延迟 P50/P95。
- 专项：①混合模式结果是否按分数单调（"首个低于门槛即停"会截掉后面更高分）；②知识块为空时的渲染；③服务不可达的失败路径。
- 校准纪律：只在开发集扫参数，冻结后在验证集与后续内容批 query 上检验。
- 通过判据：在开发集校准后由用户定数；暂不设硬延迟上限。

## M7 风险
1. 无交叉编码器精排，MRR 可能下降。Meilisearch 无通用重排：其 Search Personalization 是实验功能，依赖外部 Cohere、按用户画像重排，不适用。本 spec 不引入替代；M-CP4 若数据不达标，另立事项在 Store 之后加项目侧可选重排。
2. bge-zh 系列在 Meilisearch 的 candle 里可能无法加载，退备选型号需重评。
3. 官方文档未写混合模式下语义命中 `_rankingScore` 的算法，阈值能否稳定区分无答案靠实测。
4. 多一个常驻进程：需启动/探活/版本固定/HF 缓存目录说明；首次启动联网下载模型（实测阶段、用户本机）。无回退：服务不可用即 memory 服务快速失败。

## M8 拆分
| 检查点 | 内容 | 建议执行方 | 前置 |
|---|---|---|---|
| M-CP1 | 数据集框架 + 全游戏 query 扩展（含关键帧层、无答案/变长类别、新指标）；随内容批持续维护 | gpt 起草，设计抽检 | 910 合入 |
| M-CP2 | `MeilisearchKnowledgeStore` + 同步 + 配置 + 必填 `knowledge_store` 装配 + 删除本地 knowledge 检索路径与 `index.jsonl` 依赖；测试用假 HTTP，不起服务 | gpt | 本 spec |
| M-CP3 | 启动/探活脚本 + 前缀清理脚本 + 运行说明 | workbuddy | M-CP2 |
| M-CP4 | 用户本机：起服务、下模型、消融与阈值校准、冻结；无回滚；重排另议 | 用户 | M-CP2、M-CP3、数据集 ≥100 条 |

## M9 不做
不调真实 LLM；不改动态记忆；不引入重排器；不改 harness/mcpclient；不改 `memory/knowledge_memory/` 原子内容（内容批另线）；不做热更新；不做本地回退与 A/B。

# 知识检索评测 v20261127_knowledge

## 来源与冻结范围

本版于 2026-11-27 构造，沿用 `v20261125_940_knowledge` 的 136 条查询、黑名单、关键帧清单和 12 个状态文件。沿用文件按原始字节逐一复制。查询、标注、顺序、划分与关键帧引用未改。

原子快照来自 `memory/knowledge_memory/`，使用共享 `read_library` / `read_atom` 解析。每个原子的 SHA-256 输入为 `.md` 原始字节后接配对 `.meta.json` 原始字节。清单记录 25 个 UUID；规范化快照映射 SHA-256（UUID 排序、紧凑 JSON UTF-8）为 `503e038d33b95576394d8813168d1ae86301aff18dc56d29b09d5d69bcf8997d`。manifest 的 `head` 为冻结源 HEAD `dfbe6755654e7b9251b63feab0b8e109a6c210c0`。

开发集按 `int(sha256(sample_id).hexdigest(), 16) % 10 < 6` 划分，其余为验证集。A/B/C 分组沿用 940 定义：A 是前版查询中 `relevant`、`gaps`、`category`、`category_literal` 均相同者；B 是其余旧查询；C 是新增查询。组数为 A=78、B=38、C=20。

## 运行配置

- 知识评测每条查询启动一个新的 memlab 进程、临时数据根、Meilisearch 进程和服务内知识索引。仅将未被该查询 `exclude_topics` 排除的原子导入；MCP 请求也携带相同的排除主题，检索上限为 5。黑名单在检索结果返回后按 UUID 过滤，再进行评分。
- `search.enabled=true` 仅由评测实例覆盖；`memlab_service.yaml` 的默认仍为关闭，动态记忆评测行为不变。
- embedder：`BAAI/bge-small-zh-v1.5`；memlab 环境 fastembed 版本 0.9.1；本机缓存模型 `Qdrant/bge-small-zh-v1.5` revision `46fbe35fd4374a00fee7de77dfddaeb6dd6a2c59`。运行时 `FASTEMBED_CACHE_PATH` 指向本机 memlab 仓库 `.tmp/models`，并启用 `HF_HUB_OFFLINE=1`。
- `semantic_ratio`：服务配置未显式覆盖，memlab `ServiceConfig` 生效默认值 0.3。
- 未配置 `ranking_score_threshold`。评测只使用本地 fastembed 和 loopback memlab / Meilisearch；模型 API 花费为 ¥0。master key 只从用户环境读取，不写入数据集或证据。

本 README 记录的是本版冻结输入与运行配置，不包含检索结果；结果草稿由本次正式运行的逐查询 JSON 生成。

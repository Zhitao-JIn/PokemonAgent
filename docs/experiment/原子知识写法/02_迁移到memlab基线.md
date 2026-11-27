# 原子知识写法实验 · 02 迁移到 memlab 新基线（946）

日期 2026-11-27。来源检查点 K-D（946），验收提交 `f1e64d7aa268a3cc86cda7bc0cf0d1e267eaeef7`；本次文档整理检查点 951。评测证据由 `.worktrees/knowledge-kb-944/.tmp/946/` 提供。设计依据：[plan.md 的 K-D](../../knowledge_memlab/plan.md#k-d)、[spec.md 的 M7/M8](../../knowledge_memlab/spec.md#m7-评测)。

## 数据与运行

- 数据集：`v20261127_knowledge`，136 条查询；A/B/C 按 940 口径，只比较查询标注以分类，不比较旧检索结果。
- 知识库：25 个原子。每条查询启动独立 memlab 实例，136 个唯一 data root；所有实例 `search.enabled=true`、导入 25 个原子、没有 topic 排除。
- 冻结 manifest 列出 25 个 UUID；按 UUID 排序、紧凑 JSON UTF-8 计算的规范化快照映射 SHA-256 为 `503e038d33b95576394d8813168d1ae86301aff18dc56d29b09d5d69bcf8997d`，冻结源 HEAD 为 `dfbe6755654e7b9251b63feab0b8e109a6c210c0`。runtime sidecar 记录 136 个独立 data root，但 136 个实例都使用同一逻辑索引名 `knowledge-25d7c8f057aa`；存储根隔离与索引标识是两个不同字段。
- 查询结果和逐查询命中：`.tmp/946/knowledge-recall.json`；实例、索引、冷启动计时：`.tmp/946/knowledge-recall.runtime.json`；冻结配置：`.tmp/946/effective-config.json`；汇总稿：`.tmp/946/report-draft.md`。
- K-D 已验收 JUnit：`.tmp/946/final-all-continuation-timing.xml`，3085 tests、0 failures、0 errors、78 skipped；这是代码健康检查，不是召回质量指标。本次文档整理没有重跑测试。

## 冻结配置与调用边界

| 项目 | 本次值 |
|---|---|
| Meilisearch | 1.55.0 |
| memlab fastembed | 0.9.1 |
| Embedder | `BAAI/bge-small-zh-v1.5` |
| 缓存模型 | `Qdrant/bge-small-zh-v1.5`，revision `46fbe35fd4374a00fee7de77dfddaeb6dd6a2c59` |
| `semantic_ratio` | 0.3；来自 memlab `ServiceConfig` 默认值，基础 YAML 未设置且未覆盖 |
| `ranking_score_threshold` | 未配置；memlab 未提供该阈值 |
| 每次检索上限 | 5 |
| 真实模型调用 / 付费调用 / 报告花费 | 0 / 0 / CNY 0 |


## 开发集与验证集

Recall@5 对有 must 的查询计算命中 must 的比例后取均值；MRR 对有 must 查询取首个 must 的倒数名次后取均值。分母为有 must 的查询数。

| split | 查询 / 有 must | Recall@5 | MRR | 无答案空返回 | 非空无答案返回项 |
|---|---:|---:|---:|---:|---:|
| development | 88 / 69 | 0.1546 | 0.1860 | 0/19 (0.00%) | 95 |
| validation | 48 / 42 | 0.3492 | 0.3710 | 0/6 (0.00%) | 30 |

## A/B/C 分组

各组 Recall@5 和 MRR 的分母均为该组保留至少一个 must 的查询数；查询数包含无答案查询。

| split | 组 | 查询 / 有 must | Recall@5 | MRR |
|---|---|---:|---:|---:|
| development | A | 51 / 39 | 0.0684 | 0.1282 |
| development | B | 22 / 17 | 0.2353 | 0.2255 |
| development | C | 15 / 13 | 0.3077 | 0.3077 |
| validation | A | 27 / 21 | 0.2698 | 0.3016 |
| validation | B | 16 / 16 | 0.3750 | 0.4740 |
| validation | C | 5 / 5 | 0.6000 | 0.3333 |

## 非空结果最高分分布

每条查询取黑名单过滤后非空 hits 的最高 score；无最高分的非空结果单列。直方图左闭右开，最后一档包含 1.0。

| split | 类别 | 查询 | 非空结果 | 有最高分 | 无分数 | min / median / mean / max | 0–.2 / .2–.4 / .4–.6 / .6–.8 / .8–1 |
|---|---|---:|---:|---:|---:|---|---|
| development | 有 must | 69 | 69 | 69 | 0 | 0.7781 / 0.8181 / 0.8188 / 0.8662 | 0 / 0 / 0 / 10 / 59 |
| development | 无答案 | 19 | 19 | 19 | 0 | 0.7625 / 0.8031 / 0.8021 / 0.8509 | 0 / 0 / 0 / 8 / 11 |
| validation | 有 must | 42 | 42 | 42 | 0 | 0.5910 / 0.8277 / 0.8217 / 0.8966 | 0 / 0 / 1 / 7 / 34 |
| validation | 无答案 | 6 | 6 | 6 | 0 | 0.7857 / 0.8193 / 0.8149 / 0.8392 | 0 / 0 / 0 / 2 / 4 |

无答案查询均返回非空结果，空返回率为 0；有答案与无答案的最高分区间有重叠。

## Hub 分析

Hub 次数按每条查询是否召回该 UUID 计数，每条查询内 UUID 唯一；比例分母为该 split 的全部查询数。同次数按 UUID 排序。

| split | UUID | topic | queries | rate |
|---|---|---|---:|---:|
| development | `e54b64d8c97148949e779a0e665f21c5` | start_menu_navigation | 69/88 | 78.41% |
| development | `156c977b07474cbb8522b76abab20f31` | battle_actions | 48/88 | 54.55% |
| development | `43a3cb9d8d8d4320afa0ee37991b7ebb` | menu_and_choices | 41/88 | 46.59% |
| development | `dbf19ba560724d2e892bcfab9f3b7078` | pc_menu | 34/88 | 38.64% |
| development | `b4e68608cece42e3b2746712ea4b3651` | explore_and_read | 31/88 | 35.23% |
| validation | `e54b64d8c97148949e779a0e665f21c5` | start_menu_navigation | 30/48 | 62.50% |
| validation | `dbf19ba560724d2e892bcfab9f3b7078` | pc_menu | 24/48 | 50.00% |
| validation | `43a3cb9d8d8d4320afa0ee37991b7ebb` | menu_and_choices | 20/48 | 41.67% |
| validation | `156c977b07474cbb8522b76abab20f31` | battle_actions | 17/48 | 35.42% |
| validation | `975b211879254c41b3b17cf57d62e3b3` | catching_pokemon | 15/48 | 31.25% |

`start_menu_navigation` 是两个 split 中计数最高的 hub：development 69/88、validation 30/48。此处只描述本次检索结果，不与旧基线作对照。

## 全部原子的召回次数与正文长度

召回次数按查询计数，基于黑名单过滤后的结果；列出知识库全部 25 个原子，未命中项保留为 0。正文长度是 `read_library` 解析得到的 `atom.body` Unicode 字符数，不含检索标签。

| UUID | topic | development | validation | total | body chars |
|---|---|---:|---:|---:|---:|
| `14f6b066e1af4f30a08811a643d75ac6` | battle_confirmation | 17 | 6 | 23 | 164 |
| `156c977b07474cbb8522b76abab20f31` | battle_actions | 48 | 17 | 65 | 325 |
| `22e4f200f87140a0a0bb6d25817261a7` | battle_result_evidence | 7 | 2 | 9 | 251 |
| `296cfa5801a2467391c58e3ffa816840` | shop_quantity_and_receipt | 4 | 9 | 13 | 363 |
| `38eb5ece657148e19a8fb92bdce07dff` | shop_purchase | 8 | 11 | 19 | 294 |
| `39eb9303079e48cfb611461375079d5a` | counter_interaction | 0 | 2 | 2 | 211 |
| `43a3cb9d8d8d4320afa0ee37991b7ebb` | menu_and_choices | 41 | 20 | 61 | 179 |
| `58a90b17652343d8a765923bc025bccc` | bag_toss_item | 24 | 8 | 32 | 275 |
| `851e575bde874f39ba1bfb5247a0858f` | dialogue_interaction | 16 | 12 | 28 | 141 |
| `8f762decb7c445bf8968c33c28546526` | shop_sell | 12 | 12 | 24 | 335 |
| `91c2ee6d605841e688e4662df910592e` | pc_accessed_recovery | 13 | 6 | 19 | 200 |
| `929b42457712471da71bb8be157936ed` | party_menu_switch | 21 | 9 | 30 | 297 |
| `975b211879254c41b3b17cf57d62e3b3` | catching_pokemon | 21 | 15 | 36 | 215 |
| `a28e7c47a369468badd1fffd526bed02` | items_and_pickups | 10 | 10 | 20 | 123 |
| `ab83b50b3a2b4bda9c8e6ed0ab7f14e9` | doors_and_warps | 7 | 2 | 9 | 225 |
| `b4e68608cece42e3b2746712ea4b3651` | explore_and_read | 31 | 12 | 43 | 214 |
| `d6a983980ce0450db9468a22704dde8b` | bag_use_item | 24 | 5 | 29 | 280 |
| `dbf19ba560724d2e892bcfab9f3b7078` | pc_menu | 34 | 24 | 58 | 215 |
| `e208ed0ad8ce4301836aee27c347e074` | movement_and_obstacles | 10 | 14 | 24 | 215 |
| `e54b64d8c97148949e779a0e665f21c5` | start_menu_navigation | 69 | 30 | 99 | 372 |
| `e81cf4a76f6d40a6897fdfff334e7a0f` | wild_encounters | 3 | 2 | 5 | 133 |
| `ecfdbe4026d14abaac938022f259a208` | party_menu_stats | 10 | 6 | 16 | 280 |
| `f10a7bed36784749927d40a6c9c4bf56` | pokemon_center | 5 | 6 | 11 | 236 |
| `fa6541eb0add4896bb81fe7de6ba9003` | naming_keyboard | 5 | 0 | 5 | 308 |
| `fbd62c6a37cc5d7c819798f0f1597156` | map_connections | 0 | 0 | 0 | 181 |

## 单样本冷启动

测量一个样本：`v20261102_short_frozen_v4/knowledge_wild_encounter`，query `v20261102_short_frozen_v4/knowledge_wild_encounter/run`。耗时 9035.575 ms，计时点为 2026-11-27T09:19:43.518259+00:00 至 2026-11-27T09:19:52.547193+00:00。

- 起点：进入 `memlab_instance` 前一刻。
- 终点：第一次 `knowledge_search` 响应后立即。
- 包含：实例配置与进程启动、Meilisearch 和 memlab 就绪、知识导入与本地向量化/建索引、MCP 建连、首次检索。
- 不包含：关闭进程与清理临时目录。

这是一次样本的冷启动实测，只作成本记录，不作为门槛或多样本均值。

## 证据与可比性

逐查询结果、逐查询 hits 与指标字段以 `.tmp/946/knowledge-recall.json` 为准；隔离实例、knowledge index 与计时边界以 `.tmp/946/knowledge-recall.runtime.json` 为准；模型版本、`semantic_ratio` 与调用数以 `.tmp/946/effective-config.json` 为准；上方汇总表与逐原子正文长度按 `.tmp/946/report-draft.md` 记录。冻结库快照以 `.worktrees/knowledge-kb-944/evals/memory_store_recall/dataset/v20261127_knowledge/README.md` 和 `manifest.json` 为准，并由 `.worktrees/knowledge-kb-944/.tmp/946/dataset-verification.json` 的 25 原子计数及规范化映射哈希交叉核对。JUnit 数字来自 `.tmp/946/final-all-continuation-timing.xml` 的 `<testsuite>` 属性。

这是 `v20261127_knowledge` 与本次 memlab 配置下的独立新基线。依 M7，本记录只列本次事实，不比较旧基线。后续数字仅在数据集版本、知识库快照和检索配置一致时作同口径比较。

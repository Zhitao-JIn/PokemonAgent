# 知识检索迁移到 memlab · intent

日期 2026-11-26。状态：用户已确认两项裁决，正式编号暂缓。设计 session（知识库内容与测评集扩充线）起草。

## 1. 为什么做
Pokemon_Agent 现有两套记忆服务：旧 `MemoryToolPort` + `pokemon_agent/mcp_servers/memory_server.py`（静态知识 + 旧动态记忆），和 memory_module_adapter 线正在接入的 memlab（动态记忆）。用户决定（2026-11-26）：**harness 只经一个 memlab tool 和一个 memlab MCP 取记忆，静态知识检索也由 memlab 提供，不再保留 `MemoryToolPort`。**

memlab 已经实现了静态知识：`knowledge_import`（`POST /knowledge/import`，`{source_dir}`）与 `knowledge_search`（`POST /knowledge/search`，`{query, limit}`），REST 与 MCP 一一对应；Meilisearch 1.55.0，混合检索，嵌入 `BAAI/bge-small-zh-v1.5`（fastembed，本机计算，向量由 memlab 提供给 Meilisearch）。因此迁移的主体是 **Pokemon_Agent 一侧去适配 memlab**，不是改 memlab。

## 2. 用户已定的约束
1. 以 memlab 的检索逻辑为准，**基线重写**：旧基线（冻结配置、Meilisearch 自带 embedder、`semantic_ratio` 0.5）作废；新基线在 memlab 上重测。
2. **不做**新旧两套的逐条对照，直接迁移。
3. 知识线实验（含 E2-2、E2-3）暂停到迁移完成。
4. **尽量不改 memlab 仓库**（`D:\Users\GummiGu\PycharmProjects\memlab`）。需要它改的，先列出来请用户裁决。
5. 知识库内容、原子正文不因迁移而变（唯一技术性例外：`975b2118` 的第二个标题行去掉 `#`，见 spec M1.1）。

## 3. memlab 与我们现状的差异（已读代码确认）
| 项 | 我们现在 | memlab |
|---|---|---|
| 检索单位 | 一个原子一篇，id 为原子 uuid | 文件按标题行（以 `#` 开头的行）切块；id 为 `sha1(相对路径#序号)` |
| 索引文本 | 标题 + scene/overlay/action/evidence + 正文 | 只索引块的 `text` 与 `section`（标题文字） |
| 原子文件格式 | `---`、JSON frontmatter、`---`、正文 | 无 frontmatter 概念；标题前的内容成为"前言块"，自成一块 |
| topic | frontmatter 里的 topic | 目录第一级名；顶层文件取文件名 |
| 排除 topic | `knowledge_exclude_topics` | 无 |
| 向量 | Meilisearch 自带 embedder，revision 固定 | memlab 内 fastembed 计算，userProvided |
| `semantic_ratio` | 0.5 | 配置项，默认 0.3 |
| 返回 | 原子 uuid、正文、分数 | 块 id、`source_path`、`topic`、`section`、`text`、`score`、`source_type` |

实测：用 memlab 的切块函数切现有 25 个原子文件，得到 51 块（24 个原子 2 块，1 个 3 块）：每个原子多出一块 JSON 前言。

## 4. 做什么
1. **原子文件格式改为 memlab 友好**：标题行放文件第一行，紧接两行固定顺序的检索用标签，再接正文；整文件即一块。uuid 取文件名；`source`、`verified`、`origin` 等非检索字段移到同名 sidecar JSON（memlab 只导入 `.md`，会忽略它）。
2. **MemlabToolPort 增加知识检索**：`knowledge_search`（及启动时的 `knowledge_import`），返回原子 uuid、topic、标题、提示词文本（保留原标题和正文，去掉检索头）、分数；排除 topic 在客户端过滤。
3. **harness 只留一个记忆端口**：三层 runtime 去掉 `memory: MemoryToolPort`；`retrieve_task_knowledge`、`retrieve_knowledge_semantic_memory`、`retrieve_run_knowledge` 改用 `memlab.knowledge_search`；`build.py` 只装一个 memlab MCP 客户端。
4. **删除旧路径**：`MemoryToolPort`、`mcpclient/memory_local.py`、`memory_tool.py`、`mcp_servers/memory_server.py`、`pokemon_agent/memory/` 下仅服务旧服务的模块、`services.memory_server_url` 配置、评测里起旧 memory 服务的代码。（动态记忆部分的删除由 memory_module_adapter 的 929 负责，本项接在其后。）
5. **评测改起 memlab**：`knowledge_recall` 起 `memlab_instance`（`search.enabled=true`），导入原子目录，检索后映射回 uuid；沿用 `v20261125_940_knowledge` 的查询与标注，出新版本，产出新基线并记录。

## 5. 不做什么
不改 memlab 仓库；不改原子正文与标注；不做新旧检索逐条对照；不调参数（`semantic_ratio` 用 memlab 默认，作为后续实验的可调配置，不在本项里调）；不碰动态记忆的迁移（memory_module_adapter 线）；不做 E2-2、E2-3。

## 6. 完成的样子
1. `memory/knowledge_memory/` 25 个原子为新格式，memlab 导入后恰为 25 块，每块 `source_path` 的文件名即原子 uuid。
2. 全仓库（不含 `docs/`、`changelog/`、`evals/**/dataset/`）对 `MemoryToolPort`、`memory_server_url`、`memory_server` 零命中。
3. 知识召回评测在 memlab 上端到端跑通，给出 Recall@5、MRR、无答案分数分布、hub、各原子被召回次数，作为新基线；写入 `docs/experiment/原子知识写法/02_*.md`。
4. 提示词里拿到的知识正文与迁移前逐字节相同（不含标签行）。

## 7. 风险与留给用户裁决的点
- 旧索引残留：memlab 的 `knowledge_import` 不清除已删除文件的旧块。处理：用配置项 `knowledge_index` 按原子库内容哈希命名，库变即换新索引，旧索引用清理脚本处理（只改配置，不改 memlab）。
- 嵌入差异：memlab 用 fastembed 的同名模型，与我们之前 Meilisearch 内置 embedder 的量化与实现不同；数字不与旧基线比较。
- 第一次检索会加载模型（旧评测里已见到数秒的首次延迟）；服务启动时预热由 memlab 配置或首个导入请求触发。
- 与 memory_module_adapter 线共享文件（`build.py`、三层 runtime、`memory_reads.py`、`eval_services.py`、`shared_memory.py`、`mcp_servers/memory_server.py`）：K-A 可先合入。K-B 起以 929 合入后的 main 为基线：929 的 P12.2 已改动三个知识检索文件、`build.py`、`memory_reads.py`、`eval_services.py`、`shared_memory.py`，K-B/K-C 的允许清单与 M6 删除清单一律按 929 之后的代码重新 grep 核对，不沿用本文清单。同步主线时复核 K-A 触及的临时库复制与 topic 过滤。
- 若实测发现 memlab 现有行为无法满足（例如导入对 `.md` 之外的 sidecar 有副作用、检索不返回 `source_path`），先报告，不自行改 memlab。

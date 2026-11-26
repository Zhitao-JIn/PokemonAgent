# 知识检索迁移到 memlab · spec

日期 2026-11-26。状态：用户已确认两项裁决，正式编号暂缓。依据同目录 intent.md；memlab 侧事实取自 `memlab/API.md` 与 `src/memlab/search/`、`facade/operations.py`。条款编号 M1…，派工与验收按编号引用。

## M1 原子文件格式（新）
每个原子两个文件，同目录 `memory/knowledge_memory/`，文件名为 32 位小写十六进制 uuid：
- `<uuid>.md`：检索文件。
- `<uuid>.meta.json`：sidecar，不入索引（memlab 只扫 `*.md`）。

`<uuid>.md` 结构，**逐行**：
1. 第 1 行：`## <标题>`（标题一句话，与旧正文第一行标题相同）。标题之前不得有任何内容，包括空行与 BOM。
2. 第 2 行：`> topic: <topic> | scene: <值 空格分隔> | overlay: <值> | action: <值>`（四段，顺序固定；值取旧 frontmatter 的 metadata，空列表写空）。
3. 第 3 行：`> evidence: <证据一>；<证据二>；…`（旧 evidence 数组按序以全角分号连接）。
4. 第 4 行：空行。
5. 其后：旧正文（原文，一字不改），不再含第一行标题（标题已在第 1 行）。

序列化约束：标签值不得含行结束符或字段分隔串；evidence 单项不得含全角分号，scene/overlay/action 单项不得含空白。读写须保留标签次序与空列表。提示词用原标题与旧正文，见 M1.1 的单行例外。

约束：全文只允许第 1 行以 `#` 开头；正文里不得再出现以 `#` 开头的行（否则 memlab 会再切块）；正文长度（第 4 行之后）≤600 字，规则同旧 K2。

`<uuid>.meta.json`：`{"uuid", "source", "verified", "origin"}`，键含义同旧 metadata；`topic`、`scene`、`overlay`、`action`、`evidence` **不在** sidecar，以 `.md` 第 2、3 行为唯一来源。

### M1.1 已知例外：`975b2118`（catching_pokemon）
该原子正文有两个 `## ` 标题（"捕捉野生宝可梦"、"判成功要看的证据"），按 memlab 的切法会成两块。转换时唯一允许的正文改动：把第二个标题行 `## 判成功要看的证据` 改为加粗行 `**判成功要看的证据**`（文字不变，只去掉 `#`）。其余 24 个原子无此情况。转换脚本对该改动以显式例外表登记；"正文逐字节相同"的校验对这一行放宽为"除行首 `## ` → `**…**` 外相同"。该原子仍是 `verified=unverified`，其内容修订留给后续实验。

## M2 解析与校验（唯一实现）
新增一个解析模块（位置待 plan 定），提供：
- `parse_atom(path) -> Atom`（uuid、title、topic、scene、overlay、action、evidence、body、verified、origin、source），解析 `.md` 与 sidecar；
- `render_search_text(atom) -> str`：第 1–3 行拼回的检索文本；
- `strip_search_header(chunk_text) -> (header_fields, body)`：把 memlab 返回的块文本拆成标签与正文，供检索结果去标签行。
`scripts/check_knowledge_atoms.py`、`scripts/build_knowledge_queries.py`、`evals/memory_store_recall/knowledge_recall.py::read_library` 与 manifest 快照都改用它；各自不得另写解析。`LibraryAtom.sha256` 取 `.md` 与 sidecar 两个文件字节的联合哈希（先 `.md` 后 sidecar）。

K6 机械校验沿用，增加：第 1 行格式、第 2–3 行字段齐全且取值合法、`.md` 全文仅第 1 行以 `#` 开头、sidecar 与 `.md` 同 uuid、memlab 切块后恰 1 块（用 memlab 公开的切块规则在测试里复算，不 import memlab）。

## M3 转换脚本（一次性）
`scripts/convert_knowledge_atoms.py`：读旧格式，写新格式，**正文逐字节不变**（旧正文去掉第一行标题后即新正文，M1.1 单行除外）。转换前预检整库；再次对已转换库执行时明确报错，保留所有文件原字节。转换后用解析模块复核：25 个原子的 `body` 与转换前 `body`（去标题行）逐字节相同、topic 与标签与旧 metadata 相同。

## M4 MemlabToolPort 知识检索
信封（命名遵守范式，文件放发起方 harness 目录）：
- `FromHarnessToMemlabToolKnowledgeSearchReq{query: str, limit: int, exclude_topics: frozenset[str]}`；
- `FromHarnessToMemlabToolKnowledgeSearchResp{hits: list[KnowledgeHit]}`，`KnowledgeHit{atom_uuid, topic, title, text, score}`，其中 `text` 为旧服务输出口径的标题与正文，去掉两行标签及其新增分隔符。

`MemlabToolPort.knowledge_search(req)`：
1. 调 memlab `knowledge_search`，`limit = req.limit + 余量`（排除 topic 后仍要凑够 `req.limit`；余量取 `max(req.limit, 10)`）。
2. 每个命中：`source_path` 去掉 `.md` 得 `atom_uuid`（须匹配 32 位十六进制，否则丢弃并写 warning 日志（MemlabTool 无 trace 端口），不抛错）；`topic` 取块文本第 2 行解析值，不取 memlab 的 `topic` 字段（它是文件名）；`text` 经 `strip_search_header`。
3. 过滤 `exclude_topics`，截断到 `req.limit`，按 memlab 分数降序。
4. 前置：服务 `search.enabled=true`；`SearchUnavailable`（503）→ 抛具名 `KnowledgeSearchUnavailable`，不兜底、不重试，由调用方走现有"检索失败"路径。
5. 后置：返回条数 ≤ `limit`，无 `exclude_topics` 内的 topic，`atom_uuid` 唯一。

`MemlabMcpTool` 增 `knowledge_import(source_dir)`、`knowledge_search(query, limit)` 两个远端调用，返回 memlab 原生字段的类型化模型（`KnowledgeChunkHit`），不传裸 dict。`FakeMemlabMcpTool` 同步。

## M5 harness 装配
- K-B 期间两种端口并存，K-C 再移除旧字段；知识检索节点（`retrieve_task_knowledge`、`retrieve_knowledge_semantic_memory`、`retrieve_run_knowledge`）改调 `runtime.context.memlab.knowledge_search`，请求里的 `limit` 取 `config.memory.recall_limit`，`exclude_topics` 取评测/运行配置。
- `pokemon_agent/build.py`：K-C 删除 `memory_server_url` 与旧端口构造，K-B 经适配分支提供的 memlab 客户端（`services.memlab_server_url`、`services.memlab_token_env`，由 memory_module_adapter 线引入）。
- 知识导入与可用性：导入由两处完成——评测的 `memlab_instance`（起实例后对按 `knowledge_exclude_topics` 过滤后的成对复制目录调一次 `knowledge_import`；排除在导入侧完成，所以 `exclude_topics` 在检索请求里默认为空）与真实运行前的运维步骤；`build.py` 在探活后只校验 `/health` 的 `knowledge` 为 `available`，否则 fail-fast，不降级为"无知识"，也不在这里导入（否则会把评测已排除的 topic 再导回同一实例）。
- memlab 服务配置：共享文件 `memlab_service.yaml`（仓库根）**保持 `search.enabled: false` 不改**——它同时是 PC0a memory_select 评测的底座，改成 true 会让那些评测依赖 Meilisearch 与向量模型，并改变报告头的 `memlab_config`（用户裁决 2026-11-26）。知识检索所需的 `search.enabled: true` 与 `search.knowledge_index: knowledge-<库哈希前 12 位>`（库变即换索引，避免旧块残留）由 `evals/common/memlab_instance.py` 的参数与启动时的派生配置按需写入；`search.semantic_ratio` 用默认；`MEMLAB_MEILI_MASTER_KEY` 由环境变量给出，配置文件不存密钥。

## M6 删除旧路径
929 之后的保留项即本节删除对象：`MemoryToolPort.recall`、`MemoryCapability`（仅知识检索）、`memory_server.py` 的知识工具、`/eval/spaces`、`eval_services.py` 与 `shared_memory.py` 的知识空间、`pokemon_agent/memory/` 下 `meilisearch_*` 与 `recall.py`。派工前以 929 合入后的 grep 为准。

删除：`MemoryToolPort`（`direct/interface/ports.py`、`direct/interface/__init__.py` 出口）、`mcpclient/memory_local.py`、`mcpclient/memory_tool.py`、`mcp_servers/memory_server.py`、`pokemon_agent/memory/` 下已无引用的模块、`settings/schema/deployment.py` 的 `memory_server_url` 与相关 `config.json` 项、`evals/common/eval_services.py` 中起旧 memory 服务与 `_prepare_memory` 的代码、`shared_memory.py` 的旧知识空间、`scripts/meilisearch_cleanup.py` 与 `tests/_doubles/meilisearch_server.py` 等仅服务旧路径的脚本与替身（以 plan 核对清单为准）。验收：全仓库（不含 `docs/`、`changelog/`、`evals/**/dataset/`）对 `MemoryToolPort`、`memory_server_url`、`memory_server`、`MemoryMcpTool` 零命中。

## M7 评测
- `evals/memory_store_recall/knowledge_recall.py`：`--dataset` 沿用；运行时用 `memlab_instance(base_config, tmp_dir)`（memory_module_adapter 线提供），打开 `search.enabled`，导入 `memory/knowledge_memory/`，对每条查询调 `MemlabToolPort.knowledge_search(limit=5, exclude_topics=…)`，按 `atom_uuid` 打分。黑名单（`blacklist.json`）作为 `exclude`：与旧语义一致，按原子 uuid 过滤命中。
- 数据集新版本 `v<构造日>_knowledge`：查询、标注、关键帧沿用 `v20261125_940_knowledge`，manifest 改为新格式库快照（M2 的联合哈希）。
- 报告口径沿用 K5：开发/验证 Recall@5 与 MRR、E2.5 的 A/B/C 三组、无答案空返回率与最高分分布、hub、各原子被召回次数、正文长度。**旧基线不作对照**。
- 冻结配置段落更新：embedder 为 memlab 的 fastembed `BAAI/bge-small-zh-v1.5`（版本取运行时 fastembed 与其缓存模型的记录值），`semantic_ratio` 取服务配置值，无 `ranking_score_threshold`（memlab 不提供，旧阈值本就不起作用）。

- 实例隔离（用户裁决 2026-11-26）：保持适配 spec D1 的“每样本一个 memlab 实例”（独立数据目录与索引），不共用预热实例。知识召回评测的实例打开 `search.enabled`，动态记忆评测仍关闭。每样本重复启动 Meilisearch、加载 fastembed 模型、导入 25 个原子；K-D 实测单样本冷启动耗时并写入记录，只作成本事实，不作门槛。

## M8 记录
迁移前后各一份实验记录写入 `docs/experiment/原子知识写法/`：`02_迁移到memlab基线.md`（新基线数字与 memlab 现状下的 hub 分析）。旧 00、01 保留为历史，不改写。

## M9 不改 memlab 的边界与升级通道
本项只调用 memlab 已有的 `knowledge_import`、`knowledge_search`。若验收发现需要 memlab 增加（例如 `exclude_topics` 参数、按 uuid 清空索引），在验收消息里列成"对 memlab 的请求"，由用户裁决；不在本项内改。

## M10 停止条件（派工模板）
**立即停：** 需要改 memlab 仓库；memlab 对 `.md` 之外的文件或 sidecar 有副作用；`knowledge_search` 不返回 `source_path`；发生 M1.1 以外的原子正文变更；需要真实模型调用（Haiku 等）；非 loopback 外连；超出允许清单；需要删除文件。
**记录后继续：** 首次检索的模型加载延迟；个别检索超时（记名称与次数）。

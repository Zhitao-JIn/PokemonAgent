# 知识检索迁移到 memlab · plan

日期 2026-11-26。依据 intent.md、spec.md（M1–M10）。K-A 已合入并补登为 943（主 session 回执 d0ecfdf）。K-B 至 K-E 待派发、取号。

## 检查点
| 检查点 | 内容 | 依赖 | 执行方 |
|---|---|---|---|
| K-A（943） | 新原子格式：解析模块、转换脚本、校验器；转换 25 个原子；各读取方改用解析模块；旧 `meilisearch_documents` 暂时读新格式（旧路径仍可跑，直到 K-C 删除） | 无 | gpt 或新会话 |
| K-B | memlab 知识检索接入：`MemlabMcpTool` 两个调用、`MemlabToolPort.knowledge_search`、信封、`FakeMemlabMcpTool`；`memlab_service.yaml` 打开检索与按库哈希的 `knowledge_index`；`build.py` 启动导入；三个检索节点改调新端口，三层 runtime 并存 `memory` 与 `memlab`（过渡） | K-A 合入，main 包含 929 所在适配分支 | gpt |
| K-C | 将现有评测入口切到 memlab 后，删除旧路径：`MemoryToolPort`、`memory_server`、旧评测服务、`memory_server_url` 配置与相关测试替身（M6）；零命中检查 | K-B | gpt |
| K-D | 评测迁移与新基线：`knowledge_recall` 起 `memlab_instance`；新数据集版本；新基线评测；`02_` 实验记录 | K-C | 新会话（评测）+ 设计 session 验收 |
| K-E | 独立复核：新会话只读 spec，在 memlab 上核对"每原子一块、正文逐字节、排除 topic、失败路径"；用户本机全量；合入 | K-D | 新会话 |

合入顺序为 K-A → main 包含 929 所在适配分支 → K-B → K-C → K-D → K-E。同一分支串行；基线取合入时的 main。

## 943（K-A）验收与合入

- 执行分支 `codex/knowledge-memlab`，派发起点 `e12320e`。实现 `97b9a9d`（父提交 `4bd6fc6`），M1 `307731a`，M2 `31007ea`。编号按主 session 回执事后补登。
- 全量测试于用户本机 Windows 11 的隔离工作树运行，使用项目根 `.venv` 的 Python 3.12.10 和 pytest 9.1.1，由 Codex 执行。JUnit `.worktrees/knowledge-memlab/.out/ka-final.xml` 的 `testsuite` 属性为 `tests=3205`、`failures=0`、`errors=0`、`skipped=73`、`time=136.027`、`timestamp=2026-11-26T11:14:49.193247+01:00`，即 3132 通过。
- `feat/memlab-adapter` 整体合入时，在该分支的 M1 核对与 943 共有的 7 个路径，处理内容冲突，验证临时知识库成对复制、topic 排除及相关测试。路径清单见 2026-11-26 台账“未做”。

## 允许清单（按检查点；精确路径在派工前按当时 main 核对，增减须先报）

### K-A
- 新增：`pokemon_agent/schemas/memory/datastore/knowledge_atom.py`（Atom 模型）、解析模块（`pokemon_agent/knowledge/atom_format.py`，位置待设计审定）、`scripts/convert_knowledge_atoms.py`
- 修改：`scripts/check_knowledge_atoms.py`、`scripts/build_knowledge_queries.py`、`evals/memory_store_recall/knowledge_recall.py`（`read_library`）、`pokemon_agent/memory/meilisearch_documents.py`（暂改读新格式）、`pokemon_agent/schemas/memory/datastore/knowledge.py`
- 读取与复制：evals/common/eval_services.py 按 topic 排除并成对复制；evals/agent_goal_run/dataset/loader.py 经共享解析器核验 topic；同步 tests/_doubles/knowledge.py、tests/memory/test_pc_knowledge_recall.py、tests/evals/agent_goal_run/test_long_knowledge_atom.py 及同类直接消费方。验收覆盖旧服务入口、配对完整性、排除 topic 和提示词文本。旧 940 manifest 保留原哈希。
- 转换：`memory/knowledge_memory/*.md`（25 个，改为新格式）；新增 25 个 `*.meta.json`
- 测试：`tests/scripts/test_check_knowledge_atoms.py`、`tests/memory/test_meilisearch_documents.py`、新增 `tests/knowledge/test_atom_format.py`、`tests/scripts/test_convert_knowledge_atoms.py`
- 数据集：不改旧版本；manifest 重建放 K-D。
- 验收：转换前后正文逐字节相同（脚本内断言 + 独立复算；唯一例外 spec M1.1：`975b2118` 的第二个标题行）；25 个原子用 memlab 切块函数复算恰 25 块；`check_knowledge_atoms.py` 通过；JUnit。

### K-B
- 新增：`pokemon_agent/mcpclient/memlab_knowledge.py`（或并入 `memlab_tool.py`）、信封 `FromHarnessToMemlabToolKnowledgeSearch{Req,Resp}.py`、`KnowledgeHit` 模型
- 修改：`pokemon_agent/mcpclient/memlab_tool.py`、`memlab_local.py`、`pokemon_agent/direct/interface/ports.py`（`MemlabToolPort.knowledge_search`）、三个检索节点文件、`pokemon_agent/build.py`、`memlab_service.yaml`、`tests/_harness_fixtures/memlab.py`（Fake）
- 测试：`tests/mcpclient/memlab_tool/test_knowledge.py`（新增）、三个检索节点的现有测试
- 验收：`FakeMemlabMcpTool` 下的行为测试（过滤、截断、`KnowledgeSearchUnavailable`、非法 `source_path` 丢弃）；起真实 memlab 进程的一次冒烟（本机，无模型：只用 embedder 与 Meilisearch）。

### K-C
- 现有知识评测入口与剩余调用方先切到 memlab，再移除依赖；K-D 负责新快照、运行与报告。删除与修改清单按 spec M6，派工前用 `grep` 核对全仓库引用点，逐文件列入。

### K-D
- 新增：`evals/memory_store_recall/dataset/v<构造日>_knowledge/` 全套（README、manifest、queries、blacklist、keyframes.json、keyframes/*.state ×12）
- 修改：`evals/memory_store_recall/knowledge_recall.py`、`evals/memory_store_recall/knowledge_sweep.py`（如需）、`evals/common/memlab_instance.py`（如需开检索，仅在 memory_module_adapter 已提供的基础上增配置，不改行为）
- 文档（设计 session 在验收后单独提交，不在执行方清单）：`docs/experiment/原子知识写法/02_迁移到memlab基线.md`、`docs/knowledge_recall/progress.md`
- 验收：新基线评测一次；对 A/B/C 三组、无答案分数分布、hub、各原子召回次数逐项报告；不与旧基线比较，只列事实。

## 与 memory_module_adapter（926–930）的接口
- 本项依赖其 `MemlabToolPort`、`MemlabMcpTool`、`memlab_instance`、`services.memlab_server_url`；929 已在适配分支验收。K-B 在主线含有这些依赖后派工。
- 共享文件逐个求交，由主 session 判定；`pokemon_agent/direct/interface/ports.py`、`harness/*runtime.py`、`build.py` 为高冲突点。
- 其 spec 里"静态知识：不变"一行，需要在其文档里更新为"由 memlab 提供"（由其设计会话改，本线只在验收消息里提示）。

## 用户侧
- 迁移结束后：本机全量测试；重启服务；旧 Meilisearch 索引清理（旧 `meilisearch_cleanup.py` 在 K-C 删除前先 dry-run 再 `--apply`）；实验恢复（E2-2、E2-3 由用户另行指派）。
- 本线中途不要求用户抽检原子（正文不变）；K-A 的"正文逐字节相同"由机械校验保证。

## 风险登记
| 风险 | 处理 |
|---|---|
| memlab 不返回 `source_path` 或字段变动 | M10 立即停；列请求 |
| 旧索引残留 | `knowledge_index` 随库哈希命名 |
| fastembed 与旧 embedder 数字不同 | 不对照；新基线 |
| 929 延期 | K-B 之后依赖链整体后移；K-A 可先合入 |
| 转换脚本改错正文 | 逐字节断言 + 独立复算 + 25 块复算 |

## 提交与合入
同 E2-1：验收后用 git 底层命令在分支提交；合入走 M1/M2（先暂停主线，tag、M1、M2、docs 各带旧值 CAS）；合入后重启 memory 服务。

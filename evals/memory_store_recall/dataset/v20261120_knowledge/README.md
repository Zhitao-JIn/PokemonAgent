# 知识库检索基线 v20261120_knowledge

从 26 个样本冻结 47 条查询，其中 run 26 条、task 21 条。来源为
`agent_goal_run` 的 `v20261028_short_frozen`（20）、`v20261028_mid`（5）和
`v20261028_long`（1）。run 用样本整体目标，task 逐条用
`goals[*].tasks[*].goal`。中期档仅冻结 episode 目标，长期档仅提供 run 目标。
`v20261021_retest5` 的原始记录缺少 `tier` 和 `goals`，本版排除。

构造脚本校验来源存档的 SHA-256，通过 PyBoy 加载每个样本的 `start`，
直接读起点观测。每条 `query_text` 由运行期共用的 `build_knowledge_query` 生成。
同一样本的各条 task 查询共用同一帧，缺少地图观测时 `map_id` 为 `null`。
关键帧层留到后续检查点。CP0 每条查询使用同一份 15 原子全库，
`excluded_topics` 全空，包括源长样本中原本排除了 `map_connections` 的那一行。

标注依据起点、目标、成功判据、可行行为、rubric 与现有原子。缺少该原子容易选错
动作、对象、路线或成功判据时标 `must`；有帮助、但可从当前画面直接看出或仅在
备选分支用到时标 `helpful`。库中缺少的具体机制或证据单列在 `gaps`。
标注先于检索结果。快照以 frontmatter 中的 UUID 为键，对完整文件字节做
CRLF → LF 后求 SHA-256。CLI 在启动服务前逐项核对快照。

```plantuml
@startuml
start
:校验样本起点与库快照;
:读取起点观测并生成查询;
:按 query_id 合并人工标注;
:在隔离库逐条检索 top 5;
:计算指标并写 JSON 报告;
stop
@enduml
```

```plantuml
@startuml
component "构造脚本" as build
component "知识检索求解器" as solver
component "隔离 memory MCP 服务" as memory
database "样本 + start 存档" as samples
database "人工相关性与缺口标注" as labels
database "queries.jsonl + manifest.json" as dataset
database "知识库 Markdown" as library
artifact "JSON 评测报告" as report
samples --> build
labels --> build
library --> build
build --> dataset
dataset --> solver
library --> memory
solver --> memory : query_text + limit
memory --> solver : 有序 UUID 与正文
solver --> report
@enduml
```

## 复跑

在 worktree 根运行以下 PowerShell 命令。先取消设置 `MCP_MEMORY_SERVER_URL`。
模型已缓存时，`FASTEMBED_CACHE_PATH` 可指向现有缓存，`HF_HUB_OFFLINE=1` 可用于离线执行。

```powershell
$python910 = '../../.venv/Scripts/python.exe'
$dataset910 = 'evals/memory_store_recall/dataset/v20261120_knowledge'
$scratch910 = (New-Item -ItemType Directory -Force .pytest_tmp_910).FullName
$env:TEMP = $scratch910
$env:TMP = $scratch910
& $python910 -B -m evals.memory_store_recall.knowledge_recall --dataset $dataset910 --knowledge-source memory/knowledge_memory --output .pytest_tmp_910/knowledge_recall.json
```

重建时，`--annotations` 可传已有的 `queries.jsonl`，脚本只读人工标注字段。
使用 manifest 中的 `built_at` 可逐字节复现同一 HEAD 的产物。
省略 `--annotations`、`--manifest` 与 `--built-at` 可单独生成客观字段。

```powershell
$builtAt910 = & $python910 -B -c 'import json, sys; from pathlib import Path; print(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["built_at"])' "$dataset910/manifest.json"
& $python910 -B -m scripts.build_knowledge_queries --scratch .pytest_tmp_910/build --annotations "$dataset910/queries.jsonl" --built-at $builtAt910 --output .pytest_tmp_910/queries.jsonl --manifest .pytest_tmp_910/manifest.json
```

本入口只调用 memory MCP 的 `recall`。原有 `solver.py` 的写入与读回评测保留。
Recall@5 先对每条查询计算命中 `must` 的比例，再对可评分查询取平均。
MRR 同样对可评分查询取平均，首个 `must` 的名次取倒数，未命中为 0。
纯缺口、只有 `helpful` 或没有相关原子时，两项分数为 `null`，并保留该查询的
正文长度和 hub 观测。部分缺口只计现有 `must`，同时报告缺口文本和数量。
块长度为 top-5 正文的 Unicode 字符数之和，分隔符省略。
Hub 率以组内全部查询为分母，同率按 UUID 排序。topic 分组按金标原子的
frontmatter topic，允许一条查询进入多个组；该组分数只计该 topic 的 `must`，
长度与 hub 使用每条查询的完整 top-5。无金标 topic 的缺口仍计入总体与分层。

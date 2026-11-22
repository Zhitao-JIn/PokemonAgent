# 知识检索评测 v20261122_knowledge

从 910 的三个冻结来源继承 26 个样本、47 条查询。短程
`v20261028_short_frozen` 有 20 个样本，中程 `v20261028_mid` 有 5 个，长程
`v20261028_long` 有 1 个。分层为 run 26、task 21、keyframe 0。构造脚本通过
PyBoy 从各样本的起点存档取帧，对 run 使用整体目标，对 task 使用该 task 的目标。
两层都使用运行期共用的 `build_knowledge_query`。与 910 逐行核对后，ID、来源、
query_text、起点场景和目标均一致。

## 标注与排除

逐条对照起点、目标和成功判据，使用 911 迁移后的原子正文及
`scene`、`overlay`、`action`、`evidence` 重标。直接决定动作、对象、路线或
成功证据的原子标为 `must`。通用操作、可选分支和辅助定位标为 `helpful`。
缺少的机制或证据写入 `gaps`。冻结后有 17 条查询记录了 21 项缺口，
910 有 15 条查询记录了 18 项。所有标注在检索前冻结。

| 类别 | 判定 | 数量 |
| --- | --- | ---: |
| 专名 | 一个 must，且查询与原子共享游戏专名或界面字面 | 9 |
| 改写 | 一个 must，查询通过不同措辞指向同一机制 | 32 |
| 无答案 | 零个 must，可含辅助原子或库缺口 | 1 |
| 变长 | 至少两个 must | 5 |

`category_literal` 保存人工选定的专名证据。校验核对 must 数及该字面是否同时
出现在查询和 must 原子中。是否属于游戏专名或界面字面由标注决定。

黑名单使用完整的 `<dataset>/<sample_id>` 范围。当前命中
`v20261028_mid/mid_walk_to_pallet/run` 的地图连接原子被从返回和金标移除，
该查询失去唯一 must，因此两项排名分数为 `null`。其余两项指向
`v20261021_retest5`，属于后续数据集的范围。短程数据集中同名样本沿用本版的
数据集 ID，黑名单不会按名称扩展范围。排除后的命中保持原顺序并重算排名。
无答案指标按原始类别计算，黑名单移除最后一个 must 的查询只退出评分分母。

manifest 对 15 个原子的完整字节做 CRLF → LF 后取 SHA-256，键来自 frontmatter
UUID。评测 CLI 在起服务前校验快照。旧版 manifest 与迁移后的 15 个哈希均不匹配。

```plantuml
@startuml
start
:用 PyBoy 读样本起点;
:按 query_id 合并人工标注;
:校验类别、库快照和黑名单;
:冻结数据集;
:用低阈值获取单次评分报告;
:离线滤分并重算指标;
stop
@enduml
```

```plantuml
@startuml
database "样本与起点存档" as samples
database "人工标注、黑名单和知识原子" as labels
component "构造脚本" as build
database "冻结 queries、manifest、blacklist" as dataset
component "知识检索求解器" as solver
component "Memory MCP" as memory
artifact "逐查询评分、延迟和返回分数" as report
component "离线阈值扫描" as sweep
artifact "曲线和分数倒挂查询" as curve
samples --> build
labels --> build
build --> dataset
dataset --> solver
solver --> memory : query_text 与 top 5
memory --> solver : 有序命中与 rankingScore
solver --> report
report --> sweep
sweep --> curve
@enduml
```

## 重建

从 worktree 根执行。输出产物要求使用新路径。固定 manifest 的 `built_at`，
在同一 HEAD 可重现查询、manifest 与黑名单。

```powershell
$python913 = '../../.venv/Scripts/python.exe'
$dataset913 = 'evals/memory_store_recall/dataset/v20261122_knowledge'
$builtAt913 = & $python913 -B -c 'import json, sys; from pathlib import Path; print(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["built_at"])' "$dataset913/manifest.json"
& $python913 -B -m scripts.build_knowledge_queries --scratch .pytest_tmp_913/rebuild-rom --dataset .pytest_tmp_913/rebuilt --annotations "$dataset913/queries.jsonl" --blacklist "$dataset913/blacklist.json" --built-at $builtAt913
```

## M-CP4 本机采分与离线扫描

在 Meilisearch 开发集配置中将 `memory.ranking_score_threshold` 设为采分下界
（例如 `0.30`），确保本机服务与模型可用，取消设置
`MCP_MEMORY_SERVER_URL`，再运行一次 recall CLI。评测读取数据集内的
`blacklist.json`，也可用 `--blacklist` 指定文件。

```powershell
$python913 = '../../.venv/Scripts/python.exe'
New-Item -ItemType Directory -Force .pytest_tmp_913 | Out-Null
& $python913 -B -m evals.memory_store_recall.knowledge_recall --output .pytest_tmp_913/recall.json
& $python913 -B -m evals.memory_store_recall.knowledge_sweep --report .pytest_tmp_913/recall.json --output .pytest_tmp_913/sweep.json
```

在线报告含 Recall@5、MRR、返回条数、无答案统计、正文长度、hub、缺口和延迟。
延迟按毫秒，以线性插值计算 P50/P95，服务未预热时首条 recall 的时间可能含初次索引同步。
每条结果保留通过排除的命中及其分数，并记录排除前的分数顺序用于单调性检查。
离线扫描按分数 ≥ 阈值过滤已采集的前五项，每 0.05 扫描一次 0.30–0.70。
缺分数项从扫描候选移除并单列计数。诊断跳过缺分数项，检查其余分数是否非递增。
服务端若在首个低分项处停止返回，后续候选不可见，离线曲线和单调性检查只覆盖
采到的结果。917 扩到至少 100 条后，在开发集校准，再在验证集和后续内容批复核。

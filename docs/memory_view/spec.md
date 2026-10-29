# spec —— 711：规划读取视图接口（无行为变化）＋ 记忆接口的目录与展开

> **作废（2026-10-29）**：视图接口方案被 `docs/memory_read_unify/`（统一读取，713a、713b）取代，本文不再执行；仅留作历史记录。


> 编号 711。是渐进记忆（699、700）的前置步骤。每个任务一个 worktree；执行方不提交；删除由用户做。
> 依据：`docs/eval/long_tasks/intent.md`；`docs/memory_view/`（本文件）；记忆记录的 `index`（`MemoryIndex`：headline、keys、evidence）与 `pointers` 已存在，由摘要 brain 产出（`brain.py` 校验）。

## 一、要解决的问题

规划与派发的读取点现在各自直接调用 `recall`，各自决定条件与上限，且"全读索引"靠 `limit=10**6` 实现。渐进记忆要替换其中的读取方式，所以先把读取收敛到**同一个视图接口**，第一个实现与现在的行为逐字节一致。

现有读取点（已核对）：
- `pokemon_agent/harness/run/perceive/read_plan_context.py`：`_read_details`（本 run 全部 episode 正文）、`_read_run_index`（过往 run 的 `RunMemory`）；
- `pokemon_agent/harness/episode/perceive/retrieve_episode_index.py`：`retrieve_episode_index`；
- `pokemon_agent/harness/episode/act/dispatch_task.py`：`_task_index`（任务派发时的 task 索引）；
- `pokemon_agent/harness/episode/perceive/retrieve_task_memories.py`、`pokemon_agent/harness/task/perceive/retrieve_act_memories.py`：task 与 act 记忆读取；
- 知识类读取（`retrieve_knowledge_semantic_memory.py`、`run/perceive/retrieve_run_knowledge.py`）**不在本任务范围**，保持原样。

## 二、决定

| 编号 | 决定 |
|---|---|
| D1 | 新增 `pokemon_agent/harness/memory_view/`：`interface.py` 定义 `PlanningMemoryView`（协议），方法返回**与现在完全相同的类型**（`EpisodeMemory`、`RunMemory`、`TaskMemory`、索引行列表）。方法至少包括：`run_episodes(run_id)`、`run_index()`、`episode_index(run_id, ...)`、`task_index(episode_id, ...)`、`task_memories(...)`、`act_memories(...)`。每个方法的参数与现在的调用参数一一对应，不改变语义 |
| D2 | 第一个实现 `FullIndexView`：把现有调用点里的 `recall` 条件与上限**原样**搬进去（`runs=all`、`run_id`、`episode_id`、`limit=10**6` 等），不改任何条件 |
| D3 | 读取点改为通过视图取数据：视图由 runtime 注入（与现有 `Runtime[...]` 注入方式一致），调用点不再直接构造 `recall` 请求。`read_plan_context`、`retrieve_episode_index`、`dispatch_task._task_index`、`retrieve_task_memories`、`retrieve_act_memories` 五处 |
| D4 | **金标测试**（必须）：在固定的合成数据上，记录改动前后所有 `recall` 请求（`query`、`conditions`、`limit`、调用顺序）与返回条目，逐条相同。测试文件名：`tests/harness/memory_view/test_full_index_golden.py`，数据全部合成，不起模拟器 |
| D5 | 不改写入格式（`memorize`、记录 schema 不动）；不改 `MemoryIndex`；不改 MCP 服务端（本任务不新增 `index`、`expand` 口，那是 699/700 的范围） |
| D6 | 审计 `pokemon_agent/schemas/harness/communication/` 下 `FromHarnessToMemoryToolQuery*`、`FromHarnessToMemoryToolStore*`（除 Recall、Memorize 外）：`git grep` 找调用方；**无非测试的调用方则列入"需要用户删除"清单**，有调用方则停下汇报，不删 |
| D7 | 允许范围：`pokemon_agent/harness/memory_view/`（新）、上面五个读取点（只改取数据的方式）、`pokemon_agent/build.py` 与 runtime 装配（注入视图）、依赖的已有测试与夹具（只改依赖部分）、`tests/harness/memory_view/`（新）、`CHANGELOG.md`。不改 `pokemon_agent/mcp_servers/`、`pokemon_agent/memory/`、`pokemon_agent/brain/`、`pokemon_agent/prompt/`、`evals/`、数据集、`docs/`（除本 spec） |

## 三、验收

- 全量基线（预期 `tests=2952` 左右，以实测为准，`failures=0`、`errors=0`、`skipped=72`）；最终同口径；**现有断言一条都不改**；金标测试通过。
- 守卫四条 `[ OK ]`；ruff 三项；两种 `git diff --stat` 逐行一致；`CHANGELOG.md` 顶部新增 711 条目（五段）。
- `git grep` 复查：五个读取点中不再出现直接的 `recall(` 调用（`pokemon_agent/harness/` 下除视图实现外），贴输出。
- 汇报含：`FullIndexView` 与改动前每个读取点的 `recall` 请求对照表；D6 的审计结果与"需要用户删除"清单；`task_index` 的索引来源核实结论（task 层的 `index.headline`、`keys` 是否有值）。

## 四、不做

- 不实现渐进展开（那是 700）；不设计检索单元的提示词（那是 699）；不改 MCP 口（699 定义 `index`、`expand`）；不改数据集与冻结种子；不改评测。

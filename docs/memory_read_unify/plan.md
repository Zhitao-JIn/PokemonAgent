# plan —— 统一目标与读取收敛：执行顺序、文件交集、编号台账

> 依据：`docs/memory_read_unify/intent.md`（已确认）。各任务的执行细则在对应 spec，本文只管顺序、交集、编号、回退与合入。
> 台账编号（`.coordination/ledger.md`）与 spec 文件名的对应见第四节。

## 一、角色

- 设计侧：写 spec、派发、验收、提交、维护台账与本文。
- 执行方：每个检查点按 spec 改代码、写测试、写 CHANGELOG 条目（用派发消息给定的编号）、汇报后停下。不提交。
- 用户：确认费用（本链无真实模型调用，无需确认）、在本机建 worktree 与合入分支、决定删除。

## 二、两条线与依赖

**线 A（独立，先合）**：712a（world reset 精简）。分支 `feat/world-reset-slim`，基线 main（docs 提交之后的那一个）。它改 `harness/run/run_entry.py`、`harness/run/harness.py`，与线 B 有文件交集，因此**必须先于线 B 合入**。

**线 B（串行，单分支）**：分支 `feat/memory-read-unify`，基线为线 A 合入后的 main。按下列顺序，每步一个检查点、一个提交、验收后再放行下一步：

| 序 | 台账号 | 任务 | spec | 前置 |
|---|---|---|---|---|
| B1 | 713 | 712b-Ⅰ 存盘字段改名与新增 | `spec_712b1.md` | 线 A 合入 |
| B2 | 714 | 713a memory 服务端 index、expand、幂等写入（只加不删） | `spec_713a.md` | B1 |
| B3 | 715 | 713b 读取收敛（select_expansion 固定实现、三层迁移、删 output.memory、recall 收缩） | `spec_713b.md` | B2 |
| B4 | 717 | 700 渐进实现（渐进版 select_expansion、下钻、预算终止、trace 账） | `docs/progressive_memory/spec.md` | B3 |
| B5 | 716 | 712b-Ⅱ 统一 Goal、PlanEntry、读取命名、eval_ 前缀（纯改名） | `spec_712b2.md` | B4 |

线 B 与其它任务的关系：709、708、710 不在本链，但 708 的新文件与本链无交集（已核对：`evals/agent_short_goal_run/oracle/runner.py` 仅 712a 改 `reset` 调用），可并行；709 与 B5 有交集（样本里的字段名），**709 排在 B5 之后**，或由 709 的执行方在 B5 合入后再开工。

## 三、检查点与核对点（设计侧验收用）

每个任务的检查点见其 spec 第三节。验收时设计侧额外核对：

- 712a：`git grep` 中 `start_task`、`start_task_for`、`_task_for`、`FromHarnessToGameToolResetReq`、`_Task` 在 `pokemon_agent/`、`evals/`、`scripts/`、`tests/` 下为 0（用户待删文件除外）。
- 713（B1）：`RunMemory.campaign_id` 默认 `"default"`；`ActMemory.task_goal_id` 在 `store_step_episode_memory` 盖章；`write_run_memory` 账仍能被 `parse` 解析；提示词渲染逐字不变。
- 714（B2）：`recall` 各分支无改动（diff 统计）；`index`、`expand` 的 MCP 工具注册表为四个；幂等写入只对 run、episode 生效。
- 715（B3）：金标测试通过；已知差异 X1–X4 逐条有测试；`harness/` 下 `memory.recall(` 只剩两处知识检索；`_task_index`、`TaskInput.task_index`、`output.memory` 为 0；固定策略不写新账。
- 717（B4）：渐进路径有预算、终止、失败、下钻的合成测试；固定路径的 715 金标仍通过；提示词经边界守卫与泛化 lint。
- 716（B5）：渲染金标逐字不变；`Task`、`GoalEntry`、`TaskEntry`、`entry_identity` 残留为 0；dispatch 不再改写目标 id 有测试。

## 四、台账编号与 spec 对应

| 台账号 | 任务 | spec 文件 | 分支 |
|---|---|---|---|
| 712 | 712a world reset 精简 | `spec_712a.md` | `feat/world-reset-slim`（线 A） |
| 713 | 712b-Ⅰ 存盘字段 | `spec_712b1.md` | `feat/memory-read-unify` |
| 714 | 713a 服务端 index、expand | `spec_713a.md` | 同上 |
| 715 | 713b 读取收敛 | `spec_713b.md` | 同上 |
| 716 | 712b-Ⅱ 纯改名 | `spec_712b2.md` | 同上 |
| 717 | 700 渐进实现 | `docs/progressive_memory/spec.md` | 同上 |

台账登记时间：2026-10-29。空号规则：任务作废时编号留空，不回收。

## 五、文件交集（派发前核对，依据各 spec 第四节"允许范围"）

- 线 A 与线 B：交集为 `pokemon_agent/harness/run/run_entry.py`、`pokemon_agent/harness/run/harness.py`、`tests/` 下 world 相关夹具。→ 线 A 先合，线 B 基线取合入后的 main。
- B1 与 B2：`pokemon_agent/schemas/memory/`、`pokemon_agent/memory/recall.py` 有交集（B2 在 B1 之上加）。→ 串行。
- B2 与 B3：`memory/recall.py`、`mcp_servers/memory_server.py`、`mcpclient/memory_*.py`、`direct/interface/ports.py`。→ 串行，B3 收缩 B2 刚加的东西之外的 recall。
- B3 与 B4：`harness/` 三层 perceive、`memory_reads.py`。→ 串行。
- B4 与 B5：几乎全部 `harness/`、`prompt/`、`schemas/harness/`。→ 串行，B5 最后。
- 本链与 CHANGELOG.md：各检查点都在顶部插条目。→ 同分支串行，无冲突；若与线 A 合并冲突，按第二点七节规则保留两边、按编号排序。

## 六、回退

- 每个检查点一个提交；回退用 `git revert <提交>`，不重写历史。
- 线 A 与线 B 分别可独立回退；线 B 的 B1 回退会使 B2 以后失效，需整链一起回退（按 B5、B4、…、B1 的顺序 revert）。
- 线 B 的存盘格式变化（B1）发生在冻结种子之前，回退不涉及已冻结数据。

## 七、PR 组织

- 线 A：一个分支，一个提交（712 的检查点为单一任务，spec 第三节 CP1–CP4 各一个提交；若执行方按检查点提交，则为多个）。
- 线 B：一个分支 `feat/memory-read-unify`，按 B1 至 B5 的检查点顺序逐个提交；合入主线时用 merge，不 rebase。
- 合入顺序：线 A → 线 B（B 基线取线 A 合入后的 main）。

## 八、合入后遗留清单（另案，不并入本链）

- 697b：`docs/spec/memory/API.md`、`tools/SPEC.md`、`build/SPEC.md`、`DATAFLOW.md`、`memory/PORTS.md` 等活文档同步到新接口（713 之后）。
- 714（台账另编号，待定）：campaign 层落地（`plan_campaign`、campaign 层 `PlanEntry` 表、`run_goal_id`、冻结开关）。
- 701、703：评测数据重生成、冻结与 tier 解耦（等 709、710）。
- 旧文档的删除与标注：`docs/memory_view/spec.md`、`docs/handoff/memory_read_simplify.md`（已加作废或取代提示，是否删除由用户决定）。
- 需要用户删除的文件（执行方不删，合入后由用户处理）：`pokemon_agent/schemas/harness/communication/FromHarnessToGameToolResetReq.py`（712）、`pokemon_agent/brain/interface/domain/task.py`（716）、`pokemon_agent/schemas/harness/domain/goal_entry.py` 与 `task_entry.py`（716）、只测被删接口的整份测试文件（各 spec 列出）。

## 九、耗时

未估算。以执行方实际汇报为准，设计侧在台账的状态列记录实际开始与结束时间。

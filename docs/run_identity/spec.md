# 记录身份与跨 run 隔离（L2）spec

修订：2026-11-12。依据 `intent.md`。

## D1 存在性探针
`MemoryToolPort` 新增 `run_exists(req: RunExistsReq) -> RunExistsResp`（`exists: bool`）。判据：库里**任意一条**记录（act / task / episode / run 任一 kind）的 `run_id` 等于请求值。不靠 `index`——`index({"run_id": x})` 只列 episode 行，run 中途崩溃只留下 act / task 行时探不到。
实现：`MemoryCapability.run_exists` 用 `store.filter({"run_id": rid})` 取非空即真；MCP 记忆服务新增同名 tool；`memory_tool`（适配层）与本地直连实现同步。契约：run_id 非空（precondition，assert）。

## D2 具名错误与守卫
`RunIdConflict(run_id)` 放 `pokemon_agent/errors.py` 的 `AgentError` 子类（编排层词汇）。守卫放在 run 入口（`harness/run/run_entry.py`），**在第一次写记忆、写 trace 之前**调用 `memory.run_exists`；为真则 raise。不吞、不重试、不回退。
评测入口（`evals/agent_goal_run/solver/runner/one.py`、`evals/dataset/brain_choose/build/collect.py`）本来就传唯一 run_id，不改。

## D3 完整路径判重
`MemoryCapability.memorize` 的判重键：run → `{run_id}`；episode → `{run_id, episode_id}`；task → `{run_id, episode_id, task_id}`（`store.filter` 多键 AND）。`existing` 语义不变。

## D4 单调性键
`_check_step_monotonic` 的键由 `episode_id` 改为 `(run_id, episode_id)`；`_step_max` 缓存键同步。

## D5 补读与工作集读取
`read_child_memory` 的 `match` 与 `read_working_set` 增加 `run_id` 约束：`absorb_task`、`absorb_episode` 的补读 `match` 额外要求 `row.run_id == state.run_id`；`read_working_set` 增加必传形参 `run_id`，过滤后再 `expand`。`index` 的单键契约不变。`read_prior_siblings` 用的是 `campaign_id` 背景读取，不动。

## D6 不兼容
旧库不迁移；P-2：不加兼容回退。

## 验收口径
- 同名 run 二次启动：抛 `RunIdConflict`，库内记录数不变，无新 trace 事件。
- 崩溃遗留（只有 act / task 行）同样被探到。
- 两个 run 在同一库、手工构造相同 episode_id / task_id：判重互不吞、补读互不串。

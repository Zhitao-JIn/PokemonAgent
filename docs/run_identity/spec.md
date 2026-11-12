# 记录身份与跨 run 隔离（L2）spec

修订：2026-11-12。依据 `intent.md`。

## D1 存在性探针
`MemoryToolPort` 新增 `run_exists(req: FromHarnessToMemoryToolRunExistsReq) -> FromHarnessToMemoryToolRunExistsResp`（`run_id: str`；`exists: bool`），信封文件放 `pokemon_agent/schemas/harness/communication/`，与 `FromHarnessToMemoryToolIndexReq` 同级、同出口。判据：库里**任意一条**记录（act / task / episode / run 任一 kind）的 `run_id` 等于请求值。不靠 `index`——`index({"run_id": x})` 只列 episode 行，run 中途崩溃只留下 act / task 行时探不到。
实现：`MemoryCapability.run_exists` 用 `store.filter({"run_id": rid})` 取非空即真；MCP 记忆服务（`mcp_servers/memory_server.py`）新增同名 tool，信封形态同 `index`；`MemoryMcpTool`（`mcpclient/memory_tool.py`）与 `MemoryTool`（`mcpclient/memory_local.py`，构造签名不变）同步；实现 `MemoryToolPort` 的测试替身补同名方法（恒返回 False，除非用例要测守卫）。契约：run_id 非空（precondition，assert）。

## D2 具名错误与守卫
`RunIdConflict(run_id)` 放 `pokemon_agent/errors.py` 的 `AgentError` 子类（编排层词汇）。守卫放在 `harness/run/run_entry.py` 的 `run_run`：入口 assert 之后、`try` 与 `deps.game.reset()` 之前（避开 `except` 里的 fallback 记忆写入与 RUN_ERROR，保证守卫失败时库与 trace 都无新增），调用 `memory.run_exists`；为真则 raise。不吞、不重试、不回退。
评测入口（`evals/agent_goal_run/solver/runner/one.py`、`evals/dataset/brain_choose/build/collect.py`）本来就传唯一 run_id，不改。

## D3 完整路径判重
`MemoryCapability.memorize` 的判重键：run → `{run_id}`；episode → `{run_id, episode_id}`；task → `{run_id, episode_id, task_id}`（`store.filter` 多键 AND）。`existing` 语义不变。

## D4 单调性键
`_check_step_monotonic` 的键由 `episode_id` 改为 `(run_id, episode_id)`；`_step_max` 缓存键同步。

## D5 补读与工作集读取
`index` 的单键契约不变；凡以 `episode_id` 或 `task_id` 单键读 `index` 的读取点，读回后**在调用侧按 `run_id` 过滤**（`index` 行自带 `run_id`），不再把"id 全局唯一"当前提：
- `read_working_set(memory, scope, *, run_id)`：`run_id` 必传形参，过滤后再 `expand`（`leave_chapter`、`retrieve_task_memories`、`retrieve_act_memories`、`read_plan_context` 同步传入）。
- 补读：`absorb_task`、`absorb_episode` 的 `read_child_memory` 的 `match` 额外要求 `row.run_id == state.run_id`。
- 兜底读：`episode_done/fallback.py`、`task_done/fallback.py` 读 `index` 后同样按 `run_id` 过滤（`summarize_run/fallback.py` 的 scope 本身就是 `run_id`，不动）。
- 同层背景读：`retrieve_task_background`（scope `episode_id`）的 `keep` 加 `row.run_id == state.run_id`；`retrieve_episode_index`（scope `run_id`）与 `read_plan_context` 的 `campaign_id` 背景读取不动。
- 服务端 `MemoryCapability`：`_child_count` 数 episode 的 task 子行时同样带 `run_id`（签名改为接收完整路径）。
- `reviewer/view/readers.py` 属 reviewer，不在本线范围。

## D6 不兼容
旧库不迁移；P-2：不加兼容回退。

## 验收口径
- 同名 run 二次启动：抛 `RunIdConflict`，库内记录数不变，无新 trace 事件。
- 崩溃遗留（只有 act / task 行）同样被探到。
- 两个 run 在同一库、手工构造相同 episode_id / task_id：判重互不吞、补读互不串。

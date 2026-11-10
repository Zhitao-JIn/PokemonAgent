# trace 退出控制路径（L3）intent

来源：`docs/audit/2026-11-09_module_review.md` §3 / §6 / P0 #2；`docs/audit/fix_lines.md` L3。

## 问题
AGENTS.md 铁律：trace 是审计账本，harness 不得把它当状态读（`TracePort` 对 Langfuse 只保证最终一致）。现状有三处违反：
1. `harness/episode/act/settle_task_error.py` 读 trace 数 `act_call` 来算 `steps_used`。
2. `harness/run/review_and_judge` 读整 run trace，拼"最近 5 条 RAM 观测"喂给 run 层 judge，且带 trace uuid / 时间 / seq 进了 prompt。
3. `harness/run/run_entry.py::close` 读整 run trace 聚合 `RunResult.usage/counts/started_at/ended_at/episode_bounds`，全仓零读者。

## 目标
harness 控制路径（节点、入口、收尾）不再调用 `read_events`。trace 只写不读；读 trace 的只剩 reviewer、evals、脚本等外部读者。

## 已决定（用户，2026-11-10）
- run 层 judge 的 RAM 证据：只给当前一条读数（用现成的 `state.ram`），不带历史、不加新字段。明知这会放弃 changelog 637 的"最近 5 条 RAM 观测"功能。
- `RunResult` 的 trace 派生字段（`usage`、`counts`、`started_at`/`ended_at`、`episode_bounds`）整体删除，聚合代码一并删；token 统计留给离线读 trace（`scripts/token_usage_by_provider.py`）。
- `settle_task_error` 的按键数：harness 自有计数器，不读 trace（设计侧决定）。

## 检查点
- CP1：settle_task_error 计数器 + run 层 judge 改读 `state.ram`（含 prompt 新版本）。
- CP2：删 `RunResult` 派生字段与聚合；护栏测试禁止 harness 调 `read_events`。

## 不做
- 不改 reviewer（`pokemon_agent/reviewer/`、`reviewer_link/`、`direct/reviewer_tool.py`、`harness/review*.py`、`harness/reviewing.py`）——整体重写，归 Companion 线；该处的 `read_events` 留给它删。
- 不改 `TraceToolPort.read_events` 本身，不改 trace 包。
- 不改 episode/task 层 judge 的行为（它们本来就没有 RAM 证据）。
- 不碰 `Harness.read_events` 委托（外部读者入口，`scripts/smoke_chain_fixed.py` 在用）。

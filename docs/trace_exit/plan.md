# trace 退出控制路径（L3）plan

依据 `intent.md`、`spec.md`。分支 `feat/trace-exit`，worktree `.worktrees/trace-exit`（用户在 Windows 本机创建），基线 main 派工时 HEAD，并打 tag `before-trace-exit-20261110`。
编号：CP1 = 887，CP2 = 888（派发令 2026-11-10）。两个检查点严格串行，888 在 887 验收合入后再派。

## 全线通则（写进每条派工）
- 允许清单里"既有测试目录"只做机械适配：删只服务被删对象的测试、按被删字段/参数调构造与断言；每个改动的测试文件在偏差说明里列出并写对应 D 号。
- 改动激活版本 prompt 目录时重算 `meta.json` hash（仅 D9）。
- 不得用占位值满足必填字段。

## CP1（887）—— 计数器 + run judge RAM（spec §一、§二）
修改：`pokemon_agent/harness/task/{task_runtime.py,task_entry.py,act/act.py}`、`harness/episode/act/settle_task_error.py`、`harness/run/review_and_judge/`、`harness/episode/review_and_judge/__init__.py`、`harness/task/review_and_judge/__init__.py`、`pokemon_agent/schemas/harness/communication/FromHarnessToBrainToolJudgeReq.py`、`schemas/harness/domain/ram_observation.py`（删）、`pokemon_agent/prompt/ram_observation.py`（删）、`prompt/__init__.py`、`prompt/tasks/judge_success/`、`prompt/registry.json`、`pokemon_agent/direct/judge_prompt_params.py`、`evals/common/node_scan_audit.py`；测试：`tests/harness/`、`tests/direct/`、`tests/prompt/` 既有文件。
验收：spec §五 + CP1 条。

## CP2（888）—— RunResult 派生字段 + 护栏（spec §三、§四）
修改：`pokemon_agent/schemas/harness/domain/{run_io.py,__init__.py}`、`harness/run/{run_result.py,run_entry.py}`；新增 `tests/harness/test_no_trace_read.py`；测试：`tests/` 既有文件机械适配（不含 `tests/reviewer/`）。
验收：spec §五 + CP2 条。

## 并发边界
- 不改 `pokemon_agent/reviewer/`、`reviewer_link/`、`direct/reviewer_tool.py`、`harness/review*.py`（Companion 线）。
- 不改 trace 包、`TraceToolPort`、`Harness.read_events`。
- 不改激活版本 prompt 措辞（仅 D9 的 RAM 子块）；不改 evals 冻结数据集。
- 验收消息逐个列出实际改动文件完整路径与机械适配类别。

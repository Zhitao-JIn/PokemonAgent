# FM-059 机械终止统一走异常与 summary 兜底

- 整理日期：2026-10-31（Europe/Berlin）
- 分类：B 预算·终止与生命周期 / 终止/错误收尾
- 状态：Task 异常 LLM 摘要与机械兜底已实现并通过定向测试；episode/run 异常边界仍按各自现有语义处理
- 适用边界：描述 harness 的机械判停，不表示模型判定的目标失败或任务失败。

## 两类异常

### 运行额度耗尽：`BudgetExhausted`

deadline、动作数、task 数、拆解轮数、规划轮数或 run episode 数达到硬上限时，运行不能继续完成有用工作。harness 记下耗尽原因并抛 `BudgetExhausted`，由当前 task、episode 或 run 的异常边界写入对应层的 summary 兜底。

### 世界或执行条件触发机械终止：`MechanicalTermination`

- `WORLD_ENDED`：世界观测报告 `done`。
- `STALLED`：连续失败计数达到该层配置的停摆阈值。
- `EVAL_FROZEN_ITEM_FAILED`：仅在 `eval_freeze_run_plan` 或 `eval_freeze_episode_plan` 开启时适用。评测输入给定固定计划，planner/decomposer 不得改写它；固定表中的条目变为 `FAILED` 或 `ABANDONED` 后，样本不能靠重开或跳过条目继续，因此抛出此异常。自由规划运行通常不会走这条分支。

以上机械条件记录判停原因后抛 `MechanicalTermination`，不再作为正常 state termination 完成 `*_done`。Task 入口接住异常后，以 `Termination.ERROR` 和异常信息调用 task LLM 摘要；若摘要失败，再写机械 `TaskMemory`，最后返回 `ERROR` 的 `TaskOutput`，不把 Task 异常继续抛给 episode。episode / run 仍由各自异常边界处理。

## Task 异常摘要兜底

2026-11-01 对 #754 的 Task 出口作了收敛：异常（包括动作预算耗尽、世界结束、停摆、Task 正常摘要重试耗尽）不再直接写机械记忆并向父层抛出。入口先按 `task_id` 读取已落盘 ActMemory，以异常类别和原始错误快照作为 `judge_reason`，再调用同一 `TaskSummarizer` 生成 `termination=error` 的 TaskMemory。成功则将模型 `reason` 放入 `TaskOutput` 并以 `ERROR` 返回；异常摘要也失败时才写机械摘要，再以 `ERROR` 返回。

若异常发生在没有任何 ActMemory 的阶段，当前 TaskSummarizer 的输入契约要求至少一条记录，无法构造异常 LLM 摘要；该情况直接写 `fallback_empty` 机械章。正常 summary 自身耗尽时，先进入异常摘要链；异常摘要再次耗尽才走机械 fallback。

## 与模型判定的区别

`GOAL_DONE`、模型判定的 `BLOCKED` 或 `INTERRUPTED` 是模型语义结论，仍走正常 summary。`MaxRetriesExceeded` 表示模型请求重试耗尽，不是机械判停；它沿模型调用异常路径交给对应层处理。机械条件对应的是环境状态、计数阈值或评测固定计划约束，不由模型覆盖。

## 验收边界

- 机械判停原因出现在 trace；task 异常输出保留异常快照。
- task 异常先尝试 LLM 摘要，失败后尝试机械记忆，并返回 `ERROR` 结算；异常保留在 `TaskOutput.judge_reason` 与 `task_error` trace。
- 没有 ActMemory 时不构造空输入调用 TaskSummarizer，改写 `fallback_empty` 机械章。
- episode / run 的异常行为仍按其各自入口验证，不从 Task 层的收敛结果推断。
- 正常模型判定与机械异常分路；不能把 `WORLD_ENDED`、`STALLED`、预算耗尽或冻结评测失败写成成功/正常完成。
- Task 定向回归：76 tests、0 failures、0 errors、0 skipped；episode/run 自身异常边界未纳入本次回归范围。

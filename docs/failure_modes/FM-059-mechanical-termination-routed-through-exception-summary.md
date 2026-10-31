# FM-059 机械终止统一走异常与 summary 兜底

- 整理日期：2026-10-31（Europe/Berlin）
- 分类：终止/错误收尾
- 状态：实现已改；尚未运行测试
- 适用边界：描述 harness 的机械判停，不表示模型判定的目标失败或任务失败。

## 两类异常

### 运行额度耗尽：`BudgetExhausted`

deadline、动作数、task 数、拆解轮数、规划轮数或 run episode 数达到硬上限时，运行不能继续完成有用工作。harness 记下耗尽原因并抛 `BudgetExhausted`，由当前 task、episode 或 run 的异常边界写入对应层的 summary 兜底。

### 世界或执行条件触发机械终止：`MechanicalTermination`

- `WORLD_ENDED`：世界观测报告 `done`。
- `STALLED`：连续失败计数达到该层配置的停摆阈值。
- `EVAL_FROZEN_ITEM_FAILED`：仅在 `eval_freeze_run_plan` 或 `eval_freeze_episode_plan` 开启时适用。评测输入给定固定计划，planner/decomposer 不得改写它；固定表中的条目变为 `FAILED` 或 `ABANDONED` 后，样本不能靠重开或跳过条目继续，因此抛出此异常。自由规划运行通常不会走这条分支。

以上机械条件记录判停原因后抛 `MechanicalTermination`，不再作为正常 state termination 完成 `*_done`。task / episode 子层由父层异常边界写入兜底记忆；run 顶层写入 RunMemory 兜底、记录 `RUN_ERROR`，再保留并重抛原异常。

## 与模型判定的区别

`GOAL_DONE`、模型判定的 `BLOCKED` 或 `INTERRUPTED` 是模型语义结论，仍走正常 summary。`MaxRetriesExceeded` 表示模型请求重试耗尽，不是机械判停；它沿模型调用异常路径交给对应层处理。机械条件对应的是环境状态、计数阈值或评测固定计划约束，不由模型覆盖。

## 验收边界

- 机械判停原因出现在 trace 与异常中。
- task、episode、run 的异常收尾能按已落盘子记录尝试生成对应 summary；兜底写入失败不能遮蔽原始异常。
- 正常模型判定与机械异常分路；不能把 `WORLD_ENDED`、`STALLED`、预算耗尽或冻结评测失败写成成功/正常完成。
- 本次实现改动尚未通过测试验证，不据此宣称运行时行为已实测。

# 中期与短期共用的评测执行契约

## 输入与参数来源

短期和中期使用同一 `EvalSample`、`bridge.samples_to_dataset`、
`agent_short_goal_run` 和 `_build_task`。通过 `version` 选择数据集，不复制执行入口。

`evals/config.json` 提供模型、预算、timeout、times、times_parallelism 和 epochs。
task 入口的显式参数覆盖同名设置；有效 timeout 同步进入 solver 与 baseline_context。
短期和中期的 max_total_actions、wall_clock_s、max_episodes 均从配置读取，
不再由中期样本的 max_steps 或 goals 数量覆盖。样本 max_steps 保留为样本描述，
实际运行限额以运行快照为准。长期仍保留按样本规模推导预算的路径。

## 一个样本内收集多次结果

一个 Inspect sample 对应一个游戏任务，Inspect epochs 固定为 1。
solver 在 task 内运行 times 次隔离的世界和记忆服务，按 times_parallelism 控制并发，
把所有运行及类型化 trace 事件交给 task-local TaskRunBundle。
外层 epochs 表示独立重复整个数据集的轮次，由启动端分别执行。

## 冻结差异

短期冻结 run 的 episode 目标表，以及各 episode 的 task 表。
中期只冻结 run 的 episode 目标表，episode 内 task 由模型动态生成。
中期的 SampleGoal.tasks 为空，run_arguments 返回 frozen_subgoals=None。
每条目标的 max_steps 仍是对应层的预算建议，不代替全局运行配置。

## 评分与输出

两档都使用同一 e2e_scorer，直接消费 TaskRunBundle，不读取落盘文件评分。
机械结果按 check_id 分发；红线按样本的 S/M 定义分发。可选结果 grader 使用同一接线。
pass@k、pass^k、最终 judge 与机械判据一致性、红线、状态计数、token、缓存率、
act、重复动作和耗时等指标使用同一实现。跨轮 aggregate_rounds 只读日志用于汇总。
trace、配置快照、baseline_context 与 run 产物保持相同结构。

## 局数边界

已完成局数等于 max_episodes 时，允许 review_and_judge 对刚完成的一局结算并判定总目标。
已完成局数大于上限时异常退出。达到上限后，不允许 plan_run 或 act 再启动新一局；
最终判定仍为继续时，以预算耗尽异常结束。墙钟、动作等其他预算规则保持各自语义。

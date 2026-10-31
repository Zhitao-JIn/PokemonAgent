# FM-055 长程冒烟中摘要校验失败后任务错误收尾丢失记忆

- 整理日期：2026-10-31（Europe/Berlin）
- 分类：记忆/错误收尾
- 状态：723 首次长程运行已复核；724/725 增加兜底与追踪，尚未以同一场景复测
- 适用边界：证据来自一次被用户中止并作废归档的真实模型运行；计数描述该次运行，不代表所有模型请求或当前版本表现。

## 现象与触发

Run `723-run1-retry1` 从阁楼起步后实际执行了 85 个动作，跨过地图 38、37 和 0，并开始多轮 task/episode。摘要调用反复无法解析：22 条 `summary_parse_error` 账之后出现 18 条 `task_error`；task 错误路径没有为这些已执行动作补写 TaskMemory。9 次 episode 写入中有 7 次是空摘要。用户随后中止运行，归档标记为 `INVALID_ARCHIVED`，不能作为 Run 2 的续跑种子。

## 证据与定位

- 保留目录：[`.run1_723_retry1`](../../.worktrees/long-run1/.run1_723_retry1/)，运行状态见 [`ARCHIVE_STATUS.json`](../../.worktrees/long-run1/.run1_723_retry1/ARCHIVE_STATUS.json)。停止时有 1532 条 trace；状态文件未导出，记忆冻结副本未创建。
- 汇总账：19 次 `task_start`、18 次 `task_error`、22 次 `summary_parse_error`、85 次 `act_call` / `write_act_memory`；仅 1 次 `write_task_memory`。step memory 索引中有 85 条记录，task memory 索引中有 1 条。
- 结构化原因证据：旧版 [`_valid_summary_index`](../../.worktrees/long-run1/pokemon_agent/brain/brain.py) 要求每个 `index.keys` 都是 `grounding_texts` 的原样子串。首个失败样本的 4 个 key 均不在该 task 的 grounding 文本中；其中动作描述 key 还超过 12 字符上限。trace 的解析错误账只记通用 `EpisodeSummary` 解析失败，因此不能把全部 22 次失败都归因于单一字段校验。
- 另有 23 次 `ToolTimeout`（choose 20、judge 3）与 1 次 decompose `ParseFailure`。它们是同次运行中的并发失败来源，不替代上述摘要与错误收尾链路。
- 本次运行最终被用户中止，未满足派工的正常结束条件；归档状态明确写为 `INVALID_ARCHIVED`。

## 根因与确认边界

摘要关键词来源校验把“可供检索的概括词”误当作必须逐字引用的事实字段。模型输出的摘要正文可以是结构化且有依据的，但只要 key 不在狭窄的 grounding 文本列表里，整个摘要就被拒绝；重复重试没有消除这个确定性校验失败。

第二个独立缺口在 task 错误边界：摘要重试耗尽或 task 图较早出错时，错误继续向上结算，却没有从已落盘的 act 记录生成 TaskMemory。episode 收尾因此丢失了可以机械汇总的子记录事实。模型超时又增加了错误频率与运行时长，但现有 trace 不足以证明超时是摘要解析失败的原因。

## 处理方向与取舍

724 移除了 key 的原样子串来源校验，保留 key 的列表、数量与长度结构约束；为摘要耗尽和 task 图内错误增加机械 TaskMemory 兜底、幂等写入与 `summary_source` / trace 账。725 把机械兜底扩展到 episode 与 run，避免上层只写空章。兜底从已落盘子记录读取，不重放游戏动作，也不调用模型或 world。

这次真实长程运行并未在改动后复跑，所以不能据此声称超时消失或长程成功；应在新的隔离记忆根上验证错误路径确实留下可追溯的 task、episode 与 run 记录。

## 验收要点

- 摘要模型重试耗尽后，task 仍保留基于 act 记录生成的机械 TaskMemory，并继续按原有错误语义向上结算。
- task 图在摘要节点之前出错时，也能从已落盘 act 记录兜底；写入失败要保留原异常并留下失败账。
- episode / run 的摘要失败或无素材路径按实际子记录生成机械记忆或明确的空章，并记录来源。
- 独立复跑同时统计模型 timeout、摘要 parse 错误、错误收尾记忆写入与最终停止条件，不把超时、解析错误和用户中止混为一个原因。

## 原始记录

- [723 首次长程运行归档状态](../../.worktrees/long-run1/.run1_723_retry1/ARCHIVE_STATUS.json)
- [723 运行 trace 与 memory](../../.worktrees/long-run1/.run1_723_retry1/)
- [724 TaskMemory 兜底与 key 结构约束](../../.worktrees/task-fallback-memory/CHANGELOG.md)
- [725 episode / run 机械兜底](../../.worktrees/layer-fallback-memory/CHANGELOG.md)

# FM-055 长程冒烟中摘要校验失败后任务错误收尾丢失记忆

- 整理日期：2026-10-31（Europe/Berlin）
- 分类：M 记忆·上下文与收尾 / 记忆/错误收尾
- 状态：723 首次长程运行已复核；724/725 增加兜底与追踪；2026-11-01 短期基线确认长度/枚举约束仍可导致摘要重试耗尽与 run_error，兜底效果尚未验证为完整 run 结算
- 适用边界：证据来自一次被用户中止并作废归档的真实模型运行；计数描述该次运行，不代表所有模型请求或当前版本表现。

## 短期基线复现（2026-11-01）

在 `v20261101_short_frozen` 的基线中，5 次 run 的 `summarize_task` 两次重试都返回了完整 JSON，但被现有 `EpisodeSummary` 解析器拒绝：训练集 `knowledge_pokemon_center_heal` 的 epoch 2/3、`knowledge_shop_interaction` 的 epoch 2/3，以及留出集 `knowledge_pokemon_center_enter` 的 epoch 1。原始响应可从各 run 的 `trace/` 中 `summarize_task_call` 账读取；每次响应都跟有 `summary_parse_error`，最终 `call_exhausted(link=summarize_task)`。

逐项对照 `_valid_summary_index` 后，10 次输出均违反 `index` 的硬约束：

- `index.keys` 每项最长 12 个字符。模型把较长的原始台词或实体名用作关键词，例如 `We hope to see you again!`、`No! POTIONs are all sold out.`、`VIRIDIAN_POKECENTER`；重试时换成的英文短语仍有超过 12 字符的项，如 `perfect health`。
- `index.evidence` 只允许 `对话原文`、`状态变化`、`换图`、`失败原因`。进入中心样本第一次输出了 `地图切换`，语义接近但不在枚举中；重试后改用的证据值合法，但又因 `VIRIDIAN_POKECENTER` 超长被拒。

因此这批失败不是 JSON 截断或语法错误，而是模型生成的摘要索引没有符合解析器的长度/枚举约束。解析事件只写通用的“摘要输出无法解析成 EpisodeSummary”，不会暴露具体字段，所以根因是把原始 response 对照当前校验逻辑后确定的。提示词是否明确呈现全部这些约束，需以各次 `summarize_task_call` 中记录的完整 prompt 为准；仅凭 response 不能断言提示词未写。

这 5 次摘要解析失败造成了 `task_error`，继续上浮为 `episode_error` / `run_error`，没有形成唯一的 `run_end`。另有 2 次基线不可判定并非摘要解析失败：治疗 epoch 1 在 Episode 层耗尽 decomposition 预算；商店对话 epoch 1 在 Task 层连续继续后耗尽 review/judge 预算。当前端到端 scorer 因缺少唯一 `run_end`，把这些 run 的成功值记为 `None`；R1 异常红线另行记录，不能把“不可判定”读作“没有动作证据”。

商店样本的层级验收也需单独复核：run goal 要求与至少两位不同 NPC 对话，而当次 `task_start` 子目标要求与一位顾客完成一次对话并立即停止。即使单个 task 判 `goal_done`，也不足以单独证明 run goal 达成；摘要异常又阻断了后续可靠结算。

## 现象与触发

Run `723-run1-retry1` 从阁楼起步后实际执行了 85 个动作，跨过地图 38、37 和 0，并开始多轮 task/episode。摘要调用反复无法解析：22 条 `summary_parse_error` 账之后出现 18 条 `task_error`；task 错误路径没有为这些已执行动作补写 TaskMemory。9 次 episode 写入中有 7 次是空摘要。用户随后中止运行，归档标记为 `INVALID_ARCHIVED`，不能作为 Run 2 的续跑种子。

## 证据与定位

- 保留目录：[`.run1_723_retry1`](../../.worktrees/long-run1/.run1_723_retry1/)，运行状态见 [`ARCHIVE_STATUS.json`](../../.worktrees/long-run1/.run1_723_retry1/ARCHIVE_STATUS.json)。停止时有 1532 条 trace；状态文件未导出，记忆冻结副本未创建。
- 汇总账：19 次 `task_start`、18 次 `task_error`、22 次 `summary_parse_error`、85 次 `act_call` / `write_act_memory`；仅 1 次 `write_task_memory`。step memory 索引中有 85 条记录，task memory 索引中有 1 条。
- 结构化原因证据：旧版 [`_valid_summary_index`](../../.worktrees/long-run1/pokemon_agent/brain/brain.py) 要求每个 `index.keys` 都是 `grounding_texts` 的原样子串。首个失败样本的 4 个 key 均不在该 task 的 grounding 文本中；其中动作描述 key 还超过 12 字符上限。trace 的解析错误账只记通用 `EpisodeSummary` 解析失败，因此不能把全部 22 次失败都归因于单一字段校验。
- 另有 23 次 `ToolTimeout`（choose 20、judge 3）与 1 次 decompose `ParseFailure`。它们是同次运行中的并发失败来源，不替代上述摘要与错误收尾链路。
- 本次运行最终被用户中止，未满足派工的正常结束条件；归档状态明确写为 `INVALID_ARCHIVED`。

## 根因与确认边界

历史长程事件的摘要关键词来源校验把“可供检索的概括词”误当作必须逐字引用的事实字段。724 移除该来源限制后，短期基线又证实长度和 evidence 枚举约束仍会整体拒绝内容有依据的摘要。两批事件的具体违规字段不同，不应把历史 22 次 parse failure 全部归因于本次的长度/枚举问题。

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

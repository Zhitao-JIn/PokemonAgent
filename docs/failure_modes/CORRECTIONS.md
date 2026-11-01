# 错误模式修正台账

本文件按时间追加，记录每次针对错误模式做出的代码、配置或文档修正。每个模式的证据、讨论过程、根因边界与设计决定只维护在对应的 `FM-NNN-*.md` 文件中；本台账链接该文件并记录改动和验证状态。

## 2026-10-31

### FM-059：机械终止统一走异常与 summary 兜底

- 讨论文件：[FM-059](FM-059-mechanical-termination-routed-through-exception-summary.md)
- 改动：硬额度耗尽通过 `BudgetExhausted`；世界结束、停摆、冻结评测条目失败通过 `MechanicalTermination`。各层异常边界尝试写 summary 兜底，模型判定结果仍走正常 summary。
- 记录位置：CHANGELOG 754；预算规范、失败模式索引、brain scope / planning 文档同步。
- 验证状态：代码与文档已修改；尚未运行测试，未提交。

## 2026-11-01

### FM-059：Task 异常先走 LLM 摘要，失败再机械兜底

- 讨论文件：[FM-059](FM-059-mechanical-termination-routed-through-exception-summary.md)
- 改动：Task 异常出口按已落盘 ActMemory 生成 `Termination.ERROR` 摘要；异常摘要成功后返回 `ERROR` TaskOutput，不再把异常继续抛给 episode；异常摘要失败才写机械 TaskMemory。无 ActMemory 时写空机械章。
- 验证状态：Task 预算、摘要二次失败、早期无动作异常与上层 task_error 流的定向测试通过；完整回归待继续。

### FM-060：历史对话未完整进入决策上下文导致重复询问

- 讨论文件：[FM-060](FM-060-incomplete-memory-context-causes-repeated-questions.md)
- 改动：新增逐层核对方案，区分源记录、索引/展开、蒸馏、brain 请求/prompt 与模型是否利用上下文；memory/index 的设计决定限定为客观观察与中性定位信息，不存判断性结论或行动建议。
- 记录位置：CHANGELOG 755；memory SPEC 与 FM-060。
- 验证状态：文档已修改；尚未对 Run 1 的重复对话逐层核验，未提交。

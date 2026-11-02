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

## 2026-11-02：中期第一轮失败模式记录

- [FM-061](FM-061-building-identity-and-warp-path-confusion.md)：记录错认建筑、障碍目标及可能经过其他门的案例；尚无修正，路径与输入待回放。
- [FM-062](FM-062-judge-inconsistent-customer-dialogue-evidence.md)：记录顾客对话判定理由自相矛盾；尚无修正，需核对 trace 到 judge 的完整证据链。
- 本次仅整理文档，不改动评分、提示词或历史结果；未调用模型。

- FM-061 补充逐次 choose 输入核查：首次局部视野没有研究所门；后续包含 BLUES_HOUSE 历史仍重复选同一门。未修改实现，关联呈现与图像内容待复核。

- FM-061 核对第二次选门的完整 prompt：首次动作与 BLUES_HOUSE 换图结果明确相邻出现，仍再次选择该门；尚无干预试验，未判定长上下文或模型推理的因果贡献。

- FM-061 导航 MCP 结果新增客观 desc，记录脚本参数、起终点、结局与逐键位置；223 个相关用例通过，模型对照未做。

- FM-061 后续调整：撤回未提交的导航 desc；历史地图显示 ID 和名称、出口候选展示可知目的地，walk_to/exit_map 在输入被对话或菜单接管时停止。保留逐键观察；尚未进行真实模型对照。

- FM-061 出口候选优先解析 RAM warp 目标；0xFF 使用游戏 wLastMap 并标注动态返回。原有 78 条边缘连接与上游固定版本完全一致；659 项相关测试及存档只读检查通过，模型对照未做。

- FM-061 动作空间补充 dynamic_return、目标地图和未知目标的语义；choose 渲染定向测试通过，尚无真实模型对照。

- FM-061 换图冒烟 1 task × 3 time：1 次通过、2 次 run 时间耗尽；三次仍重复选择 (13,5) 门，室内动态出口解析生效。尚无单变量对照。

- FM-061 门导航修正：`walk_to` 门分支改用专用码 `exit_required`（指引字段 `message`→`reason`）；脚本说明改为“直接返回、不走近不进入”；`memory_records` v6 与 `decide_action` v13 不再渲染导航脚本的逐键观察。600s 单次 4 次 `exit_required` 转 3 次 `exit_map`（误入 BLUES_HOUSE 后纠正，墙钟耗尽）；900s 单次 25 动作、1→12→0→40、2 次全部转 `exit_map`、`goal_done` 且无错误。单次不构成成功率；`run_end.succeeded=0` 与 judge `achieved` 不一致另案。

# 错误模式修正台账

本文件按时间追加，记录每次针对错误模式做出的代码、配置或文档修正。每个模式的证据、讨论过程、根因边界与设计决定只维护在对应的 `FM-NNN-*.md` 文件中；本台账链接该文件并记录改动和验证状态。

## 2026-11-06

### FM-071 / FM-072 / FM-073：PC 对话叠层链路（检查点 862–867）

- 讨论文件：[FM-071](FM-071-overlay-dialog-rendered-as-active-menu-in-prompt.md)、[FM-072](FM-072-summarizer-judges-keys-by-snapshot-change-not-task-outcome.md)、[FM-073](FM-073-pc-script-applicability-and-knowledge-missing-so-scripts-unused.md)；并更新 [FM-070](FM-070-model-repeats-noop-direction-under-pc-dialog.md) 的验证记录。
- 改动：分支 `feat/pc-task-chain` 合入 main（`23fc9ed`）：`menu_under_dialog` 谓词、`task_frame` v2、`memory_records` v7、`decompose` v17、`decide_action` v19、`judge_success` v15、`summarize_task` v11、`summarize` v9、PC 知识条目、`PC_SCRIPTS` 描述；动作空间未变。
- 验证状态：M13×3 真实重跑（¥0.44）同一无响应键连续重复最长 0（基线 5）、选 RED's PC 0 次（基线 5）、`pc_*` task 占比 4/7（基线 0/3）、机械判定 3/3 pass。限制：n=3；三次均由脚本进入 PC，未经过 `Accessed …` 感知帧，帧级规则、judge 规则、摘要规则未被真实模型直接检验。

## 2026-11-05

### FM-070：PC 对话覆盖菜单时模型重复无进展方向键，直到 stall 才停止

- 讨论文件：[FM-070](FM-070-model-repeats-noop-direction-under-pc-dialog.md)
- 改动：新增失败模式记录，未改代码。
- 证据：M13 真实模型重试 trace seq 296 为 `overlay=dialog`；seq 302 的动作空间为合法的 `a,b,up,down,left,right`；seq 304/314/324/334/344 连续五次 `up` 后观测完全相同，task 由 stall 保护终止。方向键可用不是错误；记录的错误模式是模型在无状态变化后仍重复同一动作。
- 验证状态：复现已确认；尚未修复。M13 无 `run_end`，正式评分为 unjudgeable；不是机械 fail。

### FM-068：PC 菜单上的模态对话仍被识别为 choice，方向键空转耗尽预算

- 讨论文件：[FM-068](FM-068-pc-modal-dialog-misreported-as-choice-causes-noop-loop.md)
- 改动：新增错误模式分析；未改生产代码。
- 验证状态：原始 M12 trace 中的 overlay 误分类已由 `a056225` 修复；2026-11-05 M12 真实重跑确认 Accessed 帧均为 `dialog`；M13 真实重试中同一 dialog 状态连续五次 `up` 无进展，行为问题另记 FM-070。

## 2026-11-04

### FM-067：MCP 拒绝反馈不足导致模型重复失败操作

- 讨论文件：[FM-067](FM-067-mcp-rejection-feedback-insufficient-for-recovery.md)
- 改动：`bounce_in_tall_grass` 对非法起点返回原因、邻格类型及最近可见草丛坐标；动作目录说明拒绝恢复方式及结果码。
- 记录：M12 原始 trace seq 938/947/959 显示拒绝响应缺少恢复线索，chooser 重复调用同一脚本；新增冻结节点样本使用新版反馈与当前 v18 prompt，DeepSeek Flash 单次选择 `walk_to(11,6)` 并通过确定性判分。2026-11-04 完整样本重跑在前置 PC tasks 失败后以 `eval_frozen_item_failed` 结束，没有调用草丛脚本。
- 验证边界：反馈和 prompt 同时变化，单次节点调用不能确定因果或普遍稳定性；完整重跑未到达目标节点，不构成端到端复测。

### FM-066：PC 退出脚本未清理残留对话，模型重复调用后耗尽预算

- 讨论文件：[FM-066](FM-066-pc-logoff-runs-before-dialogue-is-cleared.md)
- 改动：`pc_log_off` 在选择 `LOG OFF` 前等待主菜单对话结束；仅在 PC 菜单仍可识别且有残留对话时推进 A 键。
- 记录：M08 原始 trace 显示取出 POTION 成功、退出调用失败后模型重复尝试并耗尽预算；PC 未关闭，BULBASAUR 未治疗。
- 验证状态：M08 一次修正后真实模型重跑中，`pc_log_off` 返回 `ok` 并回到 `walk`；未运行脚本单测。整体机械失败在背包未关闭，run/judge 错报 `goal_done` 并命中 M1；单次运行不推断普遍可靠性。

### FM-065：分层上下文未按 task 补齐静态知识与动态背景

- 讨论文件：[FM-065](FM-065-layered-context-misses-task-relevant-knowledge.md)；设计与实现见 [分层上下文 intent](../layered_context/intent.md)、[plan](../layered_context/plan.md) 与 CHANGELOG 850–853。
- 改动：main 已落地三层 knowledge/background 首次装配及工作集增量吸收；task 按自身目标检索 knowledge，episode/run 层各自一次装载。
- 验证状态：CP1–CP4 的定向测试及读账审计结果见 CHANGELOG 850–853；M05 原始运行仍未重跑，不能据此声称样本成功率改善。

### FM-064：治疗成功重试未恢复中期机械判据

- 讨论文件：[FM-064](FM-064-successful-retry-resolves-mid-score-gap.md)
- 改动：M02 捕获后治疗条件已有成功调用和终局状态证据时，允许该成功重试恢复此前 `heal_at_center` 缺观察帧；其他缺失仍保留为不可判。
- 验证状态：原始 M02 trace 离线重判为 `pass`，八项条件全真；未重跑模型或运行单元测试。

### FM-063：商品名大小写不匹配导致 buy_item 拒绝在售道具

- 讨论文件：[FM-063](FM-063-buy-item-name-case-mismatch-rejects-listed-goods.md)
- 改动：`buy_item` 按 `item_id()` 将请求商品与在售表名称归一到规范名称，再执行购买与库存/金额对账。
- 验证状态：M01 单次真实模型重跑 score C、机械 pass、无红线；不据此推断总体成功率，未运行单元测试。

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

## 2026-11-05：PC 覆盖对话（FM-068 / FM-069）

- [FM-068](FM-068-pc-modal-dialog-misreported-as-choice-causes-noop-loop.md)：`ScreenText.dialog_over_menu` 与 `overlay_of` 新顺序已在分支 `feat/pc-modal-dialog`（`caf7c08`）实现；13 张冻结帧测试通过；扫描 11,110 条 `sense_frame` + 41 个存档命中 99 次全部 `scene=pc`，19 个真机界面均未误判。**未合入 `main`**，未经真实模型验证。
- [FM-069](FM-069-pending-pc-selection-treated-as-clearable-leftover.md)：CP2 入口清理（`0a9925d`）经真机回放证明比 `main` 差，设计已改为“沿用或拒绝挂起选择”（spec 第 3 节，`a17b415`）；代码重做（CP2′）尚未实现。
- 本次仅文档与分支提交，未调用模型。

- 合入记录（2026-11-05）：`feat/pc-modal-dialog` 以 `a056225` 合入 `main`。最终实现 = FM-068 的 `dialog_over_menu` 判据（855，`caf7c08`）+ FM-069 的入口“沿用或拒绝挂起选择”（858，`8e687f6`）；856 的入口清理从未进入 `main`。合入后 `tests/world` 343 例，仅基线失败 `test_bounce_rejected_outside_grass`。仍未做真实模型重跑，FM-068 的实际效果待下一次 M12 重跑确认。

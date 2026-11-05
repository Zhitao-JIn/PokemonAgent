# FM-071：对话盖在菜单上时，prompt 仍把底层菜单光标当作活动菜单呈现

- 整理日期：2026-11-06（Europe/Berlin）
- 分类：M 记忆·上下文与收尾（次：P 规划·拆解与编排） / 帧与历史渲染
- 状态：已修复并合入 main（`23fc9ed`，检查点 862–867）；M13×3 真实重跑里未再出现空转，但三次运行都由 `pc_*` 脚本进入 PC，未经过 `Accessed …` 感知帧，帧级规则没有被真实模型直接检验。
- 关联：[FM-068](FM-068-pc-modal-dialog-misreported-as-choice-causes-noop-loop.md)（decoder 层误分类，已修）；[FM-070](FM-070-model-repeats-noop-direction-under-pc-dialog.md)（同一 trace 的行为症状）。
- 适用边界：`overlay=dialog` 且 `options` 非空（对话盖在菜单上）的帧，以及这类帧在历史里的渲染。不适用于 decoder 判错 overlay 的情形。

## 现象与触发

decoder 已正确给出 `overlay=dialog`，但 task 帧与历史记账仍照常输出底层菜单的 `▶` 光标和选项布局。执行、拆解、评判、摘要四类消费者读到的是“菜单光标在 RED's PC，可以用方向键移动”，而真实状态是对话持有按键、方向键不响应。M13 基线 trace 里模型因此连续 5 次选 `up`，并把进入 RED's PC 当成可继续推进的路径（RED's PC 选择 5 次）。

## 证据与定位

- 真机矩阵（CP0，`docs/pc_task_chain/evidence.md`）：所有挂起的 `Accessed …` 帧上，`a`、`b` 推进对话且落点相同，方向键与 `start` 无响应（2 个存档共 62 格，零差异）。
- 基线 trace：`.tmp/mid_samples_20261105/m13_retry`，task3 连续 5 次 `up`，观测完全不变。
- 渲染代码定位：`task_frame` v1 与 `memory_records` v6 未区分叠层状态。证据强：渲染输出与真机行为的差异可直接对照。

## 根因与确认边界

呈现层把“可见”当成“活动”。已确认：叠层状态下 prompt 文字与真机键位行为不一致。未确认：这是否是模型连续 `up` 的唯一原因（FM-070 里还有历史没有标注无进展键的因素，见该文件）。

## 处理方向与取舍

不收窄动作空间（D1=B，方向键物理上可按）。在呈现层统一用谓词 `menu_under_dialog(observation)`：`task_frame` v2 增加“对话持有按键：只有 a、b 推进对话；方向键与 start 此刻不响应。”并把光标改标“底层菜单光标（当前不活动）”；`memory_records` v7 对这类帧不再输出选项布局；`decompose` v17、`decide_action` v19、`judge_success` v15 加相应判读规则。取舍：规则只描述 PC 对话实测结论，未推广到其它对话叠层（未验证）。

## 验收要点

- 渲染测试：叠层帧不含活动光标语句；非叠层帧渲染不变（d9 golden 仅相应 hash 更新）。
- 真实模型：M13×3，同一无响应键连续重复最长 0（基线 5）；选 RED's PC 0 次（基线 5）。n=3，且未经 `Accessed …` 帧。
- 待补：从 `Accessed …` 帧起步的定向重放（约 ¥1），才能检验帧级规则与 judge 规则。

## 原始记录

分支 `feat/pc-task-chain`，提交 `8343a27`（CP1）、`37fb987`（CP2）；合并 `23fc9ed`；CHANGELOG 863、864。

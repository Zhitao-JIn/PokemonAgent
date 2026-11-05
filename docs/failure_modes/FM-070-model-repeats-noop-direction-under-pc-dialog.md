# FM-070：PC 对话覆盖菜单时模型重复无进展方向键，直到 stall 才停止

- 整理日期：2026-11-05（Europe/Berlin）
- 分类：P 规划·拆解与编排 / 动作选择/无进展恢复
- 状态：M13 真实模型重试确认；方向键属于合法动作，但模型在连续观测无变化后仍选择同一 `up` 五次；stall 保护终止 task。后续由 862–867 处理（见验证记录 2026-11-06）；M13×3 重跑未再出现，但样本小且未经 `Accessed …` 帧。
- 关联：[FM-068](FM-068-pc-modal-dialog-misreported-as-choice-causes-noop-loop.md) 记录原先的 overlay 误分类；本模式记录 overlay 已正确识别后，模型仍重复无进展动作的行为。
- 适用边界：PC 菜单与对话框同时显示时，方向键在 action space 中合法，但当前状态下按键没有推进菜单；模型收到不变的后续观测后仍重复同一方向键。

## 现象与证据

M13 `mid_pc_change_box_withdraw_lead` 的真实模型重试中，第三个 task 已明确要求从 PC 用户菜单选择 `SOMEONE's PC`，并避免 `RED's PC`。task 开始时角色仍处于先前选中的 RED's PC 对话覆盖状态：结构化观测显示 `scene=pc`、`overlay=dialog`、`dialog_text="Accessed my PC."`、光标 `RED's PC`。

- 来源 trace：`.tmp/mid_samples_20261105/m13_retry/runs/mid_pc_change_box_withdraw_lead#t1/trace/`（372 events）。
- seq 296：帧已正确解码为 `overlay=dialog`；底层 PC 菜单仍可见，光标在 `RED's PC`。
- seq 302：动作空间为 `a,b,up,down,left,right`。这是合法动作集合，不作为缺陷；方向键本身允许提交。
- seq 304/314/324/334/344：模型连续选择 `up`；对应动作后 seq 307/317/327/337/347 的画面、对话、选项和光标完全一致。
- seq 355/356：机械 stall 终止第三个 task；seq 363 episode_error、seq 372 run_error。run 没有 `run_end`，正式机械评分为 `unjudgeable`，不是机械 fail。
- 前两个 task 另有 RED's PC 选择错误：反复进入 `Item Storage System`，两次各耗尽 12 步；未进入 Pokémon Storage，也未切换到 3 号箱。它与本模式的连续无效方向键症状相关，但不是第三个 task 五次 `up` 的直接条件。

M12 `mid_pc_deposit_then_capture` 的真实重跑中，六个 `Accessed …` 帧均被解码成 `dialog`，模型当时都选择 `a`，未复现方向键空转；动作空间含方向键符合接口定义。M13 的实际重试证明“单次模型恰好选择正确按键”不能作为问题已经解决的证据。

## 行为与边界

观测分类修复（FM-068 / `a056225`）已生效，当前 frame 正确报告 `dialog`。本次方向键在 action space 中合法，因此不应通过收窄动作空间来描述或判定问题。可确认的行为是：模型选择 `up` 后，光标、对话和选项保持不变；它收到相同状态的后续观测，仍连续选择 `up`，直到 stall detector 终止 task。

这不是 decoder 再次把 dialog 判成 choice，也不是方向键不属于接口。当前证据不能单独确定重复选择来自 prompt 规则理解、对历史动作结果的利用，还是模型的恢复决策；只能确认模型在连续无进展后没有换动作，而 stall 检测最终捕获了停滞。

## 修正方向

在不改变合法动作集合的前提下，检查重复输入后的恢复行为：当同一动作的前后观测连续不变时，模型应根据已记录结果选择其它有依据的动作或停止重试。后续若调整 prompt、反馈或停滞策略，应保留连续无进展次数及其后续动作作为验证指标；不把“dialog 时只能按 A”设为默认验收条件。

2026-11-06 补充：历史记账也需要标注“此键前后画面无变化（连续第 N 次）”，使停滞信号进入 prompt（`memory_records` v7、`decide_action` v19）；呈现层原因见 [FM-071](FM-071-overlay-dialog-rendered-as-active-menu-in-prompt.md)。

## 验证记录

- 2026-11-05：M12 完整重跑，decode 均为 dialog；模型在这些帧均选 `a`，未观察到方向键空转。方向键仍在 action space 中属合法配置。
- 2026-11-05：M13 重试，seq 302 action space 为六个合法键；seq 304/314/324/334/344 连续五次 `up` 无效，task 被 stall detector 终止。仅登记行为证据，未改代码或提示。
- 2026-11-06：862–867 合入 main（`23fc9ed`）后，M13×3 真实重跑（¥0.44）：同一无响应键连续重复最长 0（基线 5）；选 RED's PC 0 次（基线 5）；`pc_*` task 占比 4/7（基线 0/3）；机械判定 3/3 pass（基线 unjudgeable）。限制：n=3；三次均由 `pc_*` 脚本进入 PC，没有 `Accessed …` 感知帧，帧级规则（FM-071）与“无变化标注”未被真实模型直接检验。

# FM-067：MCP 拒绝反馈不足导致模型重复失败操作

- 整理日期：2026-11-04（Europe/Berlin）
- 分类：W 世界·观测与脚本 / MCP 工具反馈/失败恢复；次分类：P 规划·拆解与编排
- 状态：M12 历史 trace 确认拒绝结果缺少恢复线索，模型重复调用；脚本已补结构化反馈，冻结节点单次 DeepEval 选择了有效恢复动作；2026-11-04 完整样本重跑在 PC 前置 task 失败后终止，未到达草丛节点
- 适用边界：工具返回失败时，如果调用方需要根据失败状态改选动作，结果应提供可判别的原因及可执行恢复线索。此模式不意味着每种 MCP 错误都应自动给出替代动作；不可恢复错误应明确说明限制。

## 现象

中期样本 M12 `mid_pc_deposit_then_capture` 的 task9 要求在 ROUTE_1 草丛中移动直到触发野生宝可梦遭遇。角色位于地图 12 的 `(11,4)`，该格为普通地面 `.`，南侧相邻格 `v` 是台阶，草丛 `G` 位于更南侧。`bounce_in_tall_grass` 因起点不在草丛而返回 `rejected`，但原始结果只给出失败码与位置；task.choose 没有收到“为什么失败”或“可走到哪里”的结构化信息。

模型随后两次再次选择 `bounce_in_tall_grass`，位置没有变化，脚本仍被拒绝。直到后续选择 `walk_to(11,6)` 才进入草丛。

## Trace 证据

- 来源 trace：`.tmp/mid_samples_20261104/mid_pc_deposit_then_capture/runs/mid_pc_deposit_then_capture#t1/trace/`
- seq 938：第一次 `bounce_in_tall_grass` 返回 `ok=false, code=rejected`；当时的结果数据没有 `reason`、`on_grass`、邻格地形或草丛候选坐标。
- seq 947：拒绝后 chooser 仍返回 `bounce_in_tall_grass(steps=10)`；当时使用 `decide_action:v17`。
- seq 959：后续 chooser 再次选择同一脚本，参数为 `steps=30`，仍未移动到草丛。
- seq 969：之后 chooser 选择 `walk_to(x=11,y=6)`，seq 971 到达 `G` 草丛格。

## 根因与修正

脚本拒绝条件本身正确：该能力只能从草丛起点执行。问题在于拒绝响应只报告了 `rejected`，没有将失败前置条件和当前视野内的恢复选项交给模型。只靠错误码，模型必须从其他上下文自行猜测失败原因，因此可能把同一非法调用重复一遍。

`bounce_in_tall_grass` 现在在起点不合法时附带：

- `reason`：当前位置不是草丛，并明确指引先移动再重试；
- `on_grass=false`；
- `neighbor_cells`：当前四邻地形，帮助区分草丛与台阶；
- `visible_grass`：视野内距离最近的三格草丛坐标。

脚本目录同时解释 `battle_started`、`no_encounter`、`rejected` 三类返回码，并说明 `G` 是草丛、`v/< />` 是台阶。反馈只提供可观测候选，不替模型执行导航。

## 单节点验证与边界

新增冻结样本 `evals/choose_single_node`，将 M12 被拒后的观测与新版结构化拒绝结果送入生产 `BrainTool.choose`，使用当前注册的 `decide_action:v18` 和 DeepSeek Flash 单次调用。模型选择 `walk_to(11,6)`，落在反馈的 `visible_grass` 候选中，确定性指标通过。

这与历史 v17 / 旧反馈下的重复选择形成节点级前后证据，但输入和 prompt 同时发生变化，不能据此把改善单独归因于 MCP 反馈、prompt 更新或模型能力，也不能代表真实 M12 已修复。完整样本重跑结果见下；目标节点尚未被实际触发，亦未测重复调用的稳定性。

2026-11-04 随后从原始存档完整重跑 M12（DeepSeek Flash，1 次，单串行，当前 prompt registry）。运行在第 3 个 PC task 后终止：task1 达到 12 步预算，task2 因重复 `up` 停滞，task3 将 PIDGEY 存入 Box 1 但未退出 PC；episode 达到连续失败停滞终止，run 以 `eval_frozen_item_failed` 收尾。该次没有到达路线/草丛 task，也没有调用 `bounce_in_tall_grass`，所以不构成 FM-067 的完整链路重测。结果 trace 位于 `.tmp/mid_samples_20261104/mid_pc_deposit_then_capture_rerun_feedback_20261104/runs/mid_pc_deposit_then_capture#t1/trace/`。

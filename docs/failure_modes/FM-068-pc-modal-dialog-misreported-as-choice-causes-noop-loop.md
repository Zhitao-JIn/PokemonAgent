# FM-068：PC 菜单上的模态对话仍被识别为 choice，方向键空转耗尽预算

- 整理日期：2026-11-05（Europe/Berlin）
- 分类：W 世界·观测与脚本 / world 观测/失败恢复；次分类：P 规划·拆解与编排
- 状态：历史 M12 trace 确认 overlay 误分类；观测层修正（`ScreenText.dialog_over_menu`）与脚本入口修正已合入 `main`（`a056225`）。2026-11-05 M12 真实重跑确认 Accessed 帧均为 `dialog`、模型选 `a`；M13 真实重试再次观察到同状态方向键空转，具体行为记录见 [FM-070](FM-070-model-repeats-noop-direction-under-pc-dialog.md)。脚本侧见 [FM-069](FM-069-pending-pc-selection-treated-as-clearable-leftover.md)
- 适用边界：菜单光标与底部对话框同时存在时，若对话框覆盖菜单并接管按键，观测必须表达当前最上层交互状态。菜单底层光标不应压过有效模态对话。

## 现象

M12 `mid_pc_deposit_then_capture` 的完整重跑在草丛任务之前失败。第一次 PC task 误入 RED's PC 的物品存储并耗尽 12 步预算；episode 重拆后，第二个 task 开始时仍有 “Accessed Item Storage System.” 对话框。chooser 连续五次按 `up`，画面中的对话和菜单光标均未变化；task 以 `MechanicalTermination stalled` 失败。第三个 task 最终把 PIDGEY 存入 Box 1，但预算内未退出 PC。三个 task 连续失败后 episode 达到停摆阈值，run 冻结目标表判负，以 `eval_frozen_item_failed` 结束。

## Trace 证据

- 来源：`.tmp/mid_samples_20261104/mid_pc_deposit_then_capture_rerun_feedback_20261104/runs/mid_pc_deposit_then_capture#t1/trace/`（372 events）。
- 初始分解把“当前 PC box”写得含糊，没有明确选择 Pokémon Storage；seq 62 模型输出 `{"action":"down"}{"action":"a"}`。解析器只取第一个 JSON 值，因此 `a` 被忽略；随后进入 RED's PC 的 Item Storage。
- 第二个 task 起始观测同时含 `scene=pc`、`overlay=choice`、`cursor=RED's PC` 和 `dialog_text="Accessed Item Storage System."`。底屏对话框还显示 `▼`，说明当前应先用 A 清除对话。
- seq 163、173、183、193、203 连续选择 `up`，角色界面不变。task 以停滞失败。
- 第三次拆解明确要求先清对话、再选择 SOMEONE's PC。PIDGEY 最终存入 Box 1，但第 12 步尝试 `down(times=3)` 时每次动作接口只执行一个按键；没有足够剩余步数移到 `SEE YA!` 并关闭 PC。

## 根因与边界

`pokemon_agent/world/screen_text.py::overlay_of` 先检查 `has_cursor` / 选项框并返回 `CHOICE`，之后才检查 `strict_dialog`。PC 菜单底层光标仍在时，覆盖菜单的有效对话框因此不会成为 overlay。模型收到的结构化字段把底层菜单状态呈现成当前控制模式；它选择方向键，而游戏在对话未清除时不响应这些键。原有界面把“菜单仍可见”与“当前按键由谁接收”压成一个 overlay 字段，信息优先级不正确。

这不是 task 异常漏捕获。`run_task` 捕获 `AgentError`，将异常收敛成 `TaskOutput(termination=ERROR)`；episode 吸收失败并重新拆解，前两次失败后都继续了。第三次失败使 `fail_streak` 达到配置阈值 3，`review_and_judge` 依停摆保护终止 episode。随后冻结 run plan 将 FAILED 项视为样本失败并停止当前 run。评测参数 `continue_on_fail=True` 是跨样本继续，不代表单个冻结样本内失败后继续跑后续 episode/task。冻结样本继续执行会把被判失败的固定目标表当作仍可运行，改变评测语义。

因此有两个独立层次：主要可修缺陷是模态对话的观测优先级导致无效按键循环；连续失败后停止则是配置的保护策略，不是未捕获异常。第一 task 的目标歧义、拼接 JSON 被宽容地只读首对象、12 步预算不够恢复并退出，是额外促成因素，不是第二 task 连续 `up` 无效的直接原因。

## 修正方向

先以冻结帧验证 overlay 契约：底部对话与底层菜单光标并存时，overlay 应正确表达当前交互层；动作空间按该状态真实支持的按键生成，不能从 `dialog` 标签推导“只允许 A”。对话清除后下一次感知再暴露相应菜单状态。如果仅凭现有 `strict_dialog` 无法安全区分覆盖关系，应增加显式的当前交互层字段，而不是静默猜测。另需考虑无进展动作的观测与恢复，避免模型在相同状态下重复空转（见 FM-070）。

运行策略上，若希望失败后继续同一样本，应改变冻结评测/episode 的明确重试语义并限制重试次数；不能单纯移除 `episode_stall_limit`，否则会让模型在相同无变化状态下无限消耗。当前 trace 已显示 episode 层成功继续两次，因此并非“第一次失败就没继续”。


## 2026-11-05 补充：设计推翻与修正记录

- 初稿判据（PC 菜单族判对话）被 CP0 取证推翻：每一级 PC 菜单都把提示语画在底部框里且持有输入。改为 R-A（主菜单含 `LOG OFF` 与以 `PC` 结尾的选项）与 R-B（空心 `▷` 休眠菜单）两条结构判据；CP1 审计又发现物品菜单第四项也是 `LOG OFF`，R-A 因此收紧。
- `_back_to` 与换箱 `idle_until` 的“提前返回”在真机上未复现，不再列为本模式的脚本侧原因。
- 入口 “Accessed …” 是挂起的 PC 选择，不是残留：见 FM-069。
- 证据与审计：`docs/pc_modal_dialog/evidence.md`（分支 `feat/pc-modal-dialog`）。

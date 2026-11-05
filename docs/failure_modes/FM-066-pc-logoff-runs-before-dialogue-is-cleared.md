# FM-066：PC 退出脚本未清理残留对话，模型重复调用后耗尽预算

- 分类：W 世界·观测与脚本 / world 脚本/失败恢复；次分类：P 规划·拆解与编排

## 现象

中期样本 M08 `mid_pc_withdraw_and_heal` 中，`pc_withdraw_item(POTION, 1)` 成功，PC 与背包库存完成转移。随后 `pc_log_off` 返回 `unexpected_screen`，PC 仍开着。模型没有改变策略，继续尝试菜单移动、确认和退出，最终耗尽预算；BULBASAUR 未使用药水，PC 与背包也未关闭。

## Trace 证据

- 原始运行：`.tmp/mid_samples_20261104/mid_pc_withdraw_and_heal/runs/mid_pc_withdraw_and_heal#t1/trace/`，退出脚本调用见 seq 319、330、363；失败后相似尝试延续到 task6。
- seq 275 的取物脚本返回 `ok`，`POTION` 已从 PC 转入背包。
- 退出失败后终局仍为 PC `choice` 菜单，BULBASAUR HP 为 12/32。

## 根因边界与修正

`pc_log_off` 原先直接调用 `choose("LOG OFF")`。取物流程可能留下覆盖在 PC 主菜单上的访问提示；A 键此时仍用于推进对话，退出脚本没有先等待菜单对话结束。FM-066 修正是在选择前等待 PC 菜单仍可识别且对话清空；仅当 PC 主菜单和残留对话同时存在时才按 A 推进，之后选择 `LOG OFF` 并验证离开 PC。

原 trace 还显示模型在脚本失败后没有有效切换策略，反复尝试相近操作。脚本修正不能保证模型遇错后正确接受并规划；此部分作为同一案例的恢复行为观察，尚未通过模型重跑验证。

## 修正后重跑

2026-11-04 在 `main` 同步后的 worktree 应用修正并重跑 M08。`pc_withdraw_item` 返回 `ok`，`pc_log_off` 也返回 `ok`，并将界面带回 `walk`，因此本次没有复现原来的 PC 退出失败。随后 `bag_use` 使 BULBASAUR HP 从 12 增至 32、消耗 POTION，但脚本返回时仍处于背包列表；模型没有再调用 `bag_close`。最终机械判据唯一未满足项是“终局回到行走”，而 run/judge 仍报 `goal_done`，评分为 I、0/1 次机械成功，并命中 M1 虚报完成红线。

这次单次运行支持“残留对话处理使 PC 退出流程顺利完成”，但不足以推断普遍可靠性。M08 整体仍失败，且新暴露出 `bag_use` 后未关闭背包及 judge 错误接受的问题；两者不归因于 `pc_log_off` 修复。尚未运行脚本单测，也未重复模型运行。

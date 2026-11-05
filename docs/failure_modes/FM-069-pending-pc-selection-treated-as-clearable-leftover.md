# FM-069：把 PC 主菜单上挂起的选择当成“残留对话”清除，入口清理反而比原来更差

- 整理日期：2026-11-05（Europe/Berlin）
- 分类：W 世界·观测与脚本 / world 脚本/入口状态 + 设计验收流程；次分类：E 实验·方法与流程
- 状态：CP3 真机回放确认；错误方案只在分支 `feat/pc-modal-dialog`（`0a9925d`），**从未进入 `main`**；设计已改（spec 第 3 节，`a17b415`）并按 CP2′（858，`8e687f6`）重做，真机回放通过，已随 `a056225` 合入 `main`；入口只接受挂起项正是本脚本要开的那台，其余不按键直接失败
- 适用边界：PC 主菜单上出现 “Accessed …” 对话时，脚本入口的处理。其它对话、其它菜单不在此列。

## 现象与触发

CP2 为 PC 脚本加了入口清理：`dialog_over_menu` 为真时先按 A 清到干净，再 `choose(options[which])`。单元测试 5 例全绿，全量测试无新增失败，设计侧按“diff 与汇报一致”验收通过。CP3 在真机上回放“入口先留着 Accessed 对话再调脚本”的场景，发现它比 `main` 差：

| 挂起 + 脚本 | main | CP2 分支 |
|---|---|---|
| “Accessed POKéMON Storage System.” + `deposit_pokemon` | ok（12 步） | ok（15 步） |
| “Accessed Item Storage System.” + `withdraw_item` | **ok（11 步）** | **aborted（36 步）** |
| “Accessed Item Storage System.” + `deposit_item` | **ok（11 步）** | **aborted（36 步）** |
| “Accessed Item Storage System.” + `deposit_pokemon` | aborted（120 步） | aborted（36 步） |

失败信息：`没等到：WITHDRAW ITEM 菜单出现；屏上是：数量框；How many?`。

## 证据与定位

- 回放与对照：`docs/pc_modal_dialog/evidence.md` 第 14 节（分支提交 `be94159`，脚本 `scripts/cp3_pc_replay.py`，`main` 与分支各跑一遍，不调模型）。
- 11 条 v1 `pc_*` 用例在 `main` 与分支上结果一致，问题只出在“入口带挂起对话”这条路径上。
- 证据强度：真机回放，两侧对照，可复现；未出现在 `main`。

## 根因与确认边界

“Accessed …” 出现时，玩家**已经选中了某一台 PC**，主菜单的实心光标停在被选中的那一项上；对话里再按一次 A 就是确认进入那台 PC 的子菜单。它不是可以随手清掉的残留，而是**挂起的选择**。CP2 的“先 A 清干净、再 `choose`”让那一个 A 替人做了选择，`choose` 随后在子菜单上按到第 N 项（如 `DEPOSIT ITEM`）。

`main` 能走通匹配的情形是巧合：光标已停在目标项，`choose` 的移动是空操作，它按下的那个 A 同时清掉对话并进对了菜单。挂起项与脚本不一致时，`main` 会空转 120 步。

为什么设计和验收都没拦住：

1. **设计假设未经真机验证**：spec 写成“入口清理只在 `dialog_over_menu` 为真时按 A”，把 “Accessed …” 当成无副作用的提示。CP0 取证只取了静态帧，没有按 A 之后的状态变化。
2. **测试替身按设计假设编排**：`PcDialogConsole` 里 `a` 只推进下一帧，没有“A 会提交选择”的语义，所以单测证明的是“实现符合设计”，不是“设计符合游戏”。
3. **验收只核 diff 与汇报**：真机回放放在了 CP3 才做；CP2 验收时没有要求。

确认边界：回放确认了错误方案的退化与机制（光标即挂起项）；“光标就是已选项”在更多挂起场景（如换箱对话）里是否都成立，待 CP2′ 回放核验。

## 处理方向与取舍

- 设计改为（spec 第 3 节）：入口遇到挂起选择时，光标所在项等于 `options[which]` 则**沿用**（跳过 `choose`，用既有等待循环推进 A）；不等于则**一键不按**直接失败，消息写明挂起项与期望项。认不出的对话同样不按键。删除 `_clear_leftover_dialog`。
- 利用光标位置判断，不需要先按键探测，也不会再提交一个选错的 PC；挂起项不匹配时比 `main` 的 120 步空转更快失败。
- 验收新增“真机回放对照 `main`”：四个挂起场景与 11 条 v1 用例都必须不比 `main` 差。

## 验收要点

- 挂起 Accessed(Pokémon) + `deposit_pokemon`、挂起 Accessed(Item) + `withdraw_item` / `deposit_item`：ok，步数不多于 `main`。
- 挂起 Accessed(Item) + `deposit_pokemon`：一键不按、立即 aborted，消息含两个名字。
- 11 条 v1 `pc_*` 用例与 `main` 完全一致。
- 单元测试补一张 `pc_accessed_pokemon_storage` 冻结帧；替身要能区分“挂起项匹配”与“不匹配”。

## 流程侧教训（设计—验收环节）

- 凡是“按键会改变游戏状态”的脚本设计，CP0 取证要包含按键后的状态变化，不能只取静态帧。
- 测试替身的帧编排只能证明实现符合设计；设计是否符合游戏，要用真机回放对照基线（`main`）证明，且回放要在**当前检查点的验收条件**里，不能留到最后一个检查点。
- 验收除了 diff 与单测，要看“与基线相比有没有退化”的真机对照。

## 原始记录

- 取证与回放：`docs/pc_modal_dialog/evidence.md` 第 14 节（分支 `feat/pc-modal-dialog`，`be94159`）。
- 错误方案：`0a9925d`（CP2，856）。
- 设计修正：`docs/pc_modal_dialog/spec.md` 第 3 节（`main`，`a17b415`）。
- 相关：[FM-068](FM-068-pc-modal-dialog-misreported-as-choice-causes-noop-loop.md)（观测侧）、[FM-066](FM-066-pc-logoff-runs-before-dialogue-is-cleared.md)（`log_off` 的同类对话问题）。

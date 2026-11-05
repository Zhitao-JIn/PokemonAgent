# Spec：PC 覆盖对话的活动层识别与脚本清理

- 日期：2026-11-05；**同日按 CP0 取证改写**（初稿的 R2 判据被实测推翻）
- 依据：[`intent.md`](intent.md)、[FM-068](../failure_modes/FM-068-pc-modal-dialog-misreported-as-choice-causes-noop-loop.md)、CP0 取证 `docs/pc_modal_dialog/evidence.md`（在分支 `feat/pc-modal-dialog`，提交 `aadeee1`）
- 状态：CP0 完成；**裁决走法 C**（不推进帧、不动 RAM，只用结构证据）；CP1 的 G6–G8 审计完成（`054f5d5`），R-A 已按 G7 反例收紧，待实施

## 1. 现状核对（以 CP0 实测为准）

| 说法 | 实测结果 | 处理 |
|---|---|---|
| “Accessed …” 盖在 PC 主菜单上，主菜单实心 `▶` 仍画着 | **成立**：`options`=主菜单 4 项，`cursor=RED's PC`，`overlay=choice`。这是**唯一**把对话误判成 choice 的帧族 | decode 修这一族（R-A） |
| 存/取结果、换箱提示也是“菜单仍有光标的叠层对话” | **不成立**：这些帧 `options=[]`、光标全变空心 `▷`、`has_cursor=False`，现判 `none` | 可选地归为 `DIALOG`（R-B，需过 G6） |
| PC 各级菜单自己不带提示语（初稿 R2 的前提） | **不成立**：`ITEM_MENU` “What do you want to do?”、`BILL_MENU` “What?”、物品/队伍列表、箱子列表都把提示画在底部框里，且菜单持有输入 | R2 作废；这些帧必须保持 `CHOICE`；`not dialog_text` 不能当“菜单就绪”条件 |
| `_back_to()` 会在结果对话覆盖时提前返回 | **未复现**：结果对话期间 `has_cursor=False`，谓词为假；它变真的那帧是菜单活的 `What?` 帧 | `_back_to` 不改，用冻结帧测试钉住 |
| 换箱 `idle_until` 会空等到超时 | **未复现**：存完档直接回比尔菜单，没有等 A 的提示 | 不改，不进清单 |
| `_open()` 被底层选项满足 | 不成立（早已核对） | 不改谓词 |
| 脚本今天能走通 | 靠 `wait_for` 默认 `advance`（无 `▶`、无数量框就按 A）清掉结果对话 | 保持，测试钉住 |
| 脚本入口默认菜单可操作 | **不成立**：对话盖着主菜单时 `choose()` 的方向键被吞 | 脚本入口要处理“挂起的 PC 选择”（第 3 节）。**CP2 的“先按 A 清到干净再 `choose`”被 CP3 真机回放证明是错的**：见第 3 节 |
| `▼` 可作单帧判据 | **不成立**：96 帧里只亮 58 帧（60.4%），最长盲窗 43 帧 | 判据不使用 `▼` |
| `ScreenText` 会落盘 | 不进 trace；仅 `evals/decode/solver.py` 写进解码产物，铁律 7 的条件未触发 | 新字段可给默认值 |
| 基础方向键在所有 overlay 开放 | 成立（world SPEC），`OVERLAY_ACTIONS[DIALOG]==("a",)` 只是非接管基础集合 | 不动 |
| main 基线测试全绿 | **不成立**：`tests/world/scripts/test_scripts_interact.py::test_bounce_rejected_outside_grass` 失败（`TalkConsole` 没有 `terrain()`），来自提交 `65bb93e` | **与本任务无关**，单独处理，不进本任务清单 |

## 2. 契约

### 2.1 语义

`Facts.Overlay` = “此刻持有输入的那一层”。不新增枚举值。叠层或休眠菜单之上的对话持有输入时 `overlay=DIALOG`；底层菜单的 `options` / `cursor` / `option_grid` 照常保留在 `Facts` 里。

### 2.2 新字段与顺序

`ScreenText.dialog_over_menu: bool = False`：底部对话框画着，且其下方的菜单正处于“让位于对话”的状态（活着但被盖，或已休眠）。`strict_dialog` 语义**不动**（`test_a_dialog_with_another_box_on_screen_is_not_a_strict_dialog` 钉着它）。

`overlay_of()` 顺序：

1. `dialog_over_menu` → `DIALOG`
2. 原有 `has_cursor` / `quantity_box` / 完整价格列表 → `CHOICE`
3. `strict_dialog` → `DIALOG`
4. 否则 `NONE`

### 2.3 判据（单帧，不用 `▼`，不匹配台词）

先算前置：底部对话框画着（`tiles[12][0]==┌`），无数量框，不是图鉴页。在此之上，满足任一条即为真：

- **R-A，主菜单族**（2026-11-05 按 CP1 的 G7 反例收紧）：有实心光标，且 `options` 同时满足 (1) 含 `LOG OFF`，(2) 含至少一项以 `PC` 结尾的选项（`BILL's PC`、`RED's PC`、`SOMEONE's PC`、`PROF.OAK's PC` 之类）。依据：主菜单稳定无消息时底部**没有**对话框（G2 实测 `pc_main_menu_clean`），所以主菜单上方出现对话框就是消息在等 A。其余各级 PC 菜单稳定时本来就带框，故不纳入。**`LOG OFF` 单独不够**：`ITEM_MENU` 的第 4 项也是 `LOG OFF`，该帧菜单持有输入（实测 `down` 能移动光标），含 `LOG OFF` 不等于是主菜单。条件 (2) 是主菜单独有的正向特征，不依赖物品菜单的选项名。若 (2) 在任一冻结帧或 trace 候选上与 CP1 审计结果不符，退回“含 `LOG OFF` 且不含 `WITHDRAW ITEM` / `DEPOSIT ITEM` / `TOSS ITEM`”的排除式，并在汇报里写明。
- **R-B，休眠菜单**：**没有**实心光标，屏上有空心 `▷`。依据：游戏把失去输入的菜单光标画成空心 `▷`（`scene.at_start` 已依赖同一事实），而结果/换箱提示帧在 CP0 里稳定呈现这一特征（20–135 帧不变）。**须过 G6，否则丢弃 R-B**，这些帧保持现状 `none`。

对话框消失后前置条件为假，下一帧自然回到 `CHOICE`。

不属于任一条的叠层（商店寒暄 + BUY/SELL/QUIT、`Is that okay?` + YES/NO、数量框、队伍选择）保持 `CHOICE`，与现状一致。

### 2.4 闸门

CP0 已完成：G1（部分）、G2、G3 不成立，G4 量化为 60.4%，G5 成立；结论见 evidence.md。CP1 开工前再过：

| 闸门 | 要确认的事实 | 不成立时 |
|---|---|---|
| G6（**已通过**：R-B 可用，13 帧里 2 个、trace 里 1 个候选，无反例） | 在全部冻结帧、M12 trace 的 `sense_frame` 事件、`experiment/experiment_states` 里，凡满足“有对话框 + 无实心光标 + 有 `▷` + 无数量框”的帧，输入都确实在对话上 | 出现反例 → 丢弃 R-B，只做 R-A |
| G7 | 凡满足“有对话框 + 实心光标 + R-A 的 `options` 条件”的帧，输入都确实在对话上 | **已发现反例并收紧**：字面“含 `LOG OFF`”会误判 `pc_item_menu`、M12 seq 95/236；收紧后 13 张冻结帧只有 `pc_accessed_item_storage` 命中，trace 其余 15 个候选全是 “Accessed …”（见分支 evidence.md，`054f5d5`）。CP1 实现后复核仍须成立 |
| G8 | 13 张冻结帧中，除 `pc_accessed_item_storage`（及 G6 通过时的 `bill_deposit_result`、`pc_change_box_notice`）外，其余判定与现状一致 | 判据收紧 |

## 3. PC 脚本

### 3.1 “Accessed …” 不是残留，是挂起的选择

CP3 真机回放（`evidence.md` 第 14 节）证明：主菜单上出现 “Accessed …” 时，玩家**已经选中了某一台 PC**，主菜单的实心光标停在被选中的那一项上；再按一次 A 就是**确认进入那台 PC 的子菜单**，不只是关掉提示。所以入口遇到 R-A 帧时不能“先清到干净再重新选择”：那一个 A 已经替人做了选择，随后 `choose(options[which])` 会在子菜单上按错项（回放里 `withdraw_item` / `deposit_item` 因此从 `main` 的 ok 退化成 aborted）。CP2 的 `_clear_leftover_dialog` 因此作废。

### 3.2 `_open()` 的入口规则

`_open(run, which, menu)` 读入口帧后：

1. **`dialog_over_menu` 为真（挂起的 PC 选择）**：
   - 主菜单实心光标所在项 `text.cursor` 等于本脚本要开的那台 `text.options[which]` → 匹配：**跳过 `choose()`**，直接进入下面的 `wait_for(menu[0] in options)`。其 `advance`（`dialog_text` 非空且 `menu[0]` 不在 `options`）会按 A 推进 “Accessed …” 到子菜单。
   - 光标在别的项 → 不匹配：**一键不按**，`Abort(UNEXPECTED_SCREEN)`，消息带“挂起的是 `<cursor>`，本脚本要开的是 `<options[which]>`”以及 `scene / overlay / dialog / options / cursor`。
   - 不是 R-A 帧（R-B 休眠菜单等）：同样一键不按，`Abort`。
2. **`dialog_over_menu` 为假但 `dialog_text` 非空**（认不出的对话，例如入口停在物品菜单、比尔菜单）：一键不按，`Abort`（CP2 的前置检查，保留）。
3. **干净的主菜单**：`choose(options[which])`，再 `wait_for`，与 `main` 一致。

删除 `_clear_leftover_dialog`。`Abort` 的状态串由 `_screen_state` 提供，保留。

### 3.3 不改

`_back_to`、`_list_open`、`_open` 的 `wait_for` 谓词与 `advance`、换箱 `idle_until`、`_move_mon`、`_move_items`、`_execute_log_off`（`4053d89`）、`pc.py`、`screen_text.py`。

### 3.4 失败语义

不改 `ScriptReason`；不新增重试，不改预算。

## 4. 受影响的调用者清单

- `strict_dialog` 的使用者（`scene.py`、`interruptions.py`、脚本测试）不变。
- `overlay_of()` 的使用者：`task_perception.py`、`scripts/engine.py`、`evals/dataset/frames/build/build.py`、`tests/prompt/test_structured_only.py`。排序改动只影响叠层帧，逐个核对。
- `at_start()` 对叠层帧仍可为真，不改；入口清理使它无害。
- prompt 的 task_frame 片段按 `overlay` 投影；不新增 prompt 版本。CP1 核对 `scene=pc` + `overlay=dialog` 的渲染里有对话文字与整屏文字。

## 5. 验收

1. `pc_accessed_item_storage`：`dialog_over_menu` 为真，`overlay_of==DIALOG`，`Facts.options`、`cursor` 仍在。
2. `pc_main_menu_clean`、`pc_item_menu`、`bill_menu`、`pc_item_list`、`bill_party_list`、`bill_box_list`、`pc_quantity_box`、`pc_change_box_yes_no`、`mart_buy_menu`、`battle_menu`：保持 `CHOICE`。
3. G6 通过时，`bill_deposit_result`、`pc_change_box_notice`：`DIALOG`；G6 不通过则保持 `none`，并在 CHANGELOG 里写明残余。
4. `OVERLAY_ACTIONS[DIALOG]==("a",)` 与基础方向键开放不变。
5. 脚本入口（真机回放对照 `main`）：
   - 挂起 “Accessed POKéMON Storage System.” + `deposit_pokemon`、挂起 “Accessed Item Storage System.” + `withdraw_item` / `deposit_item`：与 `main` 一样 ok，步数不多于 `main`。
   - 挂起 “Accessed Item Storage System.” + `deposit_pokemon`（挂起的不是本脚本要的那台）：**一键不按**、立即 aborted，消息写明挂起项与期望项；比 `main` 的 120 步空转更好。
   - 干净入口、未知对话：行为同前。
   - 11 条 v1 `pc_*` 用例与 `main` 完全一致，且不再多出 `key=""` 的清理记录。
6. 回归钉：`_back_to("DEPOSIT PKMN")` 在 `bill_deposit_result` 上为假、在 `bill_menu` 上为真。

## 6. 测试

冻结帧在 `tests/_doubles/pc_modal_frames.py`（CP0 已提交，13 帧原始 `wTileMap` 字节）。按 AGENTS.md 十、五：Arrange / Act / Assert 三段，函数名是一句话。

**decode / perception**（`tests/world/`）：

- `test_a_pc_main_menu_under_a_message_box_hands_the_keys_to_the_dialog`
- `test_a_pc_main_menu_without_a_message_box_is_a_choice`
- `test_pc_submenus_with_their_own_prompt_text_stay_choices`
- `test_a_mart_menu_with_its_greeting_stays_a_choice`
- `test_a_yes_no_box_with_its_question_stays_a_choice`
- `test_a_quantity_box_stays_a_choice`
- `test_a_dormant_menu_under_a_result_message_hands_the_keys_to_the_dialog`（仅 G6 通过）
- `test_a_pc_frame_under_a_message_reports_overlay_dialog_and_keeps_the_menu_options`

**脚本**（`tests/world/scripts/test_pc_dialog_flow.py`，替身放 `tests/_doubles/`，按键驱动的帧序列控制台：收到 `a` 才推进下一帧，记录按键；构造方式先读 `test_scripts_interact.py`、`test_screen_wait.py`）：

- `test_a_pending_accessed_message_for_the_wanted_pc_is_pushed_without_reselecting`（挂起项 == `options[which]`：只按 A，不重选；落在目标子菜单）
- `test_a_pending_accessed_message_for_another_pc_aborts_without_pressing_any_key`（挂起项 != `options[which]`：`keys == []`，消息含挂起项与期望项）
- `test_a_clean_main_menu_entry_chooses_then_pushes_the_message`（`keys == ["a", "a"]`）
- `test_an_unknown_dialog_over_the_menu_aborts_without_pressing_a`
- `test_a_message_that_never_clears_aborts_with_the_screen_state_in_the_reason`（正好 30 次 A）
- `test_back_to_is_false_under_the_stored_message_and_true_on_the_live_menu`（保留）

需要补一张冻结帧 `pc_accessed_pokemon_storage`（“Accessed POKéMON Storage System.” 盖在主菜单上，光标在 `SOMEONE's PC`），用 `scripts/pc_modal_probe.py` 取帧，加进 `tests/_doubles/pc_modal_frames.py`。

数字只取 JUnit XML 的 `<testsuite>`；Windows 项目 venv 里跑。

## 7. 检查点与允许清单

| CP | 内容 | 允许写入 |
|---|---|---|
| CP0 | 已完成（`aadeee1`） | — |
| CP1 | G6–G8 审计 → decode + perception | `pokemon_agent/world/screen_text.py`、`world/interface/domain/screen_text.py`、`world/task_perception.py`（如需）、decode / perception 测试、`docs/spec/world/SPEC.md` 的 overlay 段（第 216–217 行一带）、`docs/pc_modal_dialog/evidence.md` 追加 G6–G8 |
| CP2（856，已作废重做） | 入口清理 + 脚本测试：CP3 回放证明方案错误 | — |
| CP2′（858） | 按第 3 节重做入口规则；补冻结帧；复跑真机回放 | `scenes/pc_steps.py`、`tests/world/scripts/test_pc_dialog_flow.py`、`tests/_doubles/pc_dialog_console.py`、`tests/_doubles/pc_modal_frames.py`、`docs/pc_modal_dialog/evidence.md`（追加）、`scripts/cp3_pc_replay.py`（如需） |
| CP3（857，已完成审计） | 误判扫描与走查通过；回放发现 CP2 错误 | `evidence.md`、`scripts/cp3_*.py`（已提交） |
| CP4（859） | 收口 | 全量相关测试、ruff、`git diff --check`；CHANGELOG 条目文本；`CORRECTIONS.md` 追加 FM-068 修正记录；FM-068 状态更新 |

顺序执行，不并行。**不修** `test_bounce_rejected_outside_grass`；JUnit 汇报里把它列为基线已有失败，与 CP 无关。

## 8. 非目标与残余

- 不推进帧（不做窗口探针），不新增 RAM 地址。
- 不做通用 JSON 解析、不改 task 分解、不改冻结评测与停摆阈值。
- 不为“相同状态重复无效键”加反馈（FM-068 里提到，另立）。
- 非 PC 叠层帧（商店等）在“文字打完、箭头熄灭”的状态仍判 `CHOICE`（与现状一致）。
- 不以一次真实模型重跑作验收；如需重跑，先过“真实模型与探针前置清单”。

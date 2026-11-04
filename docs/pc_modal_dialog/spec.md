# Spec：PC 覆盖对话的活动层识别与脚本清理

- 日期：2026-11-05
- 依据：[`intent.md`](intent.md)、[FM-068](../failure_modes/FM-068-pc-modal-dialog-misreported-as-choice-causes-noop-loop.md)
- 状态：设计定稿，待取证（CP0）后实施。CP0 的结果只在“判据组合”上有分支，契约不变。

## 1. 现状核对（intent 的说法 vs main 代码）

| intent / FM-068 的说法 | 核对结果 | 处理 |
|---|---|---|
| `overlay_of()` 先判 `has_cursor` 再判 `strict_dialog` | 成立（`screen_text.py`） | 新增判据排在最前 |
| `strict_dialog` 要求无光标，对话框外无框线 | 成立；且 `tests/world/test_screen_text.py::test_a_dialog_with_another_box_on_screen_is_not_a_strict_dialog` 钉住这条 | **不改 `strict_dialog` 语义**，加新字段 |
| `_open()` 被底层菜单选项满足而提前通过 | **不成立**：它等子菜单首项（`WITHDRAW ITEM` / `WITHDRAW PKMN`），主菜单 `options` 不含这两项；“Accessed …” 期间谓词为假且 `advance` 会按 A | 只做加固：谓词补上“无覆盖对话 + 有光标” |
| `_back_to()` 会在结果对话覆盖时提前返回 | 成立：只看目标项在 `options` 且有光标，覆盖子菜单的结果对话不改变这两项 | 本 spec 的主修点 |
| `idle_until(_back_to(...))`（换箱） | 不按键，结果对话活动时只能等到 900 帧超时 | 改为两段：先空等，再带 A 推进的等待 |
| 脚本入口默认菜单可操作 | 不成立：`choose()` 先 `move_to` 再按 A，对话盖着菜单时方向键空转 | 加入口清理（第 3.3 节） |
| “覆盖对话期间方向键不可作为动作” | **与 world SPEC 冲突**：`compute_action_space` 对所有 overlay 并入 up/down/left/right/a/b；`OVERLAY_ACTIONS[DIALOG]==("a",)` 只是“非接管基础集合” | 不改这条设计决定，验收改为 overlay 值与 prompt 呈现（第 5 节） |
| PC 脚本有单元测试 | 不成立：`tests/` 下没有 PC 脚本测试；`pc_steps` 仅被真机核对覆盖 | 新增脚本测试，替身模式见第 6 节 |
| `ScreenText` 会落盘 | 待实现者 grep 确认；若进 trace，新字段按铁律 7 不给默认值 | CP1 检查项 |

## 2. 契约

### 2.1 语义

`Facts.Overlay` 的含义定为“**此刻持有输入的那一层**”。不新增枚举值：叠层帧里对话持有输入，`overlay=DIALOG`；底层菜单的 `options` / `cursor` / `option_grid` 照常保留在 `Facts` 里，供状态理解。

### 2.2 新字段

`ScreenText.dialog_over_menu: bool = False`：底部对话框画着，且屏上还有带光标的菜单，且对话持有输入。它是 decode 的派生标志，不改 `strict_dialog`、`has_cursor`、`options` 的既有含义。

`overlay_of()` 顺序改为：

1. `dialog_over_menu` → `DIALOG`
2. 原有 `has_cursor` / `quantity_box` / 完整价格列表 → `CHOICE`
3. `strict_dialog` → `DIALOG`
4. 否则 `NONE`

### 2.3 `dialog_over_menu` 的判据

先算候选：`dialog_box`（`tiles[12][0]==┌`）画着、有光标、没有数量框、不是图鉴页。在候选帧上，满足下列任一条即为真：

- **R1，推进箭头**：对话框内当前帧可见 `▼`。
- **R2，PC 菜单族**：`options` 的集合是 PC 菜单族之一——主菜单（含 `LOG OFF`）、`ITEM_MENU`、`BILL_MENU`。这些菜单自己从不在对话框里带“待回答的提问”，所以叠着对话框就是消息在等 A。

约束：

- 判据只用结构（箭头、菜单族），**不匹配任何台词**。
- `▼` 会闪烁，单帧可能不可见，所以 R1 单独不够，R2 补 PC 的缺口。
- 商店的 BUY/SELL/QUIT、宝可梦中心的 YES/NO、数量框、队伍列表的 “Choose a POKéMON.” 不属于 PC 菜单族，也没有箭头时保持 `CHOICE`——与现状一致，不引入回归。**已知残余**：非 PC 的叠层帧在箭头熄灭的那一帧仍判 `CHOICE`，本任务不处理。
- 对话框消失后候选为假，下一帧自然回到 `CHOICE`。

### 2.4 CP0 取证闸门（必须先过，才能写判据）

用 `experiment/` 钉死存档或 M12 trace 的真实帧，把下列事实写进 `docs/pc_modal_dialog/evidence.md`，并把用到的帧冻结为测试 fixture：

| 闸门 | 要确认的事实 | 不成立时 |
|---|---|---|
| G1 | “Accessed …”、存/取结果、换箱提示出现时，`options` 的集合恰好是 R2 的某个菜单族；光标是实心 `▶` | 调整菜单族集合，或改用箭头窗口（见下） |
| G2 | PC 各级菜单**稳定、无对话**时，`tiles[12][0]` 不是 `┌`（底部不留空框） | 候选条件改为 `dialog_text` 非空 |
| G3 | 道具列表、宝可梦列表稳定时 `dialog_text` 为空 | `_list_open` 不加 `not dialog_text`，改用别的排除条件 |
| G4 | `▼` 在 `ARROW_WINDOW`（48 帧）内的亮灭比例 | 比例过低则 R1 只作辅证 |
| G5 | 商店、YES/NO、数量框、队伍选择的冻结帧在新判据下仍判 `CHOICE` | 判据收紧 |

若 G1 不成立且没有别的单帧稳定证据，才升级为“窗口探针”：仅在候选帧上读 `ARROW_WINDOW` 帧看是否出现 `▼`。这会让观测路径推进模拟器帧，需另写一页取舍，不在本 spec 默认范围内。

## 3. PC 脚本

### 3.1 统一谓词与推进（`pc_steps.py`）

- `_menu_ready(option)`：`option in t.options and t.has_cursor and not t.dialog_text and not t.dialog_over_menu`。取代 `_back_to`，`_open` 和 `_execute_log_off` 也用它。
- `_dialog_safe`：`t.dialog_over_menu`。作为 `wait_for` 的 `advance`，**只有叠在 PC 菜单族上的对话才允许按 A**。
- `_wait_pc(run, ok, expect)`：包一层 `run.wait_for(ok, expect=..., advance=_dialog_safe)`；失败时重抛 `Abort`，消息追加 `scene=… overlay=… dialog=… options=… cursor=…`。不改全局 `screen_steps.brief`。
- 有界性沿用 `wait_for` 的 `ADVANCE_LIMIT=30`；按满仍不满足即 `Abort`。未知界面时 `_dialog_safe` 为假，一键不按，直接失败。

### 3.2 各脚本的等待点

| 位置 | 改法 |
|---|---|
| `_open` | 选 PC 后 `_wait_pc(menu[0] 就绪)`；谓词用 `_menu_ready(menu[0])` |
| `_move_mon` 步骤 3 | `_wait_pc(_menu_ready(action))` |
| `_execute_change_box` | 先 `idle_until(menu 就绪 或 dialog_over_menu)`（存档期间不按键），再 `_wait_pc(_menu_ready("CHANGE BOX"))` |
| `_move_items` 步骤 3 | 保持 `advance=not has_cursor` 的既有语义；`_list_open` 是否加 `not dialog_text` 取决于 G3 |
| `_execute_log_off` | 在已有的“等 `LOG OFF` 且无对话”基础上换成 `_wait_pc(_menu_ready("LOG OFF"))`；选后仍以 `scene_now() is not PC` 为成功 |

### 3.3 入口清理

每个 PC 脚本的第一步先 `_wait_pc(当前菜单族就绪)`，再 `choose()`。这样 M12 第二个 task 开头那种“上一手工操作留下的 ‘Accessed …’”会被先清掉，而不是让 `move_to` 的方向键空转。入口清理只在 `dialog_over_menu` 为真时按 A。

### 3.4 失败语义

不改 `ScriptReason`。未知界面、对话清不掉、目标菜单未出现均为 `UNEXPECTED_SCREEN`，消息带第 3.1 节的完整状态。不新增重试，不改预算。

## 4. 受影响的调用者清单

- `strict_dialog` 的使用者（`scene.py`、`interruptions.py`、脚本测试）**不变**，因为 `strict_dialog` 语义未动。
- `overlay_of()` 的使用者：`task_perception.py`、`scripts/engine.py`、`evals/dataset/frames/build/build.py`、`tests/prompt/test_structured_only.py`。排序改动只影响叠层帧，实现者逐个核对。
- `at_start()` 对叠层帧仍可为真，不改；第 3.3 节的入口清理使它无害。
- prompt 的 task_frame 片段按 `overlay` 投影；不新增 prompt 版本。CP1 要核对 `scene=pc` + `overlay=dialog` 的渲染里有对话文字与整屏文字。

## 5. 验收（对 intent 的可执行化）

1. 冻结的 PC 叠层帧：`dialog_over_menu` 为真，`overlay_of==DIALOG`，`Facts.options`、`cursor` 仍在。
2. 同一菜单清屏后的帧：`CHOICE`。
3. `OVERLAY_ACTIONS[DIALOG]==("a",)` 不变；world SPEC 的“基础方向键所有 overlay 开放”不变。叠层期间模型看到的是 `overlay=dialog`，不再是 `choice`。
4. 商店、YES/NO、数量框、队伍选择等冻结帧仍为 `CHOICE`（G5）。
5. 脚本：见第 6 节序列，`_open`、存取、换箱、`log_off`、入口清理各一条。

## 6. 测试

按 AGENTS.md 十、五：Arrange / Act / Assert 三段，函数名是一句话，不 mock 套 mock。

**decode**（`tests/world/test_screen_text.py` 或同目录新文件，沿用文件里的 `_Memory` 造帧）：

- `test_a_pc_menu_under_a_message_box_hands_the_keys_to_the_dialog`
- `test_the_same_pc_menu_without_the_message_box_is_a_choice`
- `test_a_mart_menu_with_its_greeting_stays_a_choice`
- `test_a_yes_no_box_with_its_question_stays_a_choice`
- `test_a_quantity_box_stays_a_choice`
- `test_an_arrow_in_the_box_over_a_cursor_menu_hands_the_keys_to_the_dialog`（仅当 G4 支持 R1）

**perception**（`tests/world/`）：

- `test_a_pc_frame_under_a_message_reports_overlay_dialog_and_keeps_the_menu_options`

**脚本**（`tests/world/scripts/test_pc_dialog_flow.py`，替身放 `tests/_doubles/`）：先读 `test_scripts_interact.py` 与 `test_screen_wait.py` 看 `ScriptRun` 与脚本控制台怎么造，替身是“按键驱动的帧序列控制台”：收到 `a` 才推进到下一帧，并记录按键。

- `test_open_clears_the_accessed_message_before_choosing_in_the_menu`
- `test_deposit_does_not_return_while_the_stored_message_still_covers_the_menu`
- `test_change_box_waits_idle_then_clears_the_result_message`
- `test_log_off_clears_the_message_then_leaves_the_pc`
- `test_a_leftover_message_is_cleared_before_the_first_choice`
- `test_an_unknown_dialog_over_the_menu_aborts_without_pressing_a`
- `test_a_message_that_never_clears_aborts_with_the_screen_state_in_the_reason`

数字只取 JUnit XML 的 `<testsuite>`。纯 Linux 沙箱无法执行，必须在 Windows 项目 venv 里跑。

## 7. 检查点与允许清单

| CP | 内容 | 允许写入 |
|---|---|---|
| CP0 | 取证，不改生产代码 | `docs/pc_modal_dialog/evidence.md`、冻结帧 fixture、取证用的一次性脚本（放 `scripts/`） |
| CP1 | decode + perception | `pokemon_agent/world/screen_text.py`、`world/interface/domain/screen_text.py`、`world/task_perception.py`、decode / perception 测试、`docs/spec/world/SPEC.md` 的 overlay 段 |
| CP2 | PC 脚本 | `scenes/pc_steps.py`、`scenes/pc.py`、`tests/world/scripts/test_pc_dialog_flow.py`、`tests/_doubles/` 新替身 |
| CP3 | 收口 | 全量相关测试、ruff、`git diff --check`；CHANGELOG 条目文本；`CORRECTIONS.md` 追加 FM-068 修正记录；FM-068 状态更新 |

CP 顺序执行，不并行：CP2 的谓词依赖 CP1 的字段。若测试 fixture 暴露 `tests/integration/` 或 `tests/_harness_fixtures/` 的适配，按“仅限适配断言”列入清单，不放宽不变量。

## 8. 非目标与残余

- 不做通用 JSON 解析、不改 task 分解、不改冻结评测与停摆阈值。
- 不为“相同状态重复无效键”加反馈（FM-068 里提到，另立）。
- 非 PC 叠层帧在箭头熄灭的那一帧仍可能判 `CHOICE`（第 2.3 节）。
- 不以一次真实模型重跑作验收；如需重跑，先过“真实模型与探针前置清单”。

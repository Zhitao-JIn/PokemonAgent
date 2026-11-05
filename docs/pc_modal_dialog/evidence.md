# CP0 取证：PC 菜单叠层对话的真实帧

- 日期：2026-11-05
- 分支：`feat/pc-modal-dialog`（worktree `.worktrees/pc-modal-dialog`，基线 `374c50e`）
- 依据：[`spec.md`](spec.md) 第 2.4 节、[`intent.md`](intent.md)、[FM-068](../failure_modes/FM-068-pc-modal-dialog-misreported-as-choice-causes-noop-loop.md)
- **结论：闸门 G1、G2、G3 不成立；G4 给出了箭头占空比；G5 成立。CP1 起的实施没有开始。**

## 1. 取证方法与可复现入口

| 项 | 值 |
|---|---|
| 环境 | 项目 `.venv`（Windows，CPython 3.12.10），`pokemon_agent.__file__` 指向本 worktree |
| ROM | `assets/rom`（仓库自带） |
| 主存档 | `evals/agent_goal_run/dataset/v20261103_mid_composition/states/mid_pc_deposit_then_capture.state`（M12 的起点，VIRIDIAN_POKECENTER (13,4) 朝北，正对 PC） |
| 补充存档 | `experiment/experiment_states/knowledge/{knowledge_pc_save,knowledge_shop_open_buy_menu,knowledge_battle_pokemon_switch}.state` |
| 取帧脚本 | `scripts/pc_modal_probe.py`（一次性；`--state/--pre/--settle/--keys/--hold/--save`） |
| 冻结帧 | `tests/_doubles/pc_modal_frames.py`（13 帧的原始 `wTileMap` 字节，行 20 byte × 18 行） |

取帧方式：加载存档 → 按键 → **等到 decode 字段（`dialog_text`/`options`/`cursor`/`quantity_box`）连续 20 帧不变**再采样，避免采到打字动画的中间帧。冻结帧是 `wTileMap` 原样字节，不是"渲染成文字再编码"的往返。

复现一帧（例：M12 里那帧 "Accessed Item Storage System."）：

```bash
python scripts/pc_modal_probe.py \
  --state evals/agent_goal_run/dataset/v20261103_mid_composition/states/mid_pc_deposit_then_capture.state \
  --pre 20 --settle --keys a,a,down,a,a --out _cp0_item3.json
```

## 2. 逐条闸门

### G1 —— 不成立

要求：`Accessed …`、存/取结果、换箱提示出现时，`options` 恰好是 R2 的某个菜单族，光标是实心 `▶`。

| 帧 | `options` | `cursor` | 结论 |
|---|---|---|---|
| "Accessed my PC." / "Accessed Item Storage System." 盖在主菜单上（`pc_accessed_item_storage`） | 主菜单 4 项 | `RED's PC`，实心 `▶` | **成立**，与 M12 trace 一致 |
| "PIDGEY was stored in Box 1."（`bill_deposit_result`） | **`[]`** | **空**（队伍列表与比尔菜单的光标全部变成空心 `▷`） | **不成立** |
| "When you change a POKéMON BOX…" / "POKéMON BOX, data will be saved."（`pc_change_box_notice`） | `[]` | 空 | **不成立** |

存入结果的过程被逐帧记录过（从子菜单按 A 开始，每帧读一次）：

```
 0–15   cursor=DEPOSIT  has_cursor=True  opts=3  dlg='What?'
16      cursor=''       has_cursor=False opts=0  dlg=''            ← 菜单光标转空心、选项清空
20–94   cursor=''       has_cursor=False opts=0  dlg='PIDGEY …'    ← 逐字打出
97–135  cursor=''       …                …      arrow=True         ← ▼ 亮
136–    …                                …      arrow=False        ← ▼ 灭
```

即"结果对话盖着菜单"那一刻**没有实心光标、没有选项**；R2 没有可用的菜单族集合，R1 又只有 60% 的占空比（见 G4）。

### G2 —— 不成立

要求：PC 各级菜单稳定、无对话时 `tiles[12][0]` 不是 `┌`。

| 菜单帧 | `tiles[12][0]` | `dialog_text` | 输入归属 |
|---|---|---|---|
| PC 主菜单（`pc_main_menu_clean`） | 非 `┌` | 空 | 菜单 |
| 物品菜单 `ITEM_MENU`（`pc_item_menu`） | **`┌`** | `What do you want to do?` | **菜单**（方向键可移动，已实测） |
| 比尔菜单 `BILL_MENU`（`bill_menu`） | **`┌`** | `What?`（下面是 `BOX No. N` 小框） | **菜单**（`down` 能从 `DEPOSIT PKMN` 移到 `RELEASE PKMN`） |
| 物品列表（`pc_item_list`） | **`┌`** | `What do you want to withdraw?` | 菜单 |
| 队伍列表（`bill_party_list`） | **`┌`** | `What?` | 菜单 |
| 箱子列表（`bill_box_list`） | **`┌`** | `Choose a PKMN BOX.` | 菜单 |

M12 的真实 trace 也印证了同一件事（`sense_frame` 事件）：seq 95 / 236 的物品菜单 `dialog_text="What do you want to do?"`、seq 276 / 286 / 336 / 346 的比尔菜单 `dialog_text="What?"`，全部 `overlay=choice` 且菜单可用。

所以"PC 菜单自己不带对话框文字"这个前提在 `assets/rom` 上不成立：**除主菜单外，每一级 PC 菜单都把提示语写在底部对话框里**。G2 给出的兜底（"候选条件改为 `dialog_text` 非空"）会把这些帧全部算成候选，方向相反。

### G3 —— 不成立

要求：道具列表、宝可梦列表稳定时 `dialog_text` 为空。

- 道具列表：`What do you want to withdraw?`（非空）
- 队伍列表：`What?`（非空）

`_list_open` 不能加 `not dialog_text`，否则道具存取与宝可梦存取的第一步就永远等不到列表。

### G4 —— 已量化，R1 不能单帧用

在 `pc_accessed_item_storage` 与 `bill_deposit_result` 两帧上各连读 96 帧：

| 帧 | `▼` 出现帧数 | 比例 | 最长连续不可见 |
|---|---|---|---|
| `Accessed Item Storage System.` | 58 / 96 | 60.4% | 43 帧（≈0.7 s） |
| `PIDGEY was stored in Box 1.` | 58 / 96 | 60.4% | 43 帧 |

即单帧读不到 `▼` 的概率约 40%，且盲窗有 43 帧。**R1 单独不足以做单帧判据。**

### G5 —— 成立（在现有 `overlay_of` 顺序下）

| 帧 | `options` | 现判 | 说明 |
|---|---|---|---|
| 商店 `BUY/SELL/QUIT` + "Is there anything else I can do?"（`mart_buy_menu`） | `BUY/SELL/QUIT` | `choice` | 不在 PC 菜单族，R2 不误伤 |
| `Is that okay?` + `YES/NO`（`pc_change_box_yes_no`） | `YES/NO` | `choice` | 同上 |
| 数量框 "How many?"（`pc_quantity_box`） | `[]`，`quantity_box=True` | `choice` | 走数量框分支 |
| 队伍选择（`bill_party_list`） | 队伍昵称 | `choice` | 同上 |
| 战斗 2×2 菜单（`battle_menu`） | `FIGHT/PKMN/ITEM/RUN` | `choice` | 无对话框 |

## 3. 对 spec 的直接影响

1. **§2.3 的 R2 不能按原样实现。** 它对 `ITEM_MENU` / `BILL_MENU` 这两类**菜单自己持有输入**的帧为真。按 R2 实现后：
   - decode 会把这些帧标成 `overlay=dialog`（模型于是按 A，替人选掉菜单项）；
   - `_dialog_safe` 为真，脚本会在菜单上按 A；
   - `_menu_ready` 的 `not t.dialog_over_menu` 永远为假，`_wait_pc` 会在 30 次 A 之后 `Abort`。
   这比现状更坏：现状只是"叠层对话被当成 choice"，R2 会把"正常菜单"当成对话。
2. **§3.1 的 `_menu_ready` 里的 `not t.dialog_text` 在本 ROM 上恒假**（`ITEM_MENU`、`BILL_MENU`、物品列表、队伍列表都有提示语），`_open` / `_move_mon` / 换箱 / `log_off` 都会在第一步 `Abort`。`log_off` 例外：主菜单没有提示语。
3. **§1 现状核对的两行需要更正**：
   - `_back_to()` 的"提前返回"**没有复现**。结果对话期间 `options=[]`、`has_cursor=False`，谓词为假；它真正变真的时刻是 `What? + BOX No. N` 那一帧，而那一帧菜单是活的（`down` 能移动光标）。`_back_to` 的语义恰好是对的。
   - `_execute_change_box` 的 `idle_until` **不会**等到 900 帧超时：选完箱子后游戏存完档直接回到比尔菜单（`What? + BOX No. 3`，实心光标），中间没有等 A 的提示。
   - 现有 `wait_for` 的默认 `advance`（`not has_cursor and not quantity_box`）在结果对话帧上为真，会按 A 清掉消息——脚本今天能走通靠的是它。
4. **`ScreenText` 落盘核对**：`ScreenText` 不进 trace（trace 只落 `StepObservation` 的扁平字段与 `DecodedText`）；唯一的 `model_dump` 在 `evals/decode/solver.py`，写进解码产物。铁律 7 的"进 trace"条件未触发，新字段给默认值不构成兼容分支；但如果以后要重放解码产物，`dialog_over_menu` 会是一个只存在于新产物里的键。

## 4. 冻结帧清单（`tests/_doubles/pc_modal_frames.py`）

| 名字 | 内容 | 当前 decode |
|---|---|---|
| `pc_main_menu_clean` | 主菜单，无对话 | `choice`，空 `dialog_text` |
| `pc_accessed_item_storage` | M12 那帧："Accessed Item Storage System." 盖主菜单 | `choice`（缺陷） |
| `pc_item_menu` | `WITHDRAW/DEPOSIT/TOSS ITEM` + "What do you want to do?" | `choice`（菜单活） |
| `pc_item_list` | POTION 列表 + "What do you want to withdraw?" | `choice` |
| `pc_quantity_box` | "How many?" + `×01` | `choice` |
| `bill_menu` | `WITHDRAW/DEPOSIT/RELEASE/CHANGE BOX/SEE YA!` + "What?" + `BOX No. 1` | `choice`（菜单活） |
| `bill_party_list` | 队伍列表 + "What?" | `choice` |
| `bill_deposit_result` | "PIDGEY was stored in Box 1." 盖队伍列表 | `none`（无光标、无选项） |
| `bill_box_list` | `BOX 1..12` + "Choose a PKMN BOX." | `choice` |
| `pc_change_box_notice` | "POKéMON BOX, data will be saved." | `none` |
| `pc_change_box_yes_no` | "Is that okay?" + `YES/NO` | `choice` |
| `mart_buy_menu` | `BUY/SELL/QUIT` + 寒暄 | `choice` |
| `battle_menu` | 战斗 2×2 | `choice` |

## 5. 下一步的三种走法（需要裁决）

| 走法 | 判据 | 代价 |
|---|---|---|
| **A. 窗口探针**（spec 预设的升级路径） | 候选帧上读 `ARROW_WINDOW=48` 帧看是否出现 `▼` | 观测路径要推进模拟器帧；`perceive` 变成有副作用的操作，等待时间与 trace 语义都要另写一页取舍 |
| **B. RAM 文本引擎状态** | 读一个"文本框是否在等按键"的字节（pokered 的 `wTextBoxID` / `wTextDelayFrames` 一类） | 单帧确定、不推进帧；但要新增 RAM 地址（`ram.py` 不在 CP1 允许清单内）、新增契约字段并说明数据来源，spec 的"只用结构（箭头、菜单族）"约束要改写 |
| **C. 收窄 R2 + 脚本侧放宽** | decode 只对**主菜单族**（含 `LOG OFF`）认叠层对话（这一族已实测只有 "Accessed …" 会盖上来）；结果/换箱提示不追求 `overlay=dialog`，脚本用"对话框画着且没有可选光标"作 `advance` | 不推进帧、不动 RAM；但模型在结果提示上仍看到 `overlay=none`，`intent` 里"模态对话一律表达为 DIALOG"的验收要相应收窄；`_dialog_safe` 需要改成"叠层对话 **或** 无可选光标" |

三条都需要设计侧先定，CP1 未开工。

---

# CP1 审计：G6 / G7 / G8（2026-11-05，spec 已改写为走法 C）

> 本节取代第 5 节的三选一：裁决已定为走法 C，判据改为 R-A / R-B（spec 2.3）。审计对象是这两个判据本身。

## 6. 审计口径

判据按 tile 结构计算，不读台词：

| 位 | 判定 |
|---|---|
| `box` | `tiles[12][0] == 0x79`（底部对话框画着） |
| `solid` | 屏上出现 `0xED`（实心 `▶`） |
| `hollow` | 屏上出现 `0xEC`（空心 `▷`） |
| `qty` | `_quantity_box(tiles)` |
| `dex` | `_read_dex_text(tiles) is not None` |
| **R-A** | `box and solid and "LOG OFF" in options and not qty and not dex` |
| **R-B** | `box and not solid and hollow and not qty and not dex` |

三个来源：

1. `tests/_doubles/pc_modal_frames.py` 的 13 张冻结帧（逐帧静态判）。
2. M12 trace 的 **38** 条 `sense_frame` 事件（用 `facts.screen` 的行 12 是否以 `┌` 开头判 `box`，`facts.cursor` 非空判 `solid`，屏上有 `▷` 判 `hollow`）。
3. `experiment/experiment_states/**/*.state` 的 **28** 个存档（逐个 `load_state` 后 decode）。

"输入在对话上"用按键实测：在候选帧上按 `down`，画面不变；按 `a`，对话推进。

## 7. G6（R-B 前置）

| 来源 | R-B 候选 | 实测 |
|---|---|---|
| 13 张冻结帧 | 2：`bill_deposit_result`、`pc_change_box_notice` | 前者 `down` 无变化、`a` 回到比尔菜单；后者 `down` 无变化、`a` 翻到下一页 |
| M12 trace（38 条） | 1：seq 326 `PIDGEY was stored in Box 1.`（与 `bill_deposit_result` 同一状态） | 同上 |
| 28 个 experiment 存档 | 0 | — |

**没有反例，R-B 可用。** 唯一需要说明的边界：`pc_change_box_yes_no` 同时有实心 `YES` 与空心 `▷`，`solid` 为真，因此不进 R-B（它本来就被 `has_cursor` 判成 `CHOICE`，正确）。

## 8. G7（R-A 前置）—— 出现反例，停下

| 来源 | R-A 候选 | 其中真阳性 | **反例** |
|---|---|---|---|
| 13 张冻结帧 | 2 | `pc_accessed_item_storage` | **`pc_item_menu`**：`options = [WITHDRAW ITEM, DEPOSIT ITEM, TOSS ITEM, LOG OFF]`、`dialog_text="What do you want to do?"`、实心光标，但菜单持有输入 |
| M12 trace（38 条） | 17 | 15 条 "Accessed …" | **seq 95、236**：同上的物品菜单帧 |
| 28 个 experiment 存档 | 0 | — | — |

实测证据（CP0 已取）：物品菜单帧上按 `down`，光标从 `WITHDRAW ITEM` 移到 `DEPOSIT ITEM`，`dialog_text` 不变。

**原因**：`LOG OFF` 不只属于 PC 主菜单——`ITEM_MENU` 的第 4 项也是 `LOG OFF`。spec 2.3 里 "`options` 含 `LOG OFF`" 的括号注（"PC 主菜单"）不成立。

## 9. G8（13 张冻结帧的判定）—— 按字面 R-A 不通过

字面 R-A + R-B 下：

| 帧 | 现判 | 新判 | 是否允许 |
|---|---|---|---|
| `pc_accessed_item_storage` | `choice` | `dialog` | 允许（目标） |
| `bill_deposit_result` | `none` | `dialog` | 允许（G6 通过） |
| `pc_change_box_notice` | `none` | `dialog` | 允许（G6 通过） |
| **`pc_item_menu`** | `choice` | **`dialog`** | **不允许**（spec 5.2 要求保持 `CHOICE`） |
| 其余 9 张 | — | 不变 | 允许 |

即 G7 的反例同时打穿 G8。

## 10. 建议的最小收紧（待裁决）

在 R-A 上补一条**排除**（不是放宽）：

> **R-A′**：`box`、`solid`、`options` 含 `LOG OFF`，且 `options` **不含** `WITHDRAW ITEM` / `DEPOSIT ITEM` / `TOSS ITEM`。

按 R-A′ 复核：

- 13 张冻结帧：只有 `pc_accessed_item_storage` 翻成 `dialog`，`pc_item_menu` 保持 `choice`，其余不变 → G8 通过。
- M12 trace：17 个候选中剔除 seq 95 / 236，剩 15 条全是 "Accessed …" → G7 无反例。
- experiment 存档：仍为 0 候选。

其余选择（供参考）：要求 `options` 恰等于主菜单的四项——但主菜单首项随存档变化（`SOMEONE's PC` / `BILL's PC` 等），字面集合会脆。

**当前状态：CP1 未写任何生产代码。** 等 R-A 的收紧口径确认后再实施。

---

## 11. CP1 实现后复核（2026-11-05，R-A 已收紧）

实现：`read_screen_text()` 计算 `ScreenText.dialog_over_menu`（前置：`tiles[12][0]==┌`、无数量框、不是图鉴页），`overlay_of()` 把它排在第一条。R-A 用裁决后的**正向**条件：`options` 含 `LOG OFF`，且含至少一项以 `PC` 结尾的选项；R-B 为“无实心 `▶`、屏上有空心 `▷`”。

13 张冻结帧逐帧判定（`overlay` 为 `overlay_of()` 的输出）：

| 帧 | `dialog_over_menu` | 现判 | 实现后 | 期望 |
|---|---|---|---|---|
| `pc_main_menu_clean` | False | choice | choice | 不变 |
| `pc_item_menu` | False | choice | choice | 不变（G8 的关键项） |
| `pc_item_list` | False | choice | choice | 不变 |
| `pc_quantity_box` | False | choice | choice | 不变 |
| `bill_menu` | False | choice | choice | 不变 |
| `bill_party_list` | False | choice | choice | 不变 |
| `bill_deposit_result` | **True** | none | **dialog** | G6 通过，允许 |
| `bill_box_list` | False | choice | choice | 不变 |
| `pc_accessed_item_storage` | **True** | choice | **dialog** | 目标 |
| `pc_change_box_notice` | **True** | none | **dialog** | G6 通过，允许 |
| `pc_change_box_yes_no` | False | choice | choice | 不变 |
| `mart_buy_menu` | False | choice | choice | 不变 |
| `battle_menu` | False | choice | choice | 不变 |

M12 trace 的 17 个旧 R-A 候选：收紧后剩 **15 个**，逐个都是 “Accessed …”（seq 75/85/125/135/147/155/166/176/186/196/206/217/225/256/266）；seq 95 / 236 的物品菜单不再命中。R-B 仍是 seq 326 一条。`experiment` 的 28 个存档 0 候选。

**结论：G7 无反例，G8 只有允许的三帧翻成 `DIALOG`；正向条件与审计结果一致，未退回排除式。**

---

# CP3 审计：误判扫描、真机走查与 PC 脚本回放（2026-11-05）

> 结论：**前两项通过，第三项触发停止条件**——入口残留 "Accessed …" + 物品存取脚本时，分支比 main 差。未改任何生产代码。

## 12. 误判扫描（离线）

| 语料 | `sense_frame` 事件 | 命中 | R-A | R-B | 命中 scene 分布 |
|---|---|---|---|---|---|
| `Pokemon_Agent_mid_samples/.tmp/**/trace/` | 675 | 57 | 55 | 2 | pc 57 |
| `Pokemon_Agent/.tmp/**/trace/` | 10,435 | 42 | 19 | 23 | pc 42 |
| `experiment/experiment_states/**/*.state` | 28 存档 | 0 | 0 | 0 | — |
| `v20261103_mid_composition/states/*.state` | 13 存档 | 0 | 0 | 0 | — |

- 合计 **11,110 条 `sense_frame` + 41 个存档**，命中 99 次，**全部 `scene=pc`**；非 PC 命中 **0**。
- trace 没有 WRAM，按渲染屏幕的同一组结构位（行 12 以 `┌` 开头、`▶`/`▷`、`│×`、`options`）复算 R-A/R-B；存档走真实 `read_screen_text`。
- 因此「非 PC 界面被误判成对话」的反例为零，无需按 `down` 复核（也没有可复核的候选）。

## 13. 真机界面走查（不调模型）

19 个界面逐一采帧（存档 + 按键），`dialog_over_menu` 全为 False；末帧按 `down`/`up` 再按 `a` 判输入归属：

| 界面 | scene | `dialog_over_menu` | 空心 `▷` | 输入归属 |
|---|---|---|---|---|
| 战斗行动菜单 | battle_menu | False | — | 菜单（方向键移动光标） |
| 招式列表 | battle_menu | False | — | 菜单 |
| “used move” 对话 | battle | False | — | 对话（方向键无效、A 推进） |
| 换人列表（倒下换人，2 只） | battle_switch | False | — | 菜单 |
| 战斗背包列表 | battle_menu | False | — | 菜单 |
| “Use item on which POKéMON?” | battle_menu | False | — | 菜单（单只队伍，方向键无可去处） |
| 开始菜单 | start_menu | False | — | 菜单 |
| 背包 ITEM 列表 | bag | False | — | 菜单 |
| 使用物品 USE/TOSS 子菜单 | bag | False | ✓（底层列表） | 菜单 |
| 队伍列表 + STATS/SWITCH/CANCEL | party | False | ✓（底层列表） | 菜单 |
| 商店 BUY/SELL/QUIT | shop_items | False | — | 菜单 |
| 商店数量框 | shop_items | False | ✓ | 数量框（A 进入报价） |
| 商店确认 “POKé BALL? That will be…” | shop_items | False | ✓ | 对话（A 推进；按 spec 保持 CHOICE） |
| 宝可梦中心治疗对话 | dialog | False | — | 对话（本 ROM 的治疗流程没有 YES/NO，只有说明文字） |
| 命名键盘 | naming | False | — | 菜单 |
| 图鉴列表 | start_menu | False | — | 菜单 |
| 图鉴条目页（DATA 子菜单 / 说明页） | start_menu / pokemon_info | False | ✓（DATA 子菜单） | 菜单 / 对话 |

- **战斗里的空心 `▷`**：这批存档里没有出现。战斗的行动菜单、招式列表、换人列表、战斗背包都画实心 `▶`；被覆盖的菜单是整块替换，不是变空心。已采到的空心 `▷` 全在背包 / 队伍 / 商店 / 图鉴子菜单，均判 False。
- 商店确认帧是“对话持有输入但按 spec 保持 CHOICE”的已知残余（spec 2.3 明列），不是新的误判。

## 14. PC 脚本真机回放（不调模型）

用例来源：`evals/world_script_execute/dataset/v1/cases.jsonl` 的 11 条 `pc_*` 用例；直接经 `WorldConsoleAdapter` + `run_definition` 在 `knowledge_pc_save.state` 上执行，main 与分支各跑一遍。

| 用例 | main | 分支 |
|---|---|---|
| `withdraw_item_ok` / `deposit_item_ok` / `deposit_key_item` / `toss_item_ok` / `deposit_pokemon_ok` / `change_box_ok` / `log_off` | ok / done | ok / done |
| `withdraw_item_missing` / `deposit_item_too_many` / `withdraw_pokemon_missing` / `change_box_range` | 预期拒绝码 | 同左 |

- 11 条全部一致（ok / code / status / summary / 终局读数）；分支在经 `_open` 的用例上多 1 条 `key=""` 的“PC 残留对话清除”步骤记录，**没有多按 A**。
- **入口残留场景**（`mid_pc_deposit_then_capture.state`，先按到 “Accessed …” 再调脚本）：

| 残留 + 脚本 | main | 分支 |
|---|---|---|
| “Accessed POKéMON Storage System.” + `deposit_pokemon` | ok（12 步） | ok（15 步） |
| “Accessed Item Storage System.” + `withdraw_item` | **ok（11 步）** | **aborted（36 步）**：“没等到：WITHDRAW ITEM 菜单出现；屏上是：数量框；How many?” |
| “Accessed Item Storage System.” + `deposit_item` | **ok（11 步）** | **aborted（36 步）**：同上 |
| “Accessed Item Storage System.” + `deposit_pokemon` | aborted（120 步） | aborted（36 步） |

**根因**：`_clear_leftover_dialog` 按 A 不只是清掉 “Accessed …”，它同时**提交了挂起的菜单选择**，直接进入该 PC 的子菜单。`_open` 随后在子菜单上执行 `choose(options[which])`，选中的是子菜单的第 N 项（例如 `DEPOSIT ITEM`），而不是主菜单里的那台 PC；后续等 `WITHDRAW ITEM` 时已经站在存款列表 / 数量框上，只能中止。main 没有这一步，`choose` 在主菜单上本来就是空操作（光标已在目标项），同一个 A 既清消息又进对了菜单，所以能过。

**按停止条件停下**：入口残留 + 物品存取脚本时分支比 main 差，且 CP2 的入口清理并没有真正恢复到“主菜单可操作”。未改任何生产代码或测试。

## 15. 本轮脚本

- `scripts/cp3_scan.py`：trace / 存档的 `dialog_over_menu` 扫描。
- `scripts/cp3_walkthrough.py`：存档 → 按键走查 → 判定 + 输入归属探测。
- `scripts/cp3_pc_replay.py`：PC 脚本真机回放（`--state` / `--case` / `--pre`），可经 `CP3_REPO_ROOT` 在 main 与分支上各跑一遍。

## 16. CP2′ 回放复核（2026-11-05，入口规则重做后）

入口规则改为“沿用挂起的 PC 选择”：`_open()` 读到 `dialog_over_menu` 为真时，只有主菜单光标所在项等于 `options[which]` 才跳过 `choose()`、由 `wait_for` 的 `advance` 按 A 推进；不相等、休眠菜单、认不出的对话都一键不按。CP2 的 `_clear_leftover_dialog` 已删除。

**11 条 v1 `pc_*` 用例**（`knowledge_pc_save.state`，main 与分支各跑一遍）：

| 项 | 结果 |
|---|---|
| ok / code / status / summary | 11 条全部与 main 一致 |
| 记录步数 / 实际按键数 | 与 main 逐条一致（15/11、16/12、12/9、20/15、15/11、19/15、7/5 等） |
| 多余的 `key=""` 清理记录 | **消失**（CP2 每条经 `_open` 的用例多 1 条，现在没有） |

**入口残留场景**（`mid_pc_deposit_then_capture.state`，先手动按到 “Accessed …”）：

| 残留 + 脚本 | main | 分支（CP2′） |
|---|---|---|
| “Accessed POKéMON Storage System.” + `deposit_pokemon` | ok，12 步 / 8 键 | **ok，12 步 / 8 键** |
| “Accessed Item Storage System.” + `withdraw_item` | ok，11 步 / 7 键 | **ok，11 步 / 7 键** |
| “Accessed Item Storage System.” + `deposit_item` | ok，11 步 / 7 键 | **ok，11 步 / 7 键** |
| “Accessed Item Storage System.” + `deposit_pokemon`（挂起项不是本脚本要的那台） | aborted，120 步 / 120 键 | **aborted，0 步 / 0 键**，消息：`挂起的是 "RED's PC"，本脚本要开的是 "SOMEONE's PC"；scene=pc overlay=dialog dialog='Accessed Item Storage System.' options=[…] cursor="RED's PC"` |

- 三种“挂起项匹配”的场景步数与按键数与 main 完全相同，没有多按；不匹配场景一键不按、立即失败，比 main 的 120 次空转好。
- 回放用 `scripts/cp3_pc_replay.py`（新增 `keys` 字段记录实际按键）；main 侧经 `CP3_REPO_ROOT` 指向主工作树跑同一份脚本。
- 回放后 `assets/rom.ram` 被 PyBoy 写过，已用 `git show HEAD:assets/rom.ram > assets/rom.ram` 还原，`git hash-object` 与 `HEAD:assets/rom.ram` 一致（`57ed578…`）。

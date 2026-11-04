# Intent：让 PC 脚本识别并清完覆盖对话

## 要解决的问题

M12 重跑中，PC 主菜单的文字和光标仍留在屏幕上时，游戏弹出了 “Accessed Item Storage System.” 对话框。这个对话框接管按键：方向键不移动菜单，A 才能继续。

当前问题有两个相连原因：

1. **Decode 把背景菜单当成当前控制层。** `screen_text.py::overlay_of()` 先看菜单光标，因而把这类帧标成 `CHOICE`；同时 `strict_dialog` 要求 `not has_cursor`，无法表达“底层菜单仍有光标，但上层对话接管输入”。模型看到 `overlay=choice` 后按方向键，游戏不响应。
2. **PC 脚本会在结果对话仍覆盖菜单时提前判定“已回到菜单”。** 按代码核对，确定存在的路径是 `_back_to()`：它只看目标项在 `options` 且有光标。`_move_mon()` 存/取后等 `_back_to(action)`，而 "… was stored in Box N!" 之类的结果对话覆盖在子菜单上、子菜单光标仍画着，谓词立即成立，脚本在对话仍活动时返回；`_execute_change_box()` 的 `idle_until(_back_to("CHANGE BOX"))` 同理，且 `idle_until` 不按键，无法清对话。`_open()` 的情况需要验证后再下结论：它等的是子菜单首项（`WITHDRAW ITEM` / `WITHDRAW PKMN`），主菜单的 `options` 里没有这两项，“Accessed …” 显示期间谓词为假、`advance` 会按 A，因此“底层菜单选项满足谓词”在现有常量下并不成立。但 `_open()` 的谓词没有排除 `dialog_text`、也没有要求光标，对话与子菜单首项同屏时仍会误过，属于需要补上的加固，而不是已证实的 M12 直接原因。

M12 trace 中第二个 task 开头残留的 “Accessed Item Storage System.” 来自第一个 task 里模型手工操作进入物品存储（FM-068 记录其拼接 JSON 只取首个动作），当时是否经过 PC 脚本尚未核实，实现者先核对 trace 再归因。可以确定的是：decode 的 `overlay=choice` 是模型对着对话连按方向键的直接原因，`_back_to()` 的提前返回是脚本留下结果对话的现存风险。修复必须同时覆盖识别和脚本流程。

## 代码勘察补充（实现前必须先吸收）

### Decode 有两处独立阻碍

- `overlay_of()` 先判 `has_cursor`，所以叠层帧会被判 `CHOICE`。
- 即使调换 `overlay_of()` 的顺序，`read_screen_text()` 里的 `strict_dialog` 仍为假：它要求 `not has_cursor`，并且 `_only_dialog_box()` 要求对话框以外没有任何框线。PC 主菜单自己有框线，所以叠层帧天然不满足。

因此既不能只调换 `overlay_of()` 的判断顺序，也不能只放宽 `strict_dialog`；`strict_dialog` 还被 `scene.py`、`interruptions.py` 以及若干脚本测试使用，改其语义要核对这些调用者。

### 不能凭“有对话文字 + 有光标”就判对话

下列画面里对话文字与有效光标同屏，但接收按键的是菜单：商店的 “Hello! May I help you?” 加 BUY/SELL/QUIT、宝可梦中心的提问加 YES/NO、数量框。叠层对话的判据必须能把它们区分开。候选证据（实现者先用冻结帧或 trace 取证，再定）：

- 对话框内的推进箭头 `▼`（会闪烁，单帧可能缺失，需判断是否能稳定读到）。
- 光标是实心 `▶` 还是空心 `▷`（CHARMAP 已有 `▷`，需确认叠层期间 PC 画的是哪一个；M12 trace 显示 `cursor=RED's PC`，说明至少这次读到的是实心）。
- 对话是否为已打完的提问句。

约束：decode 不得靠具体台词（如 “Accessed”）做匹配。若没有单帧稳定的判据，就增加显式的活动层字段，并写清其数据来源（帧窗口或 RAM 文本引擎状态）。脚本层可以用已知提示语白名单决定“该不该按 A”，这和 decode 的判定是两件事。

### 需要逐个盘点的脚本等待点

| 位置 | 现状 | 风险 |
|---|---|---|
| `_open()` | 子菜单首项在 `options` | 未排除 `dialog_text`，未要求光标 |
| `_back_to()` | 目标项在 `options` 且有光标 | 结果对话覆盖子菜单时误过（`_move_mon`、`_execute_change_box`） |
| `_execute_change_box` 的 `idle_until` | 只推进帧，不按键 | 结果对话活动时无法清除，只会等到预算耗尽 |
| `_move_items` 步骤 3 | `advance=not has_cursor` | 已按 A 推进，但谓词 `_list_open` 不排除活动对话，需核对 |
| `_execute_log_off` | main 上已有：等 `LOG OFF` 且无 `dialog_text` | 方向对，需纳入统一机制，并核对失败信息 |

`pc.py` 的 log_off 等待（提交 `4053d89`）已合入 main，实现时在其上继续，不覆盖不回退。

设计细节与检查点见 [`spec.md`](spec.md)。

## 目标

### 1. Decode 表达当前按键接收层

- 对 PC 主菜单与活动覆盖对话同屏的状态，输出当前活动层为对话（`overlay=DIALOG`），`OVERLAY_ACTIONS[DIALOG]` 仍为 `("a",)`。world SPEC 规定基础方向键在所有 overlay 上物理开放，这条设计决定不在本任务内改动；模型看到的是 `overlay=dialog` 而不是 `choice`。
- 保留底层菜单文字/光标信息供状态理解，但不能用它覆盖“当前谁接收按键”的判定。
- 对话清除后，后续感知应恢复 PC 菜单的 `CHOICE` 状态和菜单按键。
- 不误判战斗菜单、数量框、Yes/No 确认框、图鉴说明框或其他场景。

如果现有字段无法同时表达活动层与底层菜单，先提出并实现最小必要的结构化契约变更，同步 schemas、task perception、动作空间映射和 prompt 渲染；不得只改一个 decoder 布尔条件而留下接口语义不一致。

### 2. PC 脚本负责推进自己流程中的提示

- 打开 PC 后，必须清完 “Accessed …” 提示，再把控制权交给菜单选择逻辑。
- 道具存取、宝可梦存取、换箱等步骤中，若操作结果出现覆盖提示，脚本应按 A 推进到其契约规定的目标菜单，再返回成功。
- 关机前确认对话已清空且 PC 主菜单确实可操作；选择 `LOG OFF` 后确认离开 PC。
- 等待必须有界。只在当前状态确认为脚本预期的对话时按 A；遇到未知界面、提示无法清除、目标菜单未出现时，明确失败并报告当前观测，不循环发无效按键。

## 实现范围

检查并按需修改以下完整链路，而不局限于文件名：

- Decode 与状态模型：`pokemon_agent/world/screen_text.py`、`ScreenText` / `Facts` 及相关解析函数。
- Perception 与动作空间：`task_perception.py`、overlay 对应的按键限制、scene 分类及模型可见的观测渲染。
- PC 共用步骤：`pokemon_agent/world/scripts/scenes/pc_steps.py` 中 `_open`、`_back_to`、`_list_open` 和所有调用者。
- PC 操作收尾：`pokemon_agent/world/scripts/scenes/pc.py` 中存取宝可梦、存取道具、换箱、`_execute_log_off` 的等待和验证。
- 相关测试、CHANGELOG 与 `docs/failure_modes/CORRECTIONS.md`。

请先梳理所有 PC 脚本的状态序列和返回契约，再抽取一致的“清已知对话并确认目标状态”机制，避免每个脚本独自用不同谓词。每个脚本只推进由该脚本触发且内容/场景符合预期的对话，不要无条件按 A。

## 验收条件

1. **解码**：冻结帧含 PC 菜单光标和 “Accessed …” 活动对话时，活动控制层判为对话；清屏后的菜单帧判为可操作菜单。
2. **动作空间与观测**：覆盖对话期间 `overlay` 为 `dialog`，`OVERLAY_ACTIONS[DIALOG]==("a",)` 不变；基础方向键仍按 world SPEC 物理开放，不在本任务内收窄。对话结束后 `overlay` 恢复为 `choice`。
3. **打开流程**：PC 脚本不会在 “Accessed …” 对话仍覆盖菜单时放行（谓词需排除活动对话、要求光标）。它按 A 清除提示，并在对话消失、目标菜单可操作后才继续；脚本入口遇到上一手留下的覆盖对话，也先清再选。
4. **操作收尾**：存取和换箱脚本不会在结果对话仍活动时误报已回到可操作菜单；失败信息包含足以排查的当前 scene、overlay、dialog、options/cursor。关机成功时已离开 PC。
5. **回归保护**：测试覆盖上述叠层帧、动作空间、PC 脚本逐帧序列，并覆盖普通菜单、数量框、确认框等易混淆状态。相关测试与 ruff 通过，`git diff --check` 通过。
6. 保留 episode 连续失败停摆和冻结样本判负语义；不靠移除保护阈值让流程继续。

## 验证环境

项目 `.venv` 是 Windows 环境。pytest、ruff 和 `git diff --check` 必须在 Windows 的项目 venv 里跑；纯 Linux 沙箱无法执行，不得改用系统 Python 代替。测试数字只取 JUnit XML 的 `<testsuite>` 属性。

## 已知非目标

- 不修通用 JSON 解析器对拼接多个对象只取首对象的问题；M12 首次误选 PC 的这项促成因素另行处理。
- 不改 task 分解或 run 的冻结评测重试策略。
- 不以一次 M12 真实模型重跑替代确定性 decoder 与 PC 脚本测试；模型重跑不是本 intent 的首要验收。
- 不对未知对话自动连按 A，也不改变 PC 操作本身的业务规则。

## 证据

- FM-068 原始重跑 trace：`.tmp/mid_samples_20261104/mid_pc_deposit_then_capture_rerun_feedback_20261104/runs/mid_pc_deposit_then_capture#t1/trace/`。task2 开始时同时出现 `overlay=choice`、`cursor=RED's PC`、`dialog_text="Accessed Item Storage System."`；五次 `up` 后画面未变。
- 当前脚本线索：`pc_steps._back_to()` 与 `_open()` 的谓词都不排除活动对话；前者在 `_move_mon` / `_execute_change_box` 里会让结果对话残留，后者需要验证（见“代码勘察补充”）。
- 更完整的失败过程和边界见 [`FM-068`](../failure_modes/FM-068-pc-modal-dialog-misreported-as-choice-causes-noop-loop.md)。

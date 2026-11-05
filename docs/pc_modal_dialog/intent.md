# Intent：让 PC 脚本识别并清完覆盖对话

## 要解决的问题

M12 重跑中，PC 主菜单的文字和光标仍留在屏幕上时，游戏弹出了 “Accessed Item Storage System.” 对话框。这个对话框接管按键：方向键不移动菜单，A 才能继续。

当前问题有两个相连原因：

1. **Decode 把背景菜单当成当前控制层。** `screen_text.py::overlay_of()` 先看菜单光标，因而把这类帧标成 `CHOICE`；同时 `strict_dialog` 要求 `not has_cursor`，无法表达“底层菜单仍有光标，但上层对话接管输入”。模型看到 `overlay=choice` 后按方向键，游戏不响应。
2. **PC 脚本入口不处理残留对话。** CP0 取证（`evidence.md`，在分支 `feat/pc-modal-dialog` 上）否定了原先对 `_back_to()` 的推断：存/取结果与换箱提示出现时，菜单光标变成空心 `▷`、`options` 为空、`has_cursor` 为假，`_back_to()` 的谓词因此为假，不会提前返回；`_open()` 等的子菜单首项也不在主菜单 `options` 里。脚本现在能走通，靠的是 `wait_for` 默认的 `advance`。真正缺的是：脚本入口若遇到上一手遗留的 “Accessed …”，那其实是**挂起的 PC 选择**（主菜单光标所在项就是已选的那台），`main` 靠 `choose` 在光标已对的主菜单上是空操作、A 同时清对话并进对菜单这个巧合能走通匹配的情形，但挂起项与脚本不一致时会空转 120 步；这些行为也没有测试钉住。

M12 trace 中第二个 task 开头残留的 “Accessed Item Storage System.” 来自第一个 task 里模型手工操作进入物品存储（FM-068 记录其拼接 JSON 只取首个动作），当时是否经过 PC 脚本尚未核实，实现者先核对 trace 再归因。可以确定的是：decode 的 `overlay=choice` 是模型对着对话连按方向键的直接原因；脚本侧的现存缺口是入口不清残留对话。修复覆盖识别和脚本入口两处。

## 代码勘察补充（实现前必须先吸收）

### Decode 有两处独立阻碍

- `overlay_of()` 先判 `has_cursor`，所以叠层帧会被判 `CHOICE`。
- 即使调换 `overlay_of()` 的顺序，`read_screen_text()` 里的 `strict_dialog` 仍为假：它要求 `not has_cursor`，并且 `_only_dialog_box()` 要求对话框以外没有任何框线。PC 主菜单自己有框线，所以叠层帧天然不满足。

因此既不能只调换 `overlay_of()` 的判断顺序，也不能只放宽 `strict_dialog`；`strict_dialog` 还被 `scene.py`、`interruptions.py` 以及若干脚本测试使用，改其语义要核对这些调用者。

### CP0 实测事实（决定了判据）

- 只有 “Accessed …” 这一族是“实心光标主菜单 + 对话框”的误判帧。
- 存/取结果、换箱提示帧：`options=[]`、光标变空心 `▷`、`has_cursor=False`，现判 `none`。
- **除主菜单外，每一级 PC 菜单（物品菜单、比尔菜单、物品/队伍/箱子列表）都把提示语写在底部对话框里，且菜单持有输入**。所以“有对话框 + 有光标”不能判对话，`not dialog_text` 也不能当“菜单就绪”。
- 推进箭头 `▼` 只有 60.4% 的帧可见，最长盲窗 43 帧，不能当单帧判据。

据此定案（见 spec 第 2.3 节）：只对“主菜单族 + 对话框”和“休眠（空心）菜单 + 对话框”认对话；不使用 `▼`，不匹配台词；商店、YES/NO、数量框、队伍选择保持 `CHOICE`。

### 脚本等待点盘点（按 CP0 结论）

| 位置 | 结论 |
|---|---|
| `_open()` | 谓词不改；入口加残留对话清理 |
| `_back_to()` | 不会提前返回（结果对话期间无光标）；不改，用冻结帧测试钉住 |
| `_execute_change_box` 的 `idle_until` | 存完直接回菜单，不需要改 |
| `_move_items` / `_list_open` | 列表稳定时 `dialog_text` 非空，**不能**加 `not dialog_text`；不改 |
| `_execute_log_off` | 提交 `4053d89` 已合入，保持 |

## 目标

### 1. Decode 表达当前按键接收层

- 对 PC 主菜单与活动覆盖对话同屏的状态，输出当前活动层为对话（`overlay=DIALOG`），`OVERLAY_ACTIONS[DIALOG]` 仍为 `("a",)`。world SPEC 规定基础方向键在所有 overlay 上物理开放，这条设计决定不在本任务内改动；模型看到的是 `overlay=dialog` 而不是 `choice`。
- 保留底层菜单文字/光标信息供状态理解，但不能用它覆盖“当前谁接收按键”的判定。
- 对话清除后，后续感知应恢复 PC 菜单的 `CHOICE` 状态和菜单按键。
- 不误判战斗菜单、数量框、Yes/No 确认框、图鉴说明框或其他场景。

如果现有字段无法同时表达活动层与底层菜单，先提出并实现最小必要的结构化契约变更，同步 schemas、task perception、动作空间映射和 prompt 渲染；不得只改一个 decoder 布尔条件而留下接口语义不一致。

### 2. PC 脚本入口清理，其余行为用测试钉住

- 脚本入口遇到主菜单上的 “Accessed …” 时，那是**挂起的 PC 选择**，不是可以随手清掉的残留：光标所在项就是已选的那台。是脚本要的那台就沿用（不重选）；不是就不按键、明确失败。入口本来干净时行为不变。
- 存取、换箱、`log_off` 现有等待在冻结帧上的行为（结果对话期间不放行、菜单活的那一帧放行）用测试钉住，防回归。
- 等待必须有界。只在确认为叠层对话时按 A；未知界面不按键，直接失败并报告 scene、overlay、dialog、options/cursor。

## 实现范围

检查并按需修改以下完整链路，而不局限于文件名：

- Decode 与状态模型：`pokemon_agent/world/screen_text.py`、`ScreenText` / `Facts` 及相关解析函数。
- Perception 与动作空间：`task_perception.py`、overlay 对应的按键限制、scene 分类及模型可见的观测渲染。
- PC 共用步骤：`pokemon_agent/world/scripts/scenes/pc_steps.py` 中 `_open`、`_back_to`、`_list_open` 和所有调用者。
- PC 操作收尾：`pokemon_agent/world/scripts/scenes/pc.py` 中存取宝可梦、存取道具、换箱、`_execute_log_off` 的等待和验证。
- 相关测试、CHANGELOG 与 `docs/failure_modes/CORRECTIONS.md`。

请先梳理所有 PC 脚本的状态序列和返回契约，再抽取一致的“清已知对话并确认目标状态”机制，避免每个脚本独自用不同谓词。每个脚本只推进由该脚本触发且内容/场景符合预期的对话，不要无条件按 A。

## 验收条件

1. **解码**：冻结帧含 PC 主菜单实心光标和 “Accessed …” 活动对话时，活动控制层判为对话；清屏后的菜单帧、带提示语的各级 PC 菜单判为可操作菜单（`CHOICE`）。结果/换箱提示帧在 spec 的 G6 通过时判为对话。
2. **动作空间与观测**：覆盖对话期间 `overlay` 为 `dialog`，`OVERLAY_ACTIONS[DIALOG]==("a",)` 不变；基础方向键仍按 world SPEC 物理开放，不在本任务内收窄。对话结束后 `overlay` 恢复为 `choice`。
3. **入口挂起选择**：脚本入口遇到 “Accessed …” 叠层对话时，若主菜单光标所在项就是本脚本要开的那台，沿用它、不重选；不是则一键不按、带状态失败；未知对话同样不按 A。真机回放里与 `main` 相比不退化（`withdraw_item` / `deposit_item` 仍 ok）。
4. **操作收尾回归钉**：`_back_to` 在结果对话帧上为假、在菜单活的帧上为真；失败信息包含足以排查的当前 scene、overlay、dialog、options/cursor。关机成功时已离开 PC。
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
- 当前脚本线索：CP0 实测见 `evidence.md`（分支 `feat/pc-modal-dialog`，提交 `aadeee1`）。
- 更完整的失败过程和边界见 [`FM-068`](../failure_modes/FM-068-pc-modal-dialog-misreported-as-choice-causes-noop-loop.md)。

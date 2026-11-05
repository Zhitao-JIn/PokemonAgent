# intent —— PC 任务链：叠层对话下如实呈现，跨 task 交接真实状态

> 流程位置：**intent.md**（待用户确认）→ spec → plan → 落码
> 日期：2026-11-05（Europe/Berlin）
> 关联：`docs/failure_modes/FM-068`（overlay 误分类，已修）、`FM-069`（挂起选择，已修）、`FM-070`（方向键空转，原因未验证）；
> `docs/pc_modal_dialog/{intent,spec,evidence}.md`；`pokemon_agent/world/action_space.py`、`pokemon_agent/world/screen_text.py`、
> `pokemon_agent/prompt/tasks/decompose/v16/prompt.md`、`pokemon_agent/harness/task/perceive/`。
> 证据：`.tmp/mid_samples_20261105/m13_retry/runs/mid_pc_change_box_withdraw_lead#t1/trace/`（下文 seq 均指此 trace）与 `report.md`。
> 本文只写最终意图；字段、函数、数值与实施顺序归 spec。

---

## 一、一句话意图

游戏被一个接管按键的叠层对话占住时（典型：PC 的 `Accessed …` 挂起选择），系统里每个读到这一帧的角色——执行器、judge、规划器、摘要——必须得到**同一个真实结论**：此刻谁在接收按键、要先做什么。PC 这类脚本接管的场合，任务要朝"用脚本完成"写，而不是朝"手搓按键"写。一次错选不得被记成"正确经验"带进下一个 task。

## 二、背景：M13 重试暴露的五处断点

FM-068 修好了"识别"：seq 296 的帧已是 `overlay=dialog`。M13 说明识别之后下游还有五处各自失真，模型只是最后一环。

| # | 环节 | 事实 | 证据 |
|---|---|---|---|
| 1 | 呈现 | `overlay=dialog` 的同一帧里，`options` / `cursor` / `option_layout`（"竖排 4 项……上/下 移动光标"）仍按活动菜单输出；而知识库规则写"先确认 overlay 是 choice 再用方向键"。两者矛盾，执行器（输出仅 `{"action":"up"}`，5 token，无推理）跟着字段走 | seq 296、304 的 prompt |
| 2 | 规划 | seq 294 的 `why` 把现场写成"PC 顶层菜单"，提到"先 back 退出"，但执行器只看得到 goal，goal 写的是"从 PC 用户菜单选择 SOMEONE's PC"，没有"先推进对话"，且是按键级措辞 | seq 292、294、295 |
| 3 | 判定 | judge 四次把该帧读作"PC 用户菜单……菜单可操作"，seq 313 明写"上一步 up 未使光标移动"，结论仍是 continue | seq 313/323/333/343 |
| 4 | 记忆与知识 | task 1 摘要的"关键决策"写"down 将光标从 SOMEONE's PC 移到 RED's PC……方向正确"，task 2 的背景索引原样带入；知识检索 refs 里没有任何 PC 文件，没有一处说明 SOMEONE's PC 才是宝可梦存储；开机菜单光标本来就停在 SOMEONE's PC，模型主动 `down` 离开 | seq 35、42、163 的 prompt；seq 301 |
| 5 | 脚本 | PC 场合 `covered_by_script=true`，7 个 `pc_*` 脚本在列表里，29 个外层 act 全是按键。列表只有用途与参数，没有适用条件，而规则正文说"适用条件满足时可直接调用"；首轮规划本来打算交给脚本 | seq 13、42；report |

另有一个状态交接问题：task 2 因预算耗尽停在 `Accessed my PC.` 挂起选择上，task 3 在这个现场起步。挂起项（RED's PC）与目标（SOMEONE's PC）不一致时，FM-069 的脚本入口规则是"一键不按直接失败"，所以连脚本路径也走不通，必须先由按键把状态退回顶层菜单。

## 三、要达成什么

1. **如实呈现输入持有者。** 帧里"当前谁接收按键"与"底层残留的菜单信息"要能被读者区分。残留菜单的选项、光标、布局提示不得以活动菜单的形态出现。
2. **判定与规划读同一份现实。** 规划器、judge、执行器对同一帧的现场描述同源，不各自从原始字段重新解读。（spec 核对：三者现在已经共用 `task_frame` 渲染，同源已成立；要修的是这份共同渲染本身的歧义，以及三份规则文本。）
3. **失败经验不得肯定导致失败的动作。** 摘要对"关键决策"的评价要和该动作的结果挂钩；导致终止的选择不能被记成正确。
4. **补上 PC 领域知识。** SOMEONE's PC 是宝可梦存储，RED's PC 是道具存储；`scene=pc` 的检索必须召回。
5. **脚本接管场合的任务写法和可发现性。** 目标按业务结果写；脚本的适用条件让执行器看得见。适用条件写在脚本自己的说明里，沿用 `walk_to` 的做法（D2 已定）。
6. **重复无进展有反馈。** 同一动作前后观测连续不变时，后续决策读得到这一事实（承接 FM-070 的方向）。

## 四、设计约束（不得破坏）

- **基础按键所有场合开放**：`compute_action_space` 的后置条件和 `pc_modal_dialog` intent 都把它定为 world 的既有决定。D1 已定方案 B，本意图不改。
- **FM-069 的脚本入口规则不变**：挂起项就是目标则沿用，否则一键不按直接失败。
- **模块独立（铁律 2、3）**：brain 不 import world / memory；"诚实呈现"的转换落在门面层（`direct/` / `mcpclient/`）和 world 的观测数据上，不让 brain 认识 PC。
- **prompt 走注册表新版本（第六节）；知识走知识库，不写进代码。**
- **不兼容旧数据（铁律 7）**：记忆、摘要、trace 格式若变，合入后清旧数据重生成，不写读旧格式的分支。
- **按键响应结论必须真机验证**：FM-069 的教训——设计假设从静态帧推出、测试替身按假设编排，会一路通过验收。"某状态下哪些键有响应"一律由真机按键回放得出。
- **不为样本写特判**：代码、知识里不出现 `mid_pc_change_box_withdraw_lead` 之类的样本名或其具体答案序列。

## 五、明确不做

- 不改 12 步 task 预算、stall 阈值、`episode_stall_limit`、`continue_on_fail` 语义。
- 不收窄动作空间（D1 方案 B）。
- 不重做 decode 分类（`a056225` / 855 已合入）。
- 不动 choose 的 thinking 配置与"只输出 JSON、不输出推理"的输出契约；这是一个独立实验变量，若要试另开。
- 不改既有 task / episode / run 蒸馏的整体结构，只涉及"关键决策"评价这一处（第七节第 4 条）。
- 不把"dialog 时只能按 A"设为默认验收条件（沿用 FM-070 的约定）。
- 不要求规划器在脚本接管场合优先写脚本目标（D2 已定，只做展示）。

## 六、需用户拍板

**D1（已定，2026-11-05）：方案 B。动作空间不变，修呈现、规划、judge、反馈。真机矩阵显示 B 不足时，再回到 A 并同步修订 world SPEC 与 FM-070。** 以下保留两案对照作决策记录。

用什么手段让模型不在无响应的键上重复：
- 方案 A：对话接管输入时收窄动作空间到有响应的键。要推翻 world "基础按键全开"的既有决定和 FM-070 的约定，且 `OVERLAY_ACTIONS` 里 dialog 对应 `("a",)` 的事实说明这条规则曾经存在又被放开，原因要先查清。
- 方案 B（推荐）：动作空间不变；呈现、规划、judge、反馈四处如实（第三节 1、2、6）。逃生口保留：decoder 一旦误判，模型仍可用全部键自救。
- 取舍：B 更慢见效，且依赖模型读懂；A 立竿见影，但把"哪些键有响应"的判断固化到动作空间里，decoder 误判时模型无路可退。建议先做 B，spec 阶段的真机矩阵若显示 B 不足再回到 A，并同时修订 world SPEC 与 FM-070。

**D2（已定，2026-11-05）：脚本适用条件沿用 `walk_to` 的做法。** `walk_to` 的适用条件写在脚本自己的说明里：world 侧 `catalog.py` 的 `description`（"可用于抵达坐标、接近 NPC……目标是门时不会进入，应改用 exit_map 查询出口"）加 `return_description`（返回码含义），prompt 的"用途"直接取自它，prompt 侧不另做渲染；`mcp_servers/world_script_tools/` 里的 docstring 是平行副本。`pc_*` 脚本现在只有一句用途，按同样写法补"何时使用 / 不适用情形"，落点是 world 的 `PC_SCRIPTS`，MCP docstring 同步并加一致性测试（spec C9）。只做展示，不加"规划器优先写成脚本能完成的业务目标"这类拆解规则。

## 七、spec 阶段需落实的前提

1. **真机按键回放矩阵**：`Accessed my PC.`、`Accessed Item Storage System.`、`Accessed POKéMON Storage System.` 三种挂起帧（含 seq 296 同帧）下，`a` / `b` / 方向键 / `start` 的实际响应与落点。已知旁证：task 2 里 `b` 作用于 `Accessed Item Storage System.` 后出现了 `What do you want to do?`（seq 245→246），说明 `b` 在对话上也会推进，但挂起对话是否同样，必须回放确认。
2. `facts.options` / `cursor` / `option_layout` 的生产与消费链：decoder → 任务感知 → prompt 渲染 → decompose / judge / choose。确定"标注为非活动"的落点（遵循"渲染跟着数据形状放"），以及规划器与 judge 的"现场"是否同源。
3. 规划器如何拿到起步现场、goal 措辞规则；"从当前挂起状态起步"的第一步由谁写进 goal。
4. 摘要的"关键决策"素材里是否带每个动作的结果标注；task 2 背景索引的渲染与这一段的关系。
5. PC 知识文件的归属，以及 seq 301 的 query 已带 `scene:pc`、refs 却不含 PC 文件的原因（索引缺失还是排名）。
6. 脚本在三种挂起帧下的失败反馈，能否把模型引向下一步（先把状态退回顶层再选）。
7. 无进展反馈：stall 检测现有的键（位置、overlay、光标、对话、scene、动作）与要新增的"连续不变次数"信号如何进入 choose 的输入。
8. **`pc_*` 脚本说明的补写**：对照 `walk_to` 的结构（用途 + 何时使用 + 不适用情形），逐个补 `pc_*` 脚本（主落点 `world/scripts/scenes/pc.py::PC_SCRIPTS`，MCP 平行副本在 `mcp_servers/world_script_tools/pc_items.py` / `pc_pokemon.py`）；先确认 `description` 经能力掩码 → prompt "用途"一栏原样到达执行器，多行不被截断；条件内容取自真机回放与 FM-069（例如入口挂起项与目标不一致时脚本一键不按直接失败，需先把状态退回顶层菜单）。
9. 与 `feat/layered-context`（brain_scope）、`codex/mid-samples-20261104` 两个分支的文件重叠，派工前跑 `.coordination/overlap.py --main main`。

## 八、验收

**机械可验**（冻结帧 + FakeLLM，不连网、不调真实模型）：

1. 以 seq 296 的冻结帧渲染执行器 prompt：不再出现把残留菜单当活动菜单的操作提示，并明确指出接收按键的层。
2. 同一冻结帧经规划器与 judge 渲染：现场描述与执行器一致（同源断言）。
3. 摘要的正/负样本判据与 task 终局挂钩，并在渲染出的摘要 prompt 中可见（对固定样例整段相等断言）。素材里本来没有预先标注——逐键正负是摘要模型自己判的（spec 核对 #5）。摘要产出质量属真实模型验证，不进机械验收。
4. `scene:pc` 的检索必须召回 PC 知识文件；检索用本地 embedding，结果确定。
5. `pc_*` 脚本说明含适用条件，并经渲染原样出现在执行器 prompt 的脚本列表里（冻结帧断言）。
6. FM-069 的挂起场景回放矩阵与 11 条 v1 `pc_*` 用例不比 `main` 差；全量测试与 `ruff check . && ruff format .` 通过。

**真实模型验证**（串行，固定样本 M12 / M13，次数由 spec 定；真实模型花费每 20 元停下确认）：判据不看单次通过——FM-070 已指出"模型恰好选对不是证据"。看四个指标：
(a) 同一无响应键连续重复次数，目标 ≤2；
(b) 选 RED's PC 的次数；
(c) 使用 `pc_*` 脚本的 task 占比；
(d) 终局通过率，仅作参考。

## 九、与既有设计的关系

- 承接 `pc_modal_dialog`：它解决"识别"和"脚本入口"，本意图解决识别之后下游的呈现、判定、规划、记忆和脚本引导。
- FM-070 记录"原因与修复尚未验证"；本意图把其中可验证的断点拆开，修复后在 FM-070 追加验证记录，并为第二节 1–5 补登新模式。
- D1 已定方案 B，不触碰 world SPEC。若真机矩阵证明 B 不足而转方案 A，须同步修订 world SPEC、`pc_modal_dialog` intent 的"基础按键全开"一句和 FM-070。
- 状态：D1、D2 均已定，intent 待最终确认后进入 spec。

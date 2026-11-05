# spec —— PC 任务链：叠层对话下如实呈现，跨 task 交接真实状态

> 流程位置：intent.md（已确认，`ae4abbf`）→ **spec.md** → plan → 落码
> 日期：2026-11-05（Europe/Berlin）
> 基线：`main` @ `ae4abbf`
> 前置：[intent.md](intent.md)（D1 方案 B、D2 沿用 `walk_to` 写法）；`docs/pc_modal_dialog/{spec,evidence}.md`；FM-068 / 069 / 070
> 本文定契约、检查点与验收；检查点的允许清单与派工顺序归 plan。

---

## 一、现状核对：intent 的说法 vs main 代码

| # | intent 的说法 | main 实际 | 处理 |
|---|---|---|---|
| 1 | 关联写 `decompose/v13` | 生效版本：`decompose v16`、`decide_action v18`、`judge_success v14`、`summarize_task v10`、`summarize v8`、`memory_records v6`、`task_frame v1`（`prompt/registry.json`）。M13 trace 的 prompt 也是这几版 | 修正 intent |
| 2 | 第三.2 / 七.2：规划器、judge、执行器"读同一份现场"，要求同源 | **已经同源**：`decide_action v18`、`decompose v16`、`judge_success v14` 都用 `compose("task_frame", …)` 渲染当前帧。规划器把现场读成"PC 顶层菜单"是对同一份渲染的**解读**，不是来源不同 | 目标改为：共同修 `task_frame`、历史渲染和三份规则文本，不做"同步来源" |
| 3 | 帧的"叠层对话"信息可供下游使用 | `ScreenText.dialog_over_menu` 只在 `world/screen_text.py` 与 `world/scripts/scenes/pc_steps.py` 里；**prompt 层与 schemas 层都看不到这个标志**。prompt 层只有 `overlay` / `options` / `cursor` / `option_grid` / `cursor_cell` | 见 C1：不新增字段，prompt 层用谓词推断 |
| 4 | 呈现问题在"帧字段" | 两处独立：(a) 当前帧：`scene=pc` 属 `covered_by_script`，`task_frame/v1` 的该分支无条件输出 `- cursor: <光标项>`，并附整屏 `screen`（含 `▶`）；(b) **历史**：`memory_records/v6` 的 `_option_layout()` 只看 `option_grid` 与 `cursor_cell`，**不看 overlay**，所以 `overlay=dialog` 的历史帧也印出"竖排 4 项……上/下 移动光标"。M13 的 `option_layout` 行来自 (b)，不是当前帧 | 两处都改（C2、C3） |
| 5 | 第二.4 / 验收 3：摘要"素材里没有每个动作的结果标注" | 素材里**本来就没有**预标注。`summarize_task v10` 让摘要模型**自己逐键判正/负样本**，判据是"对比『做了』与『之后变成』两份快照（位置、朝向、场景、覆盖层、对话框、地图编号），推进目标的是正样本"，**只看这一键前后变没变，不看 task 终局**。`down` 把光标从 SOMEONE's PC 移到 RED's PC，快照变了，所以判正。episode 级 `summarize v8` 再把它复述成"仅有最初选择 RED's PC 的方向正确" | 修正验收 3；修复落在判据文本（C7） |
| 6 | D2：适用条件写在脚本 docstring，prompt 不另渲染 | prompt 的"用途"取自 **world 侧** `ActionEntry.description`（`world/scripts/catalog.py`；PC 脚本在 `world/scripts/scenes/pc.py::PC_SCRIPTS` 经 `pc_definition._def` 组装）。`mcp_servers/world_script_tools/*.py` 的 docstring 是**平行副本**（给 MCP 工具描述用），内容目前一致但无测试钉住。`walk_to` 的写法在 world 目录：`description` 写"用途 + 可用于 + 不适用"，`return_description` 写返回码含义 | 修正 D2 落点：改 world 定义为主，MCP docstring 同步，并加一致性测试（C9） |
| 7 | 第七.7：stall 信号如何进 choose 输入 | `stall_key` / `stall_count` 在 `TaskState`，只被 `review_and_judge`（停摆终止）与 trace 使用，**不进任何 prompt**。历史渲染已有"同一帧，不重复贴"的去重文字，但没有"这一键没效果"的明说 | C4：从历史条目纯渲染推出，不引入 harness 状态耦合 |
| 8 | 基础按键所有场合开放 | 确认：`world/action_space.py` 后置条件"所有场合开放后端支持的基础按键"；`scene=pc` 为脚本接管场合，`names` 为空后再补基础键 | D1-B 不动 |
| 9 | 知识库缺 PC 文件 | seq 301 的 `read_knowledge.refs` 为 `menu_and_choices` / `battle_confirmation` / `wild_encounters` / `dialogue_interaction` / `pokemon_center`（均 `.md`），无 PC 文件。**知识文件的物理位置本次核对没有定位到**（`config.json` 无 knowledge 键，全仓 grep 超时） | CP0 第一步：定位知识库目录与检索索引机制 |
| 10 | 第七.1：需要真机按键矩阵 | 工具已有：`scripts/cp3_walkthrough.py`（存档 → 按键 → 输入归属）、`scripts/cp3_pc_replay.py`、`scripts/pc_modal_probe.py`。`evidence.md` §13 的 19 界面表里**没有** `Accessed …` 挂起帧本身的按键响应；M12/M13 trace 只给出间接旁证 | CP0 补做（第三节） |

**对旧决定的修订**：无。D1-B 保持 world SPEC 与 FM-070 的"基础按键全开、不以收窄动作空间判定"；FM-069 的脚本入口规则不动。

## 二、契约

### C1　叠层对话谓词（单一定义，不新增字段）

prompt 层新增一个纯函数 `menu_under_dialog(observation) -> bool`，判据：`overlay == "dialog"` 且 `options` 非空。

- **不加新字段**：加字段会改 `ActRecord.Observation.Facts`、评测存档和已落盘记忆，按铁律 7 要整库清空重打；而本状态在既有字段里已可区分——普通对话没有 `options`，休眠菜单（R-B 的空心 `▷`）`options` 为空，两者都不命中。
- **一处定义，多处调用**：`task_frame`、`memory_records` 都调这一个函数；谓词落点遵循"渲染跟着数据形状放"，放 prompt 层的观测记录旁。
- **门禁**：CP1 用 `scripts/cp3_scan.py` 扫 M12 / M13 trace 与 28 个实验存档，命中集合必须**恰好等于** `pc_modal_dialog` 已确认的 R-A 帧（M12 的 15 条 `Accessed …` 与 M13 同类帧）。多出任何一帧（商店确认、数量框等）就停下，改用显式字段方案重新评估。

### C2　当前帧（`task_frame` 新版本 v2）

`menu_under_dialog` 为真时：

- 照常输出 `overlay: dialog` 与对话文字；
- **新增一行**明说输入归属：对话持有按键，只有 `a`、`b` 推进对话，方向键与 `start` 此刻不响应（CP0 实测，见第三节）；
- `cursor` 行改标为"底层菜单光标（当前不活动）"，不再以活动光标的措辞出现；
- 整屏 `screen` 原样保留（它是游戏自己写出来的字，是地面真相）；
- 谓词为假时输出与 v1 逐字相同。

措辞已按 CP0 矩阵定稿：三种挂起帧（含 SOMEONE's PC 两页）上方向键与 `start` 全部无响应，`a`、`b` 同落点。引用“方向键有响应”的对照只能用活动菜单（S4）的 `down`，`up` 在第一项不环绕。

### C3　历史渲染（`memory_records` 新版本 v7）

`menu_under_dialog` 为真的历史观测：不输出 `option_layout`（含"上/下 移动光标"）；`options` / `cursor` 行改标"底层菜单（当前不活动）"。其余渲染与 v6 逐字相同。

### C4　无效按键标注（同在 `memory_records` v7）

历史条目里，若某键的"之后变成"与"当时看到"在停摆键涉及的字段上相同（位置、overlay、光标、对话文字、scene——以 `Facts.stall_key_part()` 为准），在该条目明写"此键前后画面无变化"；同一个键连续无变化时写"连续第 N 次"。纯渲染函数，从相邻两条记录推出，不读 `TaskState`，不改任何存储字段。

### C5　规则文本（三份 prompt 新版本）

- `decompose v17`：把"它能按的键由屏幕上盖着什么决定：单纯的对话框……只有 `a`；其余情况：方向键……"改写为与 world 现实一致的说法——键物理上都可按，但**对话盖着菜单时按键归对话**，方向键不响应；并加拆解规则：起步现场是对话覆盖时，task 的 goal 以"先推进对话"开头，且不得把残留菜单描述为可操作的"顶层菜单"。
- `decide_action v19`：`▶` 图例补"对话盖着菜单时底层 `▶` 非当前层"；加"同一键前后画面无变化时更换做法"与 C4 标注呼应的一句。
- `judge_success v15`：同样的归属规则；判官运行在选下一步动作之前，只能看到已执行的动作，所以规则写成它真能看到的形态：最近几步里同一个键被标注"此键前后画面无变化"（尤其连续标注）时，在判定理由里指出这些按键没有产生进展、不得算作推进的证据，并说明需要换做法。（修订 2026-11-05：原稿写"本步建议同一动作"，判官无"本步"输入，CP2 执行方据实停下。）
- **越权守卫的口径**：只扫本次新增或改写的规则文字，不含样本名与 PC 专属词；继承自旧版的既有示例（如 `decompose v16` 里已有的 PC 示例）不在守卫范围，也不改。

### C6　不变量：world 与动作空间不动（D1-B 的机械表达）

本任务全程不改 `world/action_space.py`、`world/screen_text.py` 的分类逻辑、`OVERLAY_ACTIONS`、`WorldPort` 契约与脚本执行逻辑。验收用 `git diff <基线> -- pokemon_agent/world/` 的文件集合钉住：只允许 `world/scripts/scenes/pc.py` 的 `description` / `return_description` 文字变化（C9），其余 world 文件零改动。

### C7　摘要的正/负样本判据

- `summarize_task v11`：逐键判正/负时，**先读 task 终局**（`termination`、`reason`、goal 判据，素材里已有"结果"），再判每一键：一个键即使让快照变化，只要它把执行带进了随后被整段序列证明是死路的分支，就判负样本，并进 `failure_points`；`critical_decisions` 不得把这类键写成正确。
- `summarize v9`（episode 级）：不得把 task 级已列为失败点的动作，写成"方向正确"。
- 机械可验的只有**输入侧**：渲染出的摘要 prompt 含终局字段与新判据文本（固定样例整段相等）。摘要产出的质量属真实模型验证。

### C8　PC 领域知识

新增一份 PC 知识，要点（以 CP0 真机矩阵核实后定稿）：

- `SOMEONE's PC` 是宝可梦存储（Bill's PC）；`RED's PC` 是道具存储；`PROF.OAK's PC` 是图鉴评价；`LOG OFF` 关闭。
- 选中后弹出的 `Accessed …` 是**挂起的选择**，不是可无视的提示：对话期间方向键与 `start` 不响应；`a` 与 `b` 都推进对话并进入该 PC 的子菜单（CP0 实测，`b` 并非退出）。SOMEONE's PC 有两页（`Accessed someone's PC.` → `Accessed POKéMON Storage System.`），再推进才到存储菜单。
- 走错分支时的退路：RED's PC 分支 `a,a,b` 回到主菜单，光标复位到 `SOMEONE's PC`（CP0 两存档一致；M13 seq 85、135、206、256 四次观测一致）。进 SOMEONE's PC 需 2 个 `a` 到 `WITHDRAW PKMN` 菜单。
- 检索：`scene:pc` 的查询必须召回这份知识；若是索引缺项，补索引，若是排名问题，用 CP0 定位出的机制解决，不在代码里硬编码。

### C9　`pc_*` 脚本说明（沿用 `walk_to` 的结构）

- 改 `world/scripts/scenes/pc.py::PC_SCRIPTS` 的 `description`（经 `_def` 进入 `ActionEntry.description`），每条按"用途 + 可用于 + 不适用/前置"写；需要时给 `return_description`，写明失败码含义。
- 必须写进的前置（取自 FM-069 与 CP2′ 回放）：入口遇到 `Accessed …` 挂起项且不是本脚本要开的那台时，脚本**一键不按直接失败**，并报出挂起项与期望项；此时应先用按键把状态退回主菜单。
- `mcp_servers/world_script_tools/pc_items.py`、`pc_pokemon.py` 的 docstring 同步为同一文字。
- **新增一致性测试**：对 `pc_*` 的每个名字，MCP docstring 必须等于 world 定义的 `description`。理由：核对 #6 显示两处是平行副本，今天一致只是巧合，不能靠人记。
- 脚本的执行逻辑、检查函数、等待点一概不动。

## 三、CP0：真机按键响应矩阵（先于一切生产改动）

方法：`scripts/cp3_walkthrough.py` 的存档 → 按键 → 判输入归属流程，不调模型，输出到 `docs/pc_task_chain/evidence.md`。

| 起始状态 | 取得方式 | 逐个试的键 |
|---|---|---|
| S1　`Accessed my PC.`（挂起 RED's PC） | 开机 → `down` → `a` | `a`、`b`、`up`、`down`、`left`、`right`、`start`（每次从同一存档重来） |
| S2　`Accessed Item Storage System.` | S1 再 `a` | 同上 |
| S3　`Accessed someone's PC.`（挂起 SOMEONE's PC，第一页） | 开机 → `a` | 同上 |
| S3b　`Accessed POKéMON Storage System.`（SOMEONE's PC 第二页） | S3 再 `a` | 同上 |
| S4　道具菜单 `What do you want to do?` | S2 再 `a` | `b`、`up`、`down`（对照；`up` 在第一项不环绕，实测只有 `down` 移动光标） |

每格记录：画面是否变化；变化后的 scene / overlay / dialog / cursor；`谓词 menu_under_dialog` 取值。

另测两条**恢复路径**并记步数与终态：S1 → `a`,`a`,`b` 能否回到主菜单且光标在 `SOMEONE's PC`；S3 → 直接到宝可梦存储菜单需要几个 `a`。

**停止条件**：矩阵里只要出现"对话期间方向键**有**响应"的挂起帧，停止，回到 intent 重新讨论 C2 措辞与 D1；矩阵结论与 intent 第二节的假设不符时同样停止。这是 FM-069 的教训：设计假设不能只靠静态帧。

CP0 同时定位知识库目录与检索索引机制（核对 #9），结果写进同一份 evidence。

**CP0 结论**（862，`56804e8`，详见 `evidence.md`）：

- 两存档 × 31 格逐格一致：S1/S2/S3/S3b 上 `a`、`b` 推进，`up/down/left/right/start` 全部无变化；S4 上 `b` 回主菜单、`down` 移动光标、`up` 无变化。停止条件未触发。
- 恢复路径：R1 S1 → `a,a,b` 回主菜单且光标 `SOMEONE's PC`、对话清空；R2 S3 → 2 个 `a` 到 `WITHDRAW PKMN` 菜单。
- 知识库：`memory/knowledge_memory/*.md` 共 14 条、git 跟踪；`LocalMemoryStore` 倒排 + 向量，检索不传 metadata 过滤；PC 相关词零命中，**召回不到是缺文件**，不是排名或索引问题。离线复现 seq 301 的 refs 与 trace 逐项相同。

## 四、检查点

| CP | 内容 | 依赖 |
|---|---|---|
| CP0 | 真机矩阵 + 知识库定位；只写 `docs/pc_task_chain/evidence.md` 与一份新探测脚本，**不改生产代码** | — |
| CP1 | C1（谓词 + 扫描门禁）、C2（`task_frame` v2）、C3 / C4（`memory_records` v7）；registry 切换；渲染 golden 更新 | CP0 |
| CP2 | C5：`decompose v17` / `decide_action v19` / `judge_success v15` 规则文本；registry 切换 | CP1（措辞引用 C2 的标注） |
| CP3 | C7：`summarize_task v11` / `summarize v9`；registry 切换 | CP0 |
| CP4 | C8 知识 + C9 脚本说明与一致性测试 | CP0 |
| CP5 | 真实模型验证（只读运行，不改代码），报告写进 evidence | CP1–CP4 |

CP1、CP2、CP3 都会改 `prompt/registry.json`，不得并行；派工前跑 `.coordination/overlap.py --main main`，并检查 `feat/layered-context`、`codex/mid-samples-20261104` 两个分支与 `prompt/` 下文件的重叠。

**机械后果提前登记**（FM 与 skill 里的已知流程错误）：
- 每个 prompt 新版本要同步 `meta.json`、`registry.json`；`tests/prompt/test_d9_render_goldens.py`、`tests/prompt/test_memory_tree_render.py` 引用版本号与渲染样例，改版本要适配；`scripts/check_prompt_boundary.py` 必须通过。
- `evals/choose_single_node/__main__.py` 引用了版本串，CP2 后核对。
- 新版本不兼容旧版本数据（铁律 7）：不写读旧版本渲染的分支；旧版本目录是否保留，按 `prompt/` 既有惯例（旧版本目录目前都保留）。
- 新增测试放 `tests/prompt/`、`tests/world/`，文件名全仓唯一。

## 五、验收

**机械可验**（冻结帧 + FakeLLM，不连网、不调真实模型）：

1. **谓词门禁**（CP1）：扫描命中集合 = 已确认的 R-A 帧集合，多一帧即失败。
2. **当前帧渲染**：以 `tests/_doubles/pc_modal_frames.py` 里的 `Accessed …` 冻结帧渲染 `task_frame`：含输入归属行、`cursor` 行带"不活动"标注；谓词为假的帧（普通对话、真菜单、商店、数量框）渲染与 v1 逐字相同。
3. **历史渲染**：同一冻结帧进历史：不含"上/下 移动光标"；连续无变化的按键序列整段逐字相等断言（含"连续第 N 次"）。
4. **三角色同源**：同一冻结帧经 `decide_action` / `decompose` / `judge_success` 渲染，其中"当前现场"片段**字符串相等**。
5. **规则文本**：三份新 prompt 含归属规则文字；旧"单纯的对话框……只有 `a`"一句在 `decompose` 新版本里不再出现。
6. **摘要输入侧**：`summarize_task v11` 的渲染 prompt 含终局字段与新判据文字（固定样例整段相等）。
7. **知识召回**：对 `scene:pc` 查询（M13 seq 301 的 query 原文），PC 知识进入召回结果；检索用本地 embedding，结果确定。
8. **脚本说明**：`pc_*` 的 MCP docstring = world `description`（一致性测试）；渲染进 prompt 的脚本列表原样含"不适用/前置"一句。
9. **不退化**：FM-069 的挂起场景回放矩阵与 11 条 v1 `pc_*` 用例结果不变；`scripts/check_prompt_boundary.py`、`check_world_self_contained.py`、`check_trace_self_contained.py` 通过；全量测试与 `ruff check . && ruff format .` 通过。

**真实模型验证**（CP5，串行，固定 `deepseek-flash`，样本 M13 3 次（M12 降为可选的非退化旁证，余额充足时补跑 1 次，不作通过依据；2026-11-05 修订：M12 在 FM-068 修复后本就可跑、没有这几个指标的失败基线，费用与余额也不允许 6 次）；预算按 `config.json` 与 M13 的 1680 秒；累计真实模型花费每 20 元停下向你确认）：

| 指标 | 目标 | 说明 |
|---|---|---|
| (a) 同一无响应键连续重复次数 | 最大 ≤2 | 取每个 task 内最大值 |
| (b) 选 RED's PC 的次数 | 0 | M13 基线：task 1 选 2 次、task 2 选 3 次，共 5 次 |
| (c) 使用 `pc_*` 脚本的 task 占比 | 报告，不设门槛 | M13 基线 0 / 3 |
| (d) 终局通过率 | 仅报告 | 不作为通过依据 |

基线取自 `.tmp/mid_samples_20261105/m13_retry`。(a)(b) 任一未达标，CP5 结论为不通过，回到对应 CP 查因，**不以多跑几次取最好结果充数**。

## 六、风险与不做

- **谓词误命中**：由 CP1 门禁兜住；误命中的代价是把一个活动菜单标成"不活动"，比漏判更糟，所以门禁用"集合相等"而不是"包含"。
- **规则文本过拟合 PC**：C5 的规则写成通用的"对话盖着菜单"，不出现样本名；PC 专属内容只在知识（C8）与脚本说明（C9）里。
- **不做**（沿用 intent 第五节）：不收窄动作空间；不改预算、stall 阈值、`continue_on_fail`；不重做 decode 分类；不改 choose 的 thinking 配置；规划器不要求优先写脚本目标；不动 FM-069 的入口规则与脚本执行逻辑。
- **FM 登记**：CP5 通过后，把第一节 #2–#5、#7 对应的断点登记为新的 FM（编号接 `INDEX.md` 最大号），并在 FM-070 追加验证记录。本 spec 不提前写。

## 七、待 CP0 回答的问题

1. 三种挂起帧上 `a` / `b` / 方向键 / `start` 的真实响应；`b` 在挂起对话上是否同样推进（M13 seq 245→246 旁证 `b` 会推进 `Accessed Item Storage System.`）。**答**：`a`、`b` 同落点都推进，方向键与 `start` 无响应。
2. 知识库目录与检索索引机制；`scene:pc` 查询为何召回不到 PC 文件（没有这份文件，还是有文件但排名靠后）。**答**：没有这份文件；CP4 在 `memory/knowledge_memory/` 新增 `<uuid>.md`（JSON frontmatter + `metadata.source`），先 grep 是否有测试按文件数（14）或资产包断言。
3. S1 → 主菜单的最短恢复序列。**答**：`a,a,b`。

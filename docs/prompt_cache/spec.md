# Prompt 缓存：judge 与 summarize 同层共享前缀 —— spec

依据：`docs/prompt_cache/intent.md`（本线范围 = D + 评测端按链路 thinking + 全 DeepSeek 基线）。
基线 HEAD：main `d1d5c07`。编号 868–871。

## 1. 现状核对（main d1d5c07）
| 项 | 现状 | 对 D 的影响 |
|---|---|---|
| 布局 | `prompt_layout` v4：judge/summarize 走 `BLOCK_ORDER`（规则→知识→目标→索引→历史→…→现场→预算），choose 走 `DECISION_ORDER` | 需要一个位于历史之后的角色块 |
| judge 规则 | `judge_success` v15 `_rules`：通用规则 + read_screen；有 RAM 读数时追加 RAM 读法，`allow_interrupt` 时追加 judge_interrupt | 两段条件规则改为按层固定 |
| judge 素材 | task 层：`act_memories`（sequence + `L009` 标题）、`task_background`、`knowledge`=`task_prompt_knowledge(state)`、`allow_interrupt=True`；episode 层：`task_memories`（plain + `L003`）、`episode_background`、`knowledge`=`current_knowledge(state)`、`observation`；run 层：`episode_memories`（plain + `L004`）、`run_background`、`knowledge`=`plan_ctx.knowledge`、`observation`、`ram_observations` | 共享前缀以 judge 的现有渲染为准 |
| summarize_task v11 | 目标 `GoalDefinition(goal, success_criteria="")` + task_id 行；无知识、无背景索引；历史 memory_records `summarize_task` 模式（act_sequence + "第 N 条"编号） | 目标、知识、索引、历史标题都与 judge·L2 不同 |
| summarize v9 / summarize_run v7 | 同形：目标无判据，无知识与索引，历史 `summarize` 模式编号；run 层素材来自 `read_working_set(memory, {run_id})` | 同上；run 层素材来源与 judge·L0 的 `plan_ctx.working_set` 不同 |
| verdicts | summarize 三层的 `verdicts` 已无调用方传入（verify 并入 summarize 后） | 不处理，本线不动 |
| 图片 | 各 provider 均为"文字在前、图片在后"；judge·L2 与 summarize_task 都对同一批 act 记忆做 `dedup_snapshots` | 不影响文字前缀 |
| 评测覆盖层 | `evals/common/overlay.py` 只写 `models.<链路>.model`，thinking 继承根配置（根配置 judge/summary/text 关、plan 开） | 需按链路显式设 thinking |
| 背景索引 | 三层由 `background_loaded` 守卫，只在本层开始时装一次；select_expansion 只在装载函数内调用 | 历史之前的块在本层内不变（A 已成立） |

## 2. 契约

### C1 布局：新增角色块
- `prompt_layout` v5：`Block` 新增 `ROLE = "本次任务"`；`BLOCK_ORDER` = 规则 → 检索知识 → 目标 → 背景索引 → 本层历史 → **本次任务** → 地图交互事实 → 状态与反馈 → 当前现场 → 预算与进度 → 人类插话。`DECISION_ORDER` 不变。
- 不使用 ROLE 的任务（decompose、run_plan、decide_action 等）渲染结果与 v4 逐字节相同。

### C2 共享前言（规则块）
- 新共享片段 `scope_rules` v1，参数 `layer ∈ {task, episode, run}`；同层的 judge 与 summarize 用同一 `layer` 调用，规则块逐字节相同。内容依次为：
  1. 开场两句（新写）：说明下面是本层执行材料，材料之后的「本次任务」指定这次做判定还是总结，只做被指定的那一项并只按对应输出格式输出。
  2. `### 判定任务`：judge_success v15 规则全文原样搬入（标题降一级）；`layer=task` 时附 judge_interrupt 片段，`layer=run` 时附 RAM 读法段——**按层固定出现，不再按本次是否有 RAM 读数或是否允许打断增减**。
  3. `### 总结任务`：对应层 summarize 现行 prompt.md 的规则全文原样搬入（task=summarize_task v11，episode=summarize v9，run=summarize_run v7），含 image_reading(scope=layer) 与输出格式。
- 只搬不改写：除开场两句与标题层级外，不改原文措辞。

### C3 共享材料块
- 新共享片段 `scope_material` v1：给定 layer 与素材，返回检索知识、目标、背景索引、本层历史四块正文；judge v16 与三个 summarize 新版都只经它取这四块。渲染规则沿用 judge v15：
  - 目标：`goal` 片段，含成功标准。
  - 检索知识：`knowledge` 片段，空则不出块。
  - 背景索引：judge v15 `_indices` 的逻辑与标签（`index_notice`、`L005/L006/L007`）。
  - 本层历史：act 记忆 = memory_records `sequence` + `L009`；task 记忆 = `plain` + `L003`；episode 记忆 = `plain` + `L004`。
- summarize 不再用 memory_records 的 `summarize` / `summarize_task` 编号模式。

### C4 角色块与尾部
- judge v16：本次任务块 = 一句"本次任务：判定……"；其余尾部同 v15（当前现场：observation 与 RAM 窗口）。
- summarize_task v12 / summarize v10 / summarize_run v8：本次任务块 = 一句"本次任务：总结……"；task_id 行移入"状态与反馈"；状态与反馈、预算块内容同现行版本（run 层目标表最终定案、成功局数与累计键数保持）。
- 四个新版本的角色句写在各自 prompt.md。

### C5 参数与请求

- **judge 的层（2026-11-06 裁决，CP2 执行方发现缺口）**：`scope_rules` 的 `layer` 不能从素材推断（episode/run 在 step 0 + no_pending 时素材可为空，会静默错层）。裁决：`JudgeParams` 新增必填 `layer: Literal["task","episode","run"]`（CP2）；`FromHarnessToBrainToolJudgeReq` 新增必填 `layer`，三层 judge 节点各自固定填值，`direct/judge_prompt_params.py` 原样转入 params（CP3）。这反转了 `tests/prompt/test_judge_layout.py` 里"信封不含 layer"的旧断言：该断言防的是 layer 影响布局，现在 layer 决定规则块，必须由调用方给定；CP3 改该断言并在汇报里说明。
- 共享片段 `scope_material` 返回 JSON 字符串（四块正文），judge 与 summarize 各自 `json.loads` 取块，使"只经它取四块"成为机械事实。
- `SummarizeTaskParams`：`goal: GoalDefinition`（含判据）、新增 `knowledge: str`、`task_background: list[TreeNodeRecord]`。
- `SummarizeParams`：`goal: GoalDefinition`、新增 `knowledge`、`episode_background`。
- `SummarizeRunParams`：`run_goal: GoalDefinition`、新增 `knowledge`、`run_background`。
- 三个 `FromHarnessToBrainToolSummarize*Req` 新增必填字段（无默认值）：目标判据、`knowledge`、对应层背景索引；`goal` 字符串字段保留（记忆来源章仍用它）。
- harness 取值与该层最后一次 judge 同源：task 层 `state.goal.success_criteria`、`task_prompt_knowledge(state)`、`state.task_ctx.background`；episode 层 `current_goal(state)`、`current_knowledge(state)`、`state.ep_ctx.background`；run 层 `state.run_goal`、`plan_ctx.knowledge`、`plan_ctx.background`。
- run 层 summarize_run 的历史素材改为最后一次 run judge 所用的 `plan_ctx.working_set`；若执行方发现它与 `read_working_set(memory, {run_id})` 内容不等价（条目或顺序），停下汇报。
- **异常出口同源（2026-11-06 增补，871 mid_e1 实测发现）**：task 层 `task_entry._settle_task_error` 与 episode 层 `episode_done/error_summary._error_state` 在图抛错后重建 state，`task_ctx` / `ep_ctx` 只带 working_set，task/episode 自检索的 knowledge 与 background 丢失，使该层异常摘要的检索知识块与此前 judge 不同（约 6.7% 的 judge→summarize 配对在检索知识块起点分叉）。规则：异常出口的 summarize 用的 knowledge / background 必须与该层最后一次成功发出的 judge 请求所用一致；该层尚未判过（没有 judge 发出）时按重建 state 的现状取值，不算分叉。**不得为此新增检索调用**，上下文从图失败前已有的 state 传出（传递机制由执行方在允许清单内选，验收时说明）。episode 层的分叉实例先逐例核对再改。
- 不兼容旧数据：旧 trace / 旧数据集里缺新字段的请求按铁律 7 响亮失败，不写回退。

### C6 不变量（即 intent 的 A）
- 同层：同一份素材下，judge v16 与对应 summarize 新版的 prompt 从开头到"本层历史"块末尾逐字节相同。
- 同一 task 内相邻 judge·L2 调用：历史之前的块逐字节相同，历史只追加。
- 以单元测试钉住前一条，用现有 `scripts/prompt_block_usage.py` 的"共同前缀断点"在基线报告里核对后一条。

### C7 评测端按链路设 thinking
- profile（含 `.tmp` 下 runner 生成的 eval_config）新增必填 `model_thinking: {text_model, judge_model, summary_model, plan_model} → bool`，四项全部显式；`eval_overlay` 写入 `models.<链路>.thinking`。缺项 ValueError，不回退根配置。
- 根配置 `config.json` 的 `models` 不改（生产不变）。
- 基线取值：text 关、judge 开、summary 开、plan 开。judge 与 summary 必须同开同关：用户 2026-11-06 查证 DeepSeek 思考开与关之间不共用缓存。

## 3. 验收
- C6 第一条单元测试通过；decompose/run_plan/decide_action 的渲染快照不变（v5 布局对它们逐字节等价）。
- judge 与三个 summarize 的 d9 快照按新版本更新，差异只来自 C2–C4。
- 基线：short（v20261102_short_frozen_v4，39 条）与 mid_composition（v20261103，13 条）各 2 轮；报告每节点 input/cached/output token、每次调用未命中输入、命中率、机械/结果评分通过率，以及 C6 第二条的只追加率与断点位置。
- 花费每满 20 元停下请用户确认。

## 4. 不做
- 不改 choose / decompose / run_plan 的内容与布局（除 C1 的等价升级）。
- 不改工具结果渲染（B）、接口块（C）。
- 不改生产 `config.json` 的 models。
- 不处理 summarize 的 verdicts 死字段。

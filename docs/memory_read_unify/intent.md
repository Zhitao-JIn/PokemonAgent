# intent —— 统一目标与计划表的类型与命名；记忆读取收敛为目录与展开（712a、712b-Ⅰ、712b-Ⅱ、713a、713b）

> 流程位置：**intent.md**（2026-10-29，设计讨论定稿）→ spec（`spec_712a.md`、`spec_712b1.md`、`spec_713a.md`、`spec_713b.md`、`spec_712b2.md`，渐进实现见 `docs/progressive_memory/spec.md`）→ 实现。
> 取代：`docs/memory_view/spec.md`（711，视图接口方案，作废）；`docs/handoff/memory_read_simplify.md` 的"待讨论"状态。
> 关联：`docs/progressive_memory/intent.md` 与 `spec.md`（699，待按本文更新）；`docs/step_observation/spec.md`（D9、D10、D18、D19）；`docs/eval_freeze/spec.md`；ROADMAP B15、I6。
> 状态：八个开放问题已全部关闭（见第七节），三层读取同构（见第四节末），下一步写 spec。

## 一、一句话

先清掉 world reset 的死参数（712a），再统一"目标"与"计划表"的**类型和 id 命名**（712b），然后把记忆读取收敛为 `index`（目录）与 `expand`（展开）两个口，选择逻辑放进 brain 的 `select_expansion` 方法（713）。渐进策略（让 brain 真的按需选）是之后的 700，不在本次。

## 二、为什么

1. **`task_id` 一词两义。** 在目标表里它是"目标 id"（`GoalEntry.task.task_id`、`EpisodeInput.goal.task_id`），在 `TaskInput`、`TaskMemory`、`ActMemory` 里它是"执行 id"。`Task` 的文档写"同一任务的多次尝试共用它"，但 dispatch 把它改写成每次执行唯一的 `{episode_id}-task{n}`，文档与行为相反。
2. **两张计划表不对称。** run 层 `GoalEntry` 没有 `entry_id`、靠 `task.task_id`、记 `last_episode_id`、带 `frozen_tasks`；episode 层 `TaskEntry` 有 `entry_id`、记 `last_task_id`、带 `round`。`harness/planning.py` 要靠 `isinstance` 区分取哪个字段当 id。
3. **层号命名会随加层整体顺移。** 现在 L0 是 run、L1 是 episode、L2 是 task；要在 run 之上加顶层，所有"L1 goal"之类的说法都要顺移一级。
4. **读取点各自 `recall`。** 读取条件有四种（`run_id`、`episode_id`、`goal_id`、`runs=all`），上限都是 `10**6`；`store_run_memory` 与 `leave_chapter` 为了查一条记录是否存在，要把整张表读一遍；`EpisodeOutput.memory` 与库里是同一份记录，state 里存了两份。
5. **710 之前必须定下写入格式。** 排期规定 710（冻结种子）之前不再改记忆的写入格式。这次要加 `campaign_id`、改 `episode_goal_id`，只能排在 710 之前。

## 三、已定：层级与命名（712a、712b）

**层级与文档标签**（层号只写在文档、注释、提示词标签里，代码按实体命名）：

| 层 | 新标签 | 原标签 | 规划格 | 目标 |
|---|---|---|---|---|
| campaign（新） | L0 | — | `plan_campaign`（本次不实现） | campaign goal |
| run | L1 | L0 | `plan_run` | run goal |
| episode | L2 | L1 | `plan_episode` | episode goal |
| task | L3 | L2 | `plan_task` | task goal |

`plan_run`、`plan_episode`、`plan_task` 的函数名不改，只改标签。`run_goal` 仍是 run 的目标文本，在 plan L0 实现前等于 `campaign_goal`。

**每层两种 id**：目标 id（逻辑的，重试不变，住在上层计划表里）与执行 id（一次派发一个）。

| 层 | 目标 id | 执行 id |
|---|---|---|
| campaign | `campaign_id`（顶层只有这一个） | — |
| run | `run_goal_id`（预留，plan L0 落地时加） | `run_id` |
| episode | `episode_goal_id`（原 `goal_id`、原目标表的 `task.task_id`） | `episode_id` |
| task | `task_goal_id`（原 `entry_id`） | `task_id` |

id 的**值格式不动**（`{run_id}-ep{n}`、`{episode_id}-task{n}` 等），只改字段名。

**一个目标类、一张表类：**
- `Goal`：`goal_id`、`goal`、`success_criteria`、`max_steps`。取代 `brain/interface/domain/task.py` 的 `Task` 与同目录的旧 `Goal`（goal 加 criteria）。不再带 `initial_state_hint`：它只在评测样本里作为数据集元数据保留（`SampleSpec.initial_state_hint`，数据集构建与泛化检查脚本在用）。
  - world 一侧见下一条：reset 的目标参数整体删除，`Goal` 不再进入 world 的契约。
- `PlanEntry`：`goal`、`status`、`attempts`、`last_child_id`、`note`、`overturned`、`round`、`eval_frozen_subgoals`。取代 `GoalEntry` 与 `TaskEntry`；三层复用，campaign 层以后直接用。
  - `last_child_id`：run 层指向 `episode_id`，episode 层指向 `task_id`。
  - `eval_frozen_subgoals: list[Goal]`：评测样本事先冻结的下一层目标表（原 `GoalEntry.frozen_tasks`），保留在表里，名字体现"评测专用"；`new_run` 的 `frozen_tasks` 参数同步改名。
  - `entry_identity` 与 `apply_planning` 里对两张表的类型约束随之删除。
- **world reset 精简（712a，先做）**：`PyBoyWorld.reset` 收到的 `task_id`、`goal`、`success_criteria`、`max_steps`、`initial_state_hint` 存进 `_Task` 后没有任何代码读它的字段，只用来断言"已 reset"，调用方（oracle、world 用例、`world_server_cli`）传的也是占位值，是死参数。全部删除：`WorldPort.reset` 只保留 `start_state`；`PyBoyWorld.reset`、world MCP 的 `reset` 工具、`GameToolPort.reset`、`FromHarnessToGameToolResetReq` 随之收缩（起点字节本来就由 `use_start_state` 单独设置，`reset` 不再带参数）；`run_entry` 里 `start_task`、`start_task_for` 合成逻辑与 `RunHarness.run` 的 `start_task` 参数删除；评测 runner 不再传它；相关测试按新签名改。
- **读取命名（并入 712b-Ⅱ）**：按数据角色命名，"index"只留给目录行与 `MemoryIndex`。**state 上下文里的字段**（每个上下文属于某一层）用通用角色名：工作集 `working_set`（`PlanContext.details`、`EpisodeContext.task_memories`、`TaskContext.act_memories`），背景 `background`（`PlanContext.run_index`、`EpisodeContext.episode_index`、`TaskContext.task_index`）；读取函数改名为 `read_*_working_set`、`read_*_background`。**brain 请求信封与提示词参数**因为一个信封装着多层的槽，用按记录种类限定的名字：背景 `*_index` 一律改 `*_background`（`run_background`、`episode_background`、`task_background`），`PlanOnceReq.details` 改 `episode_memories`，`JudgeReq.history` 改 `act_memories`；渲染出的提示词文本逐字不变。
- dispatch **不再改写** `goal_id`；执行 id 放 `TaskInput.task_id`。
- 记忆记录：run 记录带 `campaign_id`；上下层关系靠 `parent_id`。`ActMemory` 补 `task_goal_id`，使链条完整。
- state 的结构以新设计为准，checkpoint 兼容不要求。
- 冻结层（评测专用，名字一致体现）：开关改名 `eval_freeze_run_plan`、`eval_freeze_episode_plan`；终止类别改名 `Termination.EVAL_FROZEN_ITEM_FAILED`；`EpisodeInput.tasks` 改名 `eval_frozen_subgoals`；`new_run` 的 `frozen_tasks` 参数及其字典的键同步改（键为目标 id）；档位名（short、mid、long）不改；文档里的 `plan·L0`、`plan·L1` 标签顺移一级；campaign 层的冻结开关等 plan L0 落地再加。

## 四、已定：记忆读取（713）

**memory 服务端**
- `index(scope)`：scope 按层给，一个值决定层——`campaign_id` 得 run 行，`run_id` 得 episode 行，`episode_id` 得 task 行，`task_id` 得 act 记录（act 是叶子，不另加限定）。
- 目录行固定字段：`kind`（run、episode、task）、`id`、`parent_id`、本层目标 id、目标文本、摘要、`index`（headline、keys、evidence）、`child_count`、`has_detail`（空章为 false）、`created_order`。**行里永远带摘要，没有开关。**
- `expand(ids)`：返回每个 id 的**完整记录**（task 带 `facts`），调用方继续拿到 `EpisodeMemory`、`TaskMemory` 这类完整对象。**任何策略、任何读取都没有字符上限，不截断**（渐进策略的预算只按轮数与每轮展开的 id 个数计）。
- `memorize`：对 run 与 episode 按 `kind` 加 id **幂等**，已有则保持原样并告知调用方"已存在"；服务端维护一个小的元数据索引支撑它。`store_run_memory` 与 `leave_chapter` 的存在性检查（全表读）删除。
- `recall`：只保留 knowledge 的语义检索；run、episode、task、act 的读取全部走 `index` 与 `expand`。
- 服务端读取时静默跳过解析失败的记录（`except ValidationError: continue`）：改为计数并告警。
- 旧记录：现有 `memory/` 里没有需要保留的 episode、run、task、act 记录，可全删。

**brain 与 harness**
- 不设"视图"协议或类。节点直接用 memory 端口。
- brain 新增方法 `select_expansion`：输入目的、情境、目录行、已展开、预算，输出要展开的 id。**brain 只负责"选"，不取数据**（brain 无状态、不得 import memory）。
- 它有两种实现，由 brain 配置选择：**固定**（返回"此前全读策略会读的那些 id"，不调模型，不写模型账；默认）与**渐进**（调模型选；700 实现）。固定实现也走 brain 的方法路径，保证代码路径统一。
- harness 的读取循环放在各层 `perceive`：`index` → `select_expansion` → `expand` → 直到返回空或预算用完。两种策略跑同一段代码。读取结果在 plan、judge、summarize 之间共用，并照旧记 `READ_*` 账。
- 各层的工作集（本层直属下一级的完整记录）**不经 select**，直接 `index` 加 `expand` 读完，不截断。
- 删除 `EpisodeOutput.memory` 与 `TaskOutput.memory`；`summarize_run`、`summarize_episode` 经 memory 读取素材。`EpisodeOutput` 只保留结算。

**三层同构。** episode 层、task 层与 run 层用同一套机制，区别只在 scope 与读什么：

| 层 | 工作集读取（不经 select，不截断） | 背景读取（经 `select_expansion`） | 存在性检查 |
|---|---|---|---|
| run | `index(run_id)` 本 run 的 episode 记录（`plan_ctx.details`，plan 与 judge 共用） | `index(campaign_id)` 去掉本 run 的过往 run | `store_run_memory` 的全表读，由幂等 `memorize` 替代 |
| episode | `index(episode_id)` 本局的 task 记录（`ep_ctx.task_memories`，给 dispatch、plan、judge、summarize、`leave_chapter` 的 pointers 共用） | `index(run_id)` 中同 `episode_goal_id`、非本局的其他 episode | `leave_chapter` 的 `recall`，由幂等 `memorize` 替代 |
| task | `index(task_id)` 本 task 的 act 记录（`task_ctx.act_memories`，给 plan、judge、summarize 共用） | `index(episode_id)` 中同 `task_goal_id`、非本 task 的此前 task，由 task 的 `perceive` 自己读、自己选 | 无 |

- 三层的匹配一律按目标 id，不再按目标文本。重试同一目标用**重开**（规划器 `updates` 改回 `pending`，id 与历史保留）；规划器放弃一行再新增同文本的行，视为新目标，不继承历史。提示词引导规划器重试时用重开，不要新增同文本（机制按 id，行为靠提示词）。
- 三层都只在 `perceive` 读，其余格只用 `perceive` 装好的上下文（AGENTS.md 既有规则不变）。
- 背景由各层自己在 `perceive` 里读、自己选，task 层也不例外：`dispatch_task._task_index` 与 `TaskInput.task_index` 删除，task 层多一次对 `index(episode_id)` 的读（读的是 episode 层已读过的同一批记录，代价小，换来三层读取完全一致）。
- 现在 `retrieve_task_memories`、`retrieve_episode_index`、`retrieve_act_memories`、`_read_details`、`_read_run_index` 五个读取函数，都收成"工作集读取"或"背景读取"两种之一。

## 五、顺序

渐进链条排最前，纯改名往后放。712b 拆两步：**712b-Ⅰ** 只做存盘字段（记忆记录的 `goal_id` 改 `episode_goal_id`、`entry_id` 改 `task_goal_id`，`ActMemory` 补 `task_goal_id`，`RunMemory` 加 `campaign_id`，`recall.py` 的对应元数据键，以及直接携带它们的信封、摘要器与测试夹具）；**712b-Ⅱ** 做其余纯改名（`Goal`、`PlanEntry`、`working_set`/`background`、`eval_` 前缀、标签顺移），不涉及任何存盘字段。

1. **699 重写**（设计侧，已完成：`docs/progressive_memory/intent.md` 与 `spec.md`）；**712a**（world reset 精简，小，独立，可随时插入）。
2. **712b-Ⅰ** → **713a**（memory 服务端 `index`、`expand`、run 与 episode 幂等写入，只加不删）→ **713b**（brain `select_expansion` 固定实现、三层读取迁移、删 `output.memory`、`recall` 收缩）。
3. **700 渐进实现**（渐进版 `select_expansion`、提示词、trace 账，合成数据验收）。
4. **708** 与 **712b-Ⅱ** 并行 → **709**。
5. **710**：固定与渐进两种策略的种子**一起冻结**，不提前做。
6. **消融**（任务二，固定对渐进，真实数据）。固定策略是兜底：渐进找不回一次性线索也可接受。
7. 之后：714 campaign 层落地（`plan_campaign`、campaign 层 `PlanEntry` 表、`run_goal_id`、冻结开关）、697b 文档同步、701、703、评测。697a、705 随时。

711 作废并入 713a、713b；699 已按本文更新（含更正 K 局的陈旧表述）。712b-Ⅱ 触及面大（`task_id` 约 500 处，`entry_id` 约 60 处，`GoalEntry`、`TaskEntry` 约 100 处），在 709 之前合并，避免数据集改两遍。

## 六、不做

- 渐进策略、`select_expansion` 的模型实现与提示词（700）。
- 知识检索（`retrieve_run_knowledge`、`retrieve_knowledge_semantic_memory`）保持原样。
- campaign 层本身：`plan_campaign`、`run_goal_id`、campaign 冻结开关。
- `decide_action`、评测执行（评测放最后）。
- 值格式、`index` 的 `headline`/`keys` 写法、种子内容。

## 七、验收口径与开放问题

**验收口径（概念，细则写进 spec）**
- 712a：全量测试通过，只改 `reset` 的调用签名，不改其他断言；world 的 `reset` 工具 schema 变更在 CHANGELOG 记录。
- 712b-Ⅰ：记录字段改名与新增后全量测试通过，只改字段名与夹具，不改断言逻辑；旧记录不兼容（现已无旧记录）。
- 712b-Ⅱ：改名前后全量测试**只改名字、不改断言逻辑**；`state_schema_hash` 守卫常量更新并在 CHANGELOG 记旧值新值。
- 713a：新增能力的合成测试通过，`recall` 各分支无改动，全量基线不变。
- 713b：同一份合成数据上，固定实现读到的记录与改前逐条相同（金标）；710 造种子要用的"全读"结果不变；已知的有意差异（task 背景按 `task_goal_id`、`summarize_run` 素材含异常空章、空章计数取自记忆、`read_act_memory` 读账范围）逐条有测试。

**已关闭的问题**
| 编号 | 问题 |
|---|---|
| Q1 | **已定**：按 id 匹配，重试用重开保留 id，提示词引导规划器重开而非新增同文本 |
| Q2 | **已定**：错误局与正常收尾共用一个写空章的函数，pointers 与计数取自 `index(episode_id)`，经幂等 `memorize` 写入，已有记录则保持原样（先写者赢）；`settle_episode_error` 不再自带存在性检查 |
| Q3 | **已定**：没有 K 局规则（brain_scope 已明确不设 L0 条数上限，代码里也没有），固定策略读本 run 全部 episode，量由 `max_episodes`（默认 10）约束；ROADMAP B15 与 `progressive_memory/intent.md` Q1 里"现行规则 K 局"的说法是陈旧口径，699 更新时改正 |
| Q4 | **已定**：开关、终止类别、`EpisodeInput` 的冻结字段一并加 `eval_` 前缀 |
| Q5 | **已定**：world reset 的目标参数是死参数，整体删除（712a），不改名 |
| Q6 | **已定**：按数据角色命名为 `working_set`、`background`，并入 712b |
| Q7 | **已定**：现在不引入 `run_goal_id`，`RunMemory` 只带 `campaign_id`；campaign 层落地时再加（默认空串字段，旧记录照读，种子不用重冻）。campaign 层落地已列入第五节的后续项 |
| Q8 | **已定**：task 层也自己读背景、自己选；`TaskInput` 去掉 `task_index`，`_task_index` 删除 |

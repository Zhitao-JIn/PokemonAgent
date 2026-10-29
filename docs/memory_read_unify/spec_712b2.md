# spec —— 712b-Ⅱ：统一目标类与计划表类，读取命名与评测前缀（纯机械改名）

> 编号 712b-Ⅱ。每个任务一个 worktree；执行方不提交；删除由用户做。分支建议 `feat/unify-goal-plan`，工作树 `.worktrees/unify-goal-plan`。
> 依据：`docs/memory_read_unify/intent.md`（第三节）。前置（2026-10-30 修订，去掉 700）：712a、712b-Ⅰ、713a、713b 已合入，且 716 先于 717（渐进实现）派发，717 按 716 的新命名编写（本任务在它们之上改名；**以合入后的代码为准**，本 spec 里的"现名"若与代码不符，先停下汇报）。
> 性质：**纯机械改名**，不改任何行为、不改提示词渲染出的文字、不动存盘字段（那是 712b-Ⅰ 已做完的）。触及面大（`task_id` 约 500 处、`Task` 约 200 处、`Goal` 约 150 处、`entry_id` 约 60 处、`GoalEntry`/`TaskEntry` 约 100 处），分五个检查点，**每个检查点结束都要跑全量测试且全绿**才进下一个。
> 本 spec 里的事实均由设计侧读代码核实；"待执行方核实"的项在对应检查点先核实，与此处不符就停下汇报。

## 一、要解决的问题

- `Task.task_id` 在目标表里是"目标 id"，在执行里被 dispatch 改写成"执行 id"，一词两义。
- `Task` 与 brain 里的旧 `Goal`（`goal` 加 `criteria`）是两个几乎相同的类。
- `GoalEntry`（run 层目标表行）与 `TaskEntry`（episode 层任务表行）是两张不对称的表，`planning.py` 靠 `isinstance` 区分。
- 读取相关的名字（`details`、`*_index`、`*_memories`）与数据角色对不上，"index" 一词又被目录行占用。
- 评测专用的开关、终止类别与字段没有统一的前缀。
- 代码注释里的层号标签（L0、L1、L2）要随新增的顶层 campaign（L0）顺移一级。

## 二、决定

### A. 目标类 `Goal`（检查点 CP1）

| 编号 | 决定 |
|---|---|
| D1 | `pokemon_agent/brain/interface/domain/goal.py` 重写为**唯一**的目标类 `Goal`：`goal_id: str = Field(default="", ...)`、`goal: str`（`min_length=1`）、`success_criteria: str`（`min_length=1`）、`max_steps: int = Field(default=0, ...)`（说明"建议预算，单位随所在层：episode 目标是 task 数，task 目标是键数；`0` 表示未指定"）。**不再有 `initial_state_hint`**（712a 之后它只剩样本数据里用，`Goal` 不带）。取代 `brain/interface/domain/task.py` 的 `Task` 与原 `Goal`：`brain/interface/__init__.py`、`brain/__init__.py` 的导出里去掉 `Task`，`Goal` 指向新类。`task.py` 文件**不删**，不再导出，列入"需要用户删除"。原 `Task` 上依赖 `max_steps > 0` 的断言（如 `harness/task/task_entry.py` 的 `assert task_input.goal.max_steps > 0`）保留，随改名同步，不上移到模型里 |
| D2 | **改名规则**（按静态类型逐点判断，不能全局替换）：① 类型注解与构造里的 `Task` 一律改 `Goal`；`Task(task_id=…, goal=…, success_criteria=…, max_steps=…)` 改 `Goal(goal_id=…, goal=…, success_criteria=…, max_steps=…)`；② 原 `Goal(goal=…, criteria=…)` 改 `Goal(goal=…, success_criteria=…)`（`criteria` 字段整体改名 `success_criteria`；`run_goal`、`RunState.run_goal`、`RunSummarizeReq` 里的 `run_goal` 对象照此）；③ **只有当 `.task_id` 的接收者是目标对象**（原 `Task`）时才改 `.goal_id`；`TaskMemory.task_id`、`ActMemory.task_id`、`TaskOutput.task_id`、`TaskInput.task_id`、`EntryStatus` 相关的执行 id **不改**；④ `GoalRecord`、`TaskSpecRecord`、`TaskRecord` 等 `prompt/records.py` 里镜像目标类的记录类，字段名随之对齐（`task_id`→`goal_id`、`criteria`→`success_criteria`），**渲染出的提示词文本必须逐字不变** |
| D3 | **dispatch 不再改写目标 id**：`harness/episode/act/dispatch_task.py` 现在把 `entry.task` 的 `task_id` 改写成 `{episode_id}-task{n}`；改为：`TaskInput` 同时带 `goal: Goal`（目标，`goal.goal_id` 保持任务表条目的 id，**不改写**）与 `task_id: str`（执行 id，值仍是 `f"{state.episode_id}-task{state.step + 1}"`）。执行 id 的值格式不变 |
| D4 | **task 层与 episode 层字段**：`TaskInput`：`task`（原 `Task`）改为 `goal: Goal`，新增 `task_id: str`，删除 `entry_id`（目标 id 就是 `goal.goal_id`）；`TaskState`：`task` 改 `goal`，`entry_id` 删除，新增 `task_id: str`（执行 id），所有 `state.task.task_id`（执行 id 语义）改 `state.task_id`，`state.task.goal` 等改 `state.goal.goal`；`TaskOutput`：`entry_id` 改 `task_goal_id`，`task_id` 保持（执行 id）；`EpisodeInput`：`goal` 的类型随 D1，`tasks` 见 D7；`EpisodeOutput`：`goal_id` 改 `episode_goal_id`；712b-Ⅰ 中用 `state.entry_id` 盖章的两处（`store_step_episode_memory.py`、`summarize_task.py`、`mechanical.py`）改为 `state.goal.goal_id` |

### B. 计划表类 `PlanEntry`（检查点 CP2）

| 编号 | 决定 |
|---|---|
| D5 | 新增 `pokemon_agent/schemas/harness/domain/plan_entry.py`：`PlanEntry`，字段 `goal: Goal`（**条目身份 = `goal.goal_id`**，取代 `GoalEntry` 的 `task.task_id` 与 `TaskEntry.entry_id`）、`status: EntryStatus`（默认 `PENDING`）、`attempts: int`、`last_child_id: str \| None`（run 层存最近一次派发的 `episode_id`，episode 层存最近一次派发的 `task_id`；取代 `last_episode_id` 与 `last_task_id`）、`note: str`、`overturned: bool`、`round: int`（`ge=1`，默认 `1`，run 层规划的第几版也用它）、`eval_frozen_subgoals: list[Goal]`（评测样本事先冻结的下一层目标表，默认空；取代 `GoalEntry.frozen_tasks`；字段说明保留"评测专用；`eval_freeze_*_plan` 打开时下一层直接用它，不再规划"）。在 `schemas/harness/domain/__init__.py` 导出。`GoalEntry`、`TaskEntry` 不再导出，文件 `goal_entry.py`、`task_entry.py` **不删**，列入"需要用户删除"（`goal_entry.py` 的模块文档里关于"`Task` 一字不改"的说明随文件废弃） |
| D6 | **统一使用点**：`RunState.goals: list[PlanEntry]`、`EpisodeRunState.tasks: list[PlanEntry]`；`harness/planning.py` 的 `entry_identity` 与 `Entry = TypeVar(..., GoalEntry, TaskEntry)` 删除，`apply_planning`、`dispatch_index`、`planning_route`、`pending_references` 等直接以 `PlanEntry` 为类型，身份取 `entry.goal.goal_id`；`harness/run/plan_run`、`harness/episode/plan_episode`、`review_and_judge`、`budget_record.py`、`settle_*`、`trace/render.py`（`settle_goal`、`settle_task`）、`initial_plan`、`begin_episode`/`episode_entry.py` 里构造与读取两种旧条目的地方统一；原 `TaskEntry(entry_id=t.task_id, task=t, round=…)` 改 `PlanEntry(goal=t, round=…)`；原 `GoalEntry(task=…)` 改 `PlanEntry(goal=…)`。`FromHarnessToTraceToolAppendReq` 里的 `goal: GoalEntry`、`task_entry: TaskEntry` 字段类型改 `PlanEntry`（字段名按 D10 处理）。`prompt/records.py` 里镜像两种条目的记录类（`GoalRecord`、`TaskEntryRecord` 等）合并或对齐，渲染文本逐字不变 |
| D7 | **评测冻结字段改名**（与 D5 同步）：`EpisodeInput.tasks` → `eval_frozen_subgoals`；`new_run` 与 `RunHarness.run` 的参数 `frozen_tasks` → `eval_frozen_subgoals`（字典，键为**目标 id**即 `goal.goal_id`，值为 `list[Goal]`）；`run_entry.initial_plan(goals, frozen_tasks)` 的参数同步；评测 runner（`evals/agent_short_goal_run/solver/runner/one.py` 的 `run_arguments` 返回值与调用）同步；`begin_episode` 里读 `episode_input.tasks` 处同步 |

### C. 读取命名（检查点 CP3）

| 编号 | 决定 |
|---|---|
| D8 | **state 上下文里的字段**（每个上下文属于某一层，用通用角色名）：`PlanContext.details` → `working_set`，`PlanContext.run_index` → `background`；`EpisodeContext`（`ep_ctx`）的 `task_memories` → `working_set`，`episode_index` → `background`；`TaskContext`（`task_ctx`）的 `act_memories` → `working_set`，`task_index` → `background`（713b 已把 task 背景放进 `TaskContext`）。读取函数：`read_plan_context` 保留节点名；`retrieve_task_memories`→`read_episode_working_set`、`retrieve_episode_index`→`read_episode_background`、`retrieve_act_memories`→`read_task_working_set`、`retrieve_task_background`→`read_task_background`，run 层 `_read_details`→`_read_run_working_set`、`_read_run_index`→`_read_run_background`；对应的 `meta.source` 与读账 `query` **不改**（trace 账的字符串不动，避免读侧与评测断言失配） |
| D9 | **brain 请求信封与提示词参数**（一个信封里装着多层的槽，所以用"按记录种类限定"的名字，不用泛称）：背景一律 `*_index` → `*_background`：`run_index`→`run_background`、`episode_index`→`episode_background`、`task_index`→`task_background`（`FromHarnessToBrainToolPlanOnceReq`、`DecomposeReq`、`JudgeReq` 及其 prompt 任务的 `params.py`、`assemble.py` 参数名）；工作集：`PlanOnceReq.details` → `episode_memories`（与 `JudgeReq.episode_memories` 同名同义），`JudgeReq.history` → `act_memories`（`history` 若在提示词模板里是变量名，也同步改），`task_memories`、`episode_memories` 保持。**渲染出的提示词文本必须逐字不变**（同一输入、改名前后渲染字符串相同）。`evals/common/legacy_requests/**` 是冻结的旧请求副本，**不改**；读取它们并转成当前请求的适配代码（`evals/brain_plan/dataset.py`、`evals/brain_decompose/dataset.py`、`evals/dataset/brain_judge/schemas.py`、`evals/dataset/brain_calls/dataset_contract.py` 等）按新名转换 |

### D. 评测前缀、trace 键、层号标签（检查点 CP4、CP5）

| 编号 | 决定 |
|---|---|
| D10 | **trace 生命周期键**（镜像 state 的那几个）：`episode_start` 与 `settle_goal` 里的 `goal_id` → `episode_goal_id`（`direct/trace/content.py` 的 `EpisodeStartContent.goal_id`、`SettleGoalContent.goal_id`，`render.py` 对应键）；`task_start`、`task_end`、`settle_task` 里的 `entry_id` → `task_goal_id`（`TaskStartContent.entry_id`、`TaskEndContent.entry_id` 及渲染键；`FromHarnessToTraceToolAppendReq.entry_id` → `task_goal_id`）；`trace/langfuse_trace.py`、`scripts/langfuse_smoke.py`、`scripts/langfuse_tree_rehearsal.py`、`evals/agent_short_goal_run/scorer/{stream,utils}.py`、`evals/dataset/brain_calls/{scope_audit,independent_reference}.py` 里读这些键处同步。先核实仓库内没有**已落盘并需要继续解析**的旧 trace（设计侧核实：`evals/dataset`、`eval_results` 下无 `episode_start` 事件文件）；若发现有，停下汇报 |
| D11 | **评测前缀**：`LoopConfig.freeze_run_plan` → `eval_freeze_run_plan`、`freeze_episode_plan` → `eval_freeze_episode_plan`（`settings/schema/loop.py`、`settings/default.json`、`evals/**` 的样本级覆盖 `loop_overrides` 与 runner、所有读取处 `config.loop.freeze_*`）；`Termination.FROZEN_ITEM_FAILED` → `EVAL_FROZEN_ITEM_FAILED`，**其字符串取值也同步改**为 `eval_frozen_item_failed`（所有引用：`schemas/harness/domain/termination.py`、`plan_run`、`plan_episode`、评测 scorer、测试）；档位名 `short`、`mid`、`long` 不改 |
| D12 | **层号标签顺移**（只改代码注释、docstring 与 `pokemon_agent/prompt/` 里**不进渲染文本**的内部说明）：`plan·L0`/`judge·L0` → `plan·L1`/`judge·L1`，`plan·L1` → `plan·L2`，`plan·L2` → `plan·L3`；"L1 goal" → "episode 目标"，"L1 子目标"（`brain/interface/domain/planning.py`）→ "episode 目标"，"L2 子目标" → "task 目标"；"run 层 L0" 等同理。`git grep -n -w -E "L0|L1|L2" -- pokemon_agent`（设计侧核实：约 31 处）逐处判断。**渲染进提示词文本的字样一个字都不能变**；若某处 `L0/L1/L2` 在渲染文本里，保持原样并在汇报里列出。**`docs/` 下的同步不在本任务**（697b） |

## 三、检查点

| 检查点 | 内容 | 核对点 |
|---|---|---|
| CP0 核实 | 第五节核实项 | 与本 spec 事实一致；前置任务确已合入 |
| CP1 `Goal` | D1–D4 | 全量绿；`git grep -w "Task" -- pokemon_agent` 只剩 world 无关的非目标用法（预期为 0）；dispatch 不再改写 `goal_id` 有测试 |
| CP2 `PlanEntry` | D5–D7 | 全量绿；`GoalEntry`、`TaskEntry`、`entry_identity` 在 `pokemon_agent/`、`evals/`、`scripts/`、`tests/` 中为 0 |
| CP3 读取命名 | D8、D9 | 全量绿；提示词渲染金标全部不变 |
| CP4 trace 键与评测前缀 | D10、D11 | 全量绿；`parse` 对新键读通 |
| CP5 标签与清尾 | D12、`state_schema_hash` | 全量绿；守卫、ruff、残留 grep 通过 |

## 四、允许范围

- `pokemon_agent/` 下任何文件，**仅限本 spec 列出的改名**（不得借机改逻辑、不得改字符串字面量里渲染进提示词的文字、不得改存盘字段、不得动 `pokemon_agent/world/`、不得动 `pokemon_agent/memory/` 的写入与读取逻辑）。
- `evals/`、`scripts/` 中读写上述名字的代码；**不改** `evals/dataset/**` 的数据文件与 `.schema.json`、`evals/common/legacy_requests/**`、`eval_assets_pack*`。
- 依赖上述名字的测试与夹具，只改名字与构造方式，**断言逻辑一条都不改**（`state_schema_hash` 常量除外）。
- `CHANGELOG.md`

不改：`docs/`（除本 spec）、数据集与冻结种子、冻结的旧请求副本、`pokemon_agent/world/` 的契约（712a 之后 world 不再收目标参数）。

## 五、待执行方先核实（动手前必须核）

1. 前置已合入：`git grep -n "episode_goal_id\|task_goal_id\|campaign_id" -- pokemon_agent/schemas/memory`、`git grep -n "def read_background"`、`git grep -n "select_expansion" -- pokemon_agent/brain`；缺任何一项停下汇报。
2. 现名清单与计数（贴输出）：`git grep -n -w -E "Task|Goal|GoalEntry|TaskEntry|entry_id|criteria|task_index|run_index|episode_index|task_memories|act_memories|details" -- pokemon_agent evals scripts tests` 的按文件计数；`details` 太泛，只统计 `PlanContext` 相关。
3. **`.task_id` 的接收者清单**：`git grep -n "\.task_id" -- pokemon_agent evals scripts tests`，逐条标注接收者类型（目标对象 / `TaskMemory` / `ActMemory` / `TaskInput` / `TaskOutput` / 其他），设计侧要求你先产出这张表再改；表里有无法判断的行，停下汇报。
4. 提示词渲染金标：现有哪些测试覆盖了 `plan`、`decompose`、`judge`、`choose`、`summarize*` 的渲染输出（`tests/prompt/`），确认它们对 D9 的参数改名敏感（改名后必须逐字不变）；没有覆盖的 prompt 任务，先在**改名前**补一个渲染快照测试（用现有夹具），再改名。
5. `tests/` 里是否有用 `Task(`、`GoalEntry(`、`TaskEntry(` 直接构造的夹具模块（`tests/_harness_fixtures/`、`tests/helpers`）：这些是改名的主要工作量，先列清单。
6. 是否还有 `docs/` 之外读取 `GoalEntry`/`TaskEntry` 字段名的 JSON 或配置（`settings/default.json`、`evals/config.json`、样本 JSON 里的 `frozen_tasks` 键）：样本 JSON 的键属于数据集（不可变，不改）；若适配代码读它，继续读旧键并在汇报里说明。
7. 全量基线**先跑**，必须全绿再动手；之后每个检查点结束再跑一次。

## 六、测试要求

不调用真实模型，不启动模拟器。

- **新增**：① dispatch 不改写目标 id：派发一个任务条目后，`TaskInput.goal.goal_id` 等于任务表条目的 `goal.goal_id`，`TaskInput.task_id` 等于 `f"{episode_id}-task{n}"`，二者不同；② 同一条目重试两次，两个 `TaskInput.goal.goal_id` 相同、`task_id` 不同；③ `PlanEntry` 在 run 层与 episode 层各构造一次，`apply_planning` 对同一份提案两层结果等价；④ 渲染金标（第五节第 4 项）。
- **既有**：全部断言保持不变；仅改名字与构造。
- 残留检查（不是 pytest，写进汇报）：改名后 `git grep` 里旧名只允许出现在：冻结数据与 `legacy_requests`、被列入"需要用户删除"的废弃文件、`docs/`、`CHANGELOG.md` 的历史条目；贴 grep 输出。

## 七、验收

- 全量基线先取（以实测为准，`failures=0`、`errors=0`、`skipped=72`）；最终同口径；**断言逻辑一条都不改**；`state_schema_hash` 守卫常量更新为当次算出的新值，汇报写旧值与新值。
- 守卫四条 `[ OK ]`；泛化 lint 通过；ruff 三项；两种 `git diff --stat` 逐行一致；`CHANGELOG.md` 顶部新增 712b-Ⅱ 条目（五段），"影响面"列出本 spec 全部改名对照（旧名 → 新名）。
- 汇报含：核实项结论；`.task_id` 接收者表与最终处理；每个检查点的改动文件数；提示词渲染金标"改名前后逐字相同"的证据；"需要用户删除"清单（预期含 `brain/interface/domain/task.py`、`schemas/harness/domain/goal_entry.py`、`task_entry.py`，以及只测被删类型的整份测试文件）；任何你判断**不该改名**的地方及理由。

## 八、停止条件

遇到下列任一情形停下汇报，不要重试、不要绕过：前置任务未合入；`.task_id` 接收者表里有无法判断的行；提示词渲染出现任何字符差异；需要改存盘字段、`pokemon_agent/world/`、冻结数据或 `legacy_requests` 才能通过测试；需要改断言逻辑；已落盘的旧 trace 需要继续被解析；某个检查点结束全量不绿且一次修复后仍不绿；需要执行被禁止的 git 命令；任何真实模型调用。

## 九、不做

不改任何行为与逻辑；不改 id 的值格式；不改存盘字段与服务端；不引入 `run_goal_id` 与 campaign 层的任何实现（714）；不改 `docs/`（697b）；不改世界端契约；不重命名 `plan_run`、`plan_episode`、`plan_task` 等函数名。

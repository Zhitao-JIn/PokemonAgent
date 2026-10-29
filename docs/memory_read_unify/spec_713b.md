# spec —— 713b：读取收敛——brain 的 select_expansion（固定实现）、三层读取迁移、删 output.memory、recall 收缩

> 编号 713b。每个任务一个 worktree；执行方不提交；删除由用户做。分支建议 `feat/memory-read-unify`，工作树 `.worktrees/memory-read-unify`。
> 依据：`docs/memory_read_unify/intent.md`（第四节）。前置：712b-Ⅰ、713a 已合入（本任务用到 `index`、`expand`、幂等 `memorize`、`campaign_id`、`episode_goal_id`、`task_goal_id`）。
> 本 spec 里的事实均由设计侧读代码核实；"待执行方核实"的项在对应检查点先核实，与此处不符就停下汇报。

## 一、背景与目标

目前三层的读取各写各的：`recall` + 四种条件 + `limit=10**6`；`store_run_memory`、`leave_chapter` 为查存在性要全表读；`EpisodeOutput.memory`、`TaskOutput.memory` 与库里是同一份记录。713a 已经在服务端备好 `index`、`expand` 与幂等写入。本任务做三件事：

1. brain 新增方法 `select_expansion`（**只"选"不"取"**），本任务只实现**固定**策略（不调模型）。
2. 三层的读取全部迁到统一的两种读法：**工作集读取**（本层直属下一级的完整记录，不经 select）与**背景读取**（同父、同目标 id 的兄弟记录，经 `select_expansion`）。
3. 删掉 `EpisodeOutput.memory`、`TaskOutput.memory` 与 `recall` 里 run、episode、task、act 的读取分支。

**行为要与现在逐条相同**——除下面第三节列出的四处**有意的行为差异**。

## 二、读取点对照（现状 → 新）

| 层 | 现读取点 | 现读法 | 新读法 |
|---|---|---|---|
| run | `harness/run/perceive/read_plan_context.py::_read_details` | `recall(run_id)` → episode 记录 | 工作集：`index(run_id)` + `expand` 全部 |
| run | 同文件 `_read_run_index` | `recall(runs=all)` 去掉本 run | 背景：`index(campaign_id)` 去掉 `run_id == 本 run`，经 select |
| run | `harness/run/store_run_memory/__init__.py` | `recall(runs=all)` 查存在性后 `memorize` | 直接 `memorize`，看返回的 `existing` |
| run | `harness/run/summarize_run/__init__.py` | 素材取 `state.episode_outputs[].memory` | 工作集：`index(run_id)` + `expand` 全部 |
| episode | `harness/episode/perceive/retrieve_task_memories.py` | `recall(episode_id)` 取 task | 工作集：`index(episode_id)` + `expand` 全部 |
| episode | `harness/episode/perceive/retrieve_episode_index.py` | `recall(run_id, goal_id)` 去掉本局 | 背景：`index(run_id)` 行里筛 `episode_goal_id == state.goal.task_id` 且 `episode_id != 本局`，经 select |
| episode | `harness/episode/episode_done/leave_chapter.py::store_empty_chapter` | `recall(episode_id)` 查存在性后补空章 | 见 D9 |
| task | `harness/task/perceive/retrieve_act_memories.py` | `recall(episode_id)` 取全局 act，再按 `task_id` 筛 | 工作集：`index(task_id)` + `expand` 全部 |
| task | `harness/episode/act/dispatch_task.py::_task_index`（经 `TaskInput.task_index`） | 对 `ep_ctx.task_memories` 纯过滤 | 背景：task 的 `perceive` 首圈自己 `index(episode_id)` 行里筛 `task_goal_id == state.entry_id` 且 `task_id != 本 task`，经 select；`dispatch_task._task_index`、`TaskInput.task_index` 删除 |

知识类读取（`retrieve_knowledge_semantic_memory.py`、`retrieve_run_knowledge.py`）不在范围，行为不变（只随 `recall` 的参数收缩改调用写法，见 D12）。

## 三、已知的有意行为差异（必须有测试钉死，必须在汇报里单列）

| 编号 | 差异 | 原因 |
|---|---|---|
| X1 | task 层背景由"目标文本相同"改为"`task_goal_id` 相同"（仍限本局、仍去掉本 task、仍按 `total_acts` 升序、仍去掉首末帧）。重拆后同文本但新 id 的任务不再继承旧记录；重开的任务（id 不变）继承 | intent Q1 |
| X2 | `summarize_run` 的素材由"`episode_outputs` 里 `memory` 非空的局"改为"库里本 run 的全部 episode 记录"。区别仅在于：因**异常**收场（`settle_episode_error`）的局，其空章此前不在素材里（那种局的 `EpisodeOutput.memory` 为 `None`），现在会在。顺序仍是执行序 | `EpisodeOutput.memory` 删除后素材只能来自库；这些空章本来就已在 `plan_ctx.details` 里供规划与判定使用 |
| X3 | 空章的计数不再取 state：`store_empty_chapter` 统一从 `index(episode_id)` + `expand` 读本局已写的 task 记录，`pointers` = 这些 task 的 `task_id`，`tasks_used` = 条数，`acts_used` = 各 `steps_used` 之和；无 task 记录时全为 0 / 空。此前 `leave_chapter` 取 `state.step`、`state.total_acts`，`settle_episode_error` 写死 0 | intent Q2 |
| X4 | `read_act_memory` 读账的 `query`、`refs`：此前读整局 act（`refs` 是整局条目，`query=episode_id=…`），现在只读本 task 的 act（`query=task_id=<本 task_id>`，`refs` 只含本 task）；`ActMemory` 列表本身与此前逐条相同 | 读取范围按 task 收窄 |

除上表外，所有 `read_*` 读账的 `kind`、`meta.source`、`query` 串、`refs`、次数与顺序**保持改动前逐一相同**；`write_*` 账的 `kind`、内容、次数也相同。

## 四、决定

| 编号 | 决定 |
|---|---|
| D1 | **brain 域模型**：新增 `pokemon_agent/brain/interface/domain/memory_selection.py`，`CatalogEntry`（`id: str`、`kind: str`、`goal: str`、`headline: str`、`keys: list[str]`、`summary: str`，`extra="forbid"`）与 `ExpansionChoice`（`expand: list[str]`、`reason: str`），并在 `brain/interface/__init__.py`、`brain/__init__.py` 导出（与 `Goal`、`Task` 同级的导出方式） |
| D2 | **BrainPort 新方法**（`brain/interface/brain_port.py`）：`select_expansion(self, *, purpose: str, situation: str, catalog: Sequence[CatalogEntry], expanded: Sequence[str], rounds_left: int) -> ExpansionChoice`，docstring 写清：只选不取；前置 `purpose` 非空、`rounds_left >= 0`；后置 `choice.expand` 中的 id 全部来自 `catalog` 且不在 `expanded` 里、无重复；不持有状态 |
| D3 | **Brain 实现**（`brain/brain.py`）：新增同名方法。**固定实现**：`rounds_left == 0` 或目录里没有未展开的条目 → `expand=[]`；否则 `expand` = 目录里所有不在 `expanded` 中的条目的 `id`（保持目录顺序），`reason="fixed: expand every catalog entry once"`。**不调模型、不产生 `ModelCall` 账、不进 provider、不进 prompt**。策略由 `Brain` 构造期的配置决定：`BrainLlmConfig` 新增 `expansion: str = "fixed"`（`brain/interface/llm_config.py`），取值只有 `"fixed"`、`"progressive"`；取 `"progressive"` 时 `Brain` 构造期抛明确的 `NotImplementedError("progressive expansion is implemented by task 700")`（700 再做） |
| D4 | **配置项**：`pokemon_agent/settings/schema/loop.py` 的 `LoopConfig` 新增 `memory_expansion: Literal["fixed", "progressive"]`，`pokemon_agent/settings/default.json` 的 `loop` 段新增 `"memory_expansion": "fixed"`；装配期把它作为裸字段交给 `BrainTool.build(...)`（新增关键字参数 `expansion: str = "fixed"`），由它写进 `BrainLlmConfig.expansion`（沿用"`build.py` 对 brain 零 import、`BrainLlmConfig` 在 `BrainTool.build` 内部构造"的既有接线规则） |
| D5 | **harness 侧能力对象**：新增信封 `FromHarnessToBrainToolSelectExpansionReq`（`purpose`、`situation`、`catalog: list[CatalogEntry]`、`expanded: list[str]`、`rounds_left: int`）与 `FromHarnessToBrainToolSelectExpansionResp`（`choice: ExpansionChoice`、`calls: list` 恒为空列表）；`pokemon_agent/direct/brain_tool.py` 新增 `Selector` 能力对象（`select_expansion(req) -> resp`，内部只转调 `BrainPort.select_expansion`，**不走 `_attempt_loop`、不渲染 prompt、不写 trace 调用账**），挂到 `BrainTool` 容器的 `selector` 属性；`pokemon_agent/direct/interface/ports.py` 新增 `SelectExpansionPort` 协议并导出；`RunRuntime`、`EpisodeRuntime`、`TaskRuntime` 各新增 `selector: SelectExpansionPort` 字段，`pokemon_agent/build.py` 把同一个 `selector` 实例分发给三层。接线以 `summarize_run` 为样板：`git grep -n -w -E "summarize_run|run_summarizer|RunSummarizePort|RunSummarizer" -- pokemon_agent` 列出全部接线点（约 19 个文件），`select_expansion` 逐点对应，但**不涉及** `prompt/`、provider、`render.py` |
| D6 | **读取循环的共用实现**：新增 `pokemon_agent/harness/memory_reads.py`，提供两个函数：`read_working_set(memory, scope) -> list[FromHarnessToMemoryToolRecallItem]`（`index(scope)`，把全部行的 `id` 交给 `expand`，按目录顺序返回条目；`missing` 非空视为库不一致，抛带 id 清单的 `AssertionError`）与 `read_background(memory, selector, scope, *, keep, purpose, situation="", max_rounds=2) -> list[FromHarnessToMemoryToolRecallItem]`（`index(scope)` → 用 `keep(row)` 筛目录行 → 构 `CatalogEntry` 列表 → 循环：调 `selector.select_expansion`（`rounds_left = max_rounds - 已用轮数`）；返回的 id 若不在目录里、已展开过、或有重复，**抛 `AssertionError`**（固定实现不会触发，留给 700）；`expand` 为空即停；否则 `memory.expand(ids)` 累积；轮数用完即停）。返回条目**按目录顺序**排列，与选择顺序无关。`purpose` 取 `"run.background"`、`"episode.background"`、`"task.background"`；`situation` 本任务一律空串（700 再填）。三层节点调用这两个函数后，**转成原来的类型的写法不变**：`EpisodeMemory(**item.payload, markdown=item.content)`、`RunMemory(**item.payload, markdown=item.content)`、`TaskMemory.model_validate(item.payload)`、`ActMemory.model_validate(item.payload)` |
| D7 | **run 层**：`read_plan_context.py` 的 `_read_details` 用 `read_working_set(memory, {"run_id": state.run_id})`；`_read_run_index` 用 `read_background(memory, selector, {"campaign_id": state.campaign_id}, keep=lambda row: row.run_id != state.run_id, purpose="run.background")`；两本读账（`READ_EPISODE_MEMORY` 与 `READ_RUN_MEMORY`）的 `query` 串与 `refs` 保持现状（`run_id={run_id}`、`runs=all`——**`query` 串原样保留，不因范围变化而改**）。`store_run_memory`：直接 `memorize`，返回里 `existing` 非空则不写账、`return {}`；否则照旧写 `WRITE_RUN_MEMORY` 账。`summarize_run`：素材由 `read_working_set(deps.memory, {"run_id": state.run_id})` 转 `EpisodeMemory` 得到（取代 `state.episode_outputs[].memory`）；空素材的降级逻辑（`无可蒸素材` 空章）不变 |
| D8 | **episode 层**：`retrieve_task_memories` 用 `read_working_set(memory, {"episode_id": ep})`；`retrieve_episode_index` 用 `read_background(memory, selector, {"run_id": state.run_id}, keep=lambda row: row.episode_goal_id == state.goal.task_id and row.episode_id != state.episode_id, purpose="episode.background")`，原有的 `assert`（同 run、同目标）保留；两者的读账 `query`、`refs` 不变。`summarize_episode` 与 `leave_chapter` 的返回值里删掉 `"memory"` |
| D9 | **空章写入统一**（X3）：`harness/episode/episode_done/leave_chapter.py::store_empty_chapter` 改为纯写入、无返回值：先 `read_working_set(deps.memory, {"episode_id": episode_id})` 取本局已写的 task 记录算 `pointers`、`tasks_used`、`acts_used`（X3 的口径），再 `memorize` 空章；返回里 `existing` 非空则不写 `WRITE_EPISODE_MEMORY` 账，`stored` 非空才写。形参里的 `tasks_used`、`acts_used`、`pointers` 删除（改由读取得出），其余（`run_id`、`run_goal`、`episode_goal_id`、`episode_id`、`goal`、`termination`、`reason`、`source`、`step`）保留，`leave_chapter` 与 `settle_episode_error` 两个调用方同步。`leave_chapter` 返回 `{}`；`settle_episode_error` 的 `EpisodeOutput` 不再带 `memory` |
| D10 | **task 层**：`retrieve_act_memories` 用 `read_working_set(memory, {"task_id": state.task.task_id})`，转 `ActMemory`，读账 `kind`、`meta` 不变，`query`、`refs` 按 X4。新增单元 `harness/task/perceive/retrieve_task_background.py`（并入 `perceive` 的单元序列，位置紧跟 `retrieve_act_memories`）：**只在首圈执行**（判据：`state.task_ctx.task_index_loaded` 为 False 时读，读完置 True；之后每圈直接返回 `{}`，保证一个 task 内只读一次，与旧 `task_index` "task 内不变"一致）：`read_background(memory, selector, {"episode_id": state.episode_id}, keep=lambda row: row.task_goal_id == state.entry_id and row.task_id != state.task.task_id, purpose="task.background")`，转 `TaskMemory`，按 `total_acts` 升序，去掉 `first_frame`、`last_frame`（`model_copy(update={"first_frame": None, "last_frame": None})`，与旧 `_task_index` 一致），写入 `task_ctx.task_index`。**不新增 trace 读账**（与旧 `_task_index` 一样无账）。`TaskContext`（`task_state.py`）新增 `task_index: list[TaskMemory]` 与 `task_index_loaded: bool = False`；`TaskState.task_index` 字段删除；`task/plan_task/__init__.py`、`task/review_and_judge/__init__.py` 改读 `state.task_ctx.task_index`；`TaskInput.task_index` 删除（`schemas/harness/domain/task_io.py`），`task/task_entry.py` 与 `episode/act/dispatch_task.py`（`_task_index` 函数、`task_index=` 实参及不再使用的 import）同步 |
| D11 | **删 `output.memory`**：`EpisodeOutput.memory`（`schemas/harness/domain/episode_io.py`）、`TaskOutput.memory`（`task_io.py`）删除；`EpisodeRunState.memory`、`TaskState.memory`（若存在）及其写入点（`summarize_episode`、`leave_chapter`、`summarize_task`、`task_done/mechanical.py` 的返回里的 `"memory"` 键）、读取点（`close_episode.py`、`close_task.py` 的 `memory=state.memory`）一并删除；先 `git grep -n -E "\.memory\b|\"memory\"|memory=" -- pokemon_agent/harness pokemon_agent/schemas/harness` 列出全部读取点并逐个确认（`RunResult`、`budget_record.py`、trace `render` 等是否读它）。**不得**因此删除 trace 写账的 `memory=` 参数（那是 `FromHarnessToTraceToolAppendReq.memory`，另一回事） |
| D12 | **`recall` 收缩**（`memory/recall.py`、`mcp_servers/memory_server.py`、`FromHarnessToMemoryToolRecallReq`、`mcpclient/memory_tool.py`、`mcpclient/memory_local.py`）：只保留 knowledge 的语义检索：`MemoryCapability.recall(query, limit)` 要求 `query` 非空（`assert`），删除 `conditions` 参数与 `_recall_acts`、`_recall_tasks`、`_recall_episode_summaries`、`_recall_run_memories` 四个分支函数及其只被它们使用的辅助；MCP `recall` 工具与 `FromHarnessToMemoryToolRecallReq` 同步去掉 `conditions`（`query`、`limit` 保留）；两处知识检索调用方（`retrieve_knowledge_semantic_memory.py`、`retrieve_run_knowledge.py`）不再传 `conditions={}`。`FromHarnessToMemoryToolRecallItem` 保持（`expand` 复用）。`_check_step_monotonic` 等与 `memorize` 相关的代码不动 |
| D13 | `state_schema_hash` 守卫：state 类字段增删（`TaskContext` 加两项、`TaskState`/`EpisodeRunState` 删字段）会改它；把 `tests/budget/test_budget_settlement.py::test_state_schema_is_frozen_after_advisory_budget_separation` 的常量改成当次算出的新值，汇报写明旧值与新值。别的测试因此需要改动时只改该常量，超出即停下汇报 |
| D14 | **测试替身与夹具**：`tests/_harness_fixtures/` 里的假 memory 端口、假 selector 补上 `index`、`expand`、`select_expansion`；凡原来靠假 `recall` 喂 run、episode、task、act 记录的夹具，改为喂 `index`/`expand`，**断言一条不放宽**。只测被删接口的**整份**测试文件（预期有 `tests/harness/episode/test_task_index_dispatch.py`）留在 worktree 不删，列入"需要用户删除"，最终跑两遍（全量允许红 + `--ignore=` 那些文件必须绿）；混合文件只删专测被删接口的用例。X1–X4 引起的断言变化是**唯一**允许改断言的情形，逐条列在汇报里（文件、用例、旧断言、新断言、对应的 X 编号） |
| D15 | 评测与数据：`evals/**` 下调用 `recall` 的地方（`git grep -n "recall(" -- evals scripts`）同步 D12；冻结数据与 `legacy_requests` 不动 |

## 五、检查点

| 检查点 | 内容 | 核对点 |
|---|---|---|
| CP0 核实 | 第七节核实项 | 与本 spec 事实一致 |
| CP1 brain 与接线 | D1–D5 | `select_expansion` 固定实现的单元测试通过；三层 runtime 都有 `selector`；`BrainTool.build` 取 `"progressive"` 抛错 |
| CP2 共用读取循环 | D6 | `read_working_set`、`read_background` 的单元测试通过（含非法 id 触发 `AssertionError`、轮数用完即停） |
| CP3 run 层 | D7 | run 层读取与写入迁移完成，golden 的 run 部分通过 |
| CP4 episode 层 | D8、D9 | golden 的 episode 部分通过 |
| CP5 task 层与 state | D10、D11、D13 | golden 的 task 部分通过（含 X1）；首圈只读一次的测试通过 |
| CP6 recall 收缩与清尾 | D12、D14、D15 | `git grep` 里 `conditions=` 对 `recall` 的调用为 0；全量绿 |

## 六、允许范围

- `pokemon_agent/brain/interface/{brain_port.py,llm_config.py,__init__.py}`、`pokemon_agent/brain/interface/domain/memory_selection.py`（新）、`pokemon_agent/brain/{brain.py,__init__.py}`
- `pokemon_agent/direct/brain_tool.py`（`Selector`、`BrainTool`、`build` 的 `expansion` 参数）、`pokemon_agent/direct/interface/{ports.py,__init__.py}`、`pokemon_agent/build.py`
- `pokemon_agent/schemas/harness/communication/FromHarnessToBrainToolSelectExpansion{Req,Resp}.py`（新）、`FromHarnessToMemoryToolRecallReq.py`、`pokemon_agent/schemas/harness/__init__.py`、`pokemon_agent/schemas/harness/domain/{episode_io,task_io}.py`
- `pokemon_agent/settings/schema/loop.py`、`pokemon_agent/settings/default.json`
- `pokemon_agent/memory/recall.py`（D12 的收缩）、`pokemon_agent/mcp_servers/memory_server.py`、`pokemon_agent/mcpclient/{memory_tool,memory_local}.py`
- `pokemon_agent/harness/memory_reads.py`（新）；`pokemon_agent/harness/run/{runtime.py,run_state.py(若需),perceive/read_plan_context.py,store_run_memory/__init__.py,summarize_run/__init__.py,act/settle_episode_error.py}`；`pokemon_agent/harness/episode/{episode_runtime.py,episode_state.py,perceive/retrieve_task_memories.py,perceive/retrieve_episode_index.py,perceive/retrieve_knowledge_semantic_memory.py,episode_done/{leave_chapter,summarize_episode,close_episode}.py,act/dispatch_task.py}`；`pokemon_agent/harness/task/{task_runtime.py,task_state.py,task_entry.py,perceive/__init__.py,perceive/retrieve_act_memories.py,perceive/retrieve_task_background.py(新),plan_task/__init__.py,review_and_judge/__init__.py,task_done/{summarize_task,mechanical,close_task}.py}`；`pokemon_agent/harness/run/perceive/retrieve_run_knowledge.py`
- `evals/**` 与 `scripts/**` 中调用 `recall(` 的位置（D15）
- 依赖上述的测试、夹具与新增测试（`tests/harness/memory_reads/` 新目录、`tests/brain/` 下 `select_expansion` 测试）
- `CHANGELOG.md`

不改：`docs/`（除本 spec）、`pokemon_agent/prompt/`（含任何提示词文本）、`pokemon_agent/world/`、冻结数据、`evals/common/legacy_requests/**`、`pokemon_agent/direct/trace/`（读账与写账的渲染一律不动）、`select_expansion` 的渐进实现与提示词（700）。

## 七、待执行方先核实（动手前必须核）

1. 713a 已合入：`git grep -n "def index\|def expand" -- pokemon_agent/memory/recall.py` 与 `git grep -n "class FromHarnessToMemoryToolIndexReq"`；没有就停下汇报。
2. `git grep -n -E "\.recall\(|recall\(" -- pokemon_agent evals scripts tests`：列出全部调用点，与第二节对账；清单外的调用点（尤其是 `query` 非空且带 `conditions` 的）停下汇报。
3. `output.memory` 的全部读取点（D11 的命令）；`EpisodeRunState`、`TaskState` 是否真有 `memory` 字段（设计侧见到 `close_episode.py` 传 `memory=state.memory`、`close_task.py` 传 `memory=state.memory`）。
4. task 层 `perceive` 的单元序列（`harness/task/perceive/__init__.py`）里，新增单元放在 `retrieve_act_memories` 之后、`get_action_space` 之前是否会影响现有账的次序（它不写任何账，预期无影响）。
5. 现有测试里断言 `read_act_memory` 的 `query`、`refs`，或断言 `task_index`、`TaskInput.task_index` 的位置：逐个列出（X1、X4 的预期改动面）。
6. `BrainTool.build` 的现有关键字参数与 `build.py` 里怎么调它：确认新增 `expansion` 参数不破坏现有调用；`Brain` 构造期是否允许 `BrainLlmConfig` 全部链路为 `None`（固定实现不需要任何 provider）。
7. 全量基线**先跑**，必须全绿再动手。

## 八、测试要求

不调用真实模型，不启动模拟器。

**金标测试**（必须）：`tests/harness/memory_reads/test_golden_reads.py`，数据全部合成，用 713a 之后的 `MemoryCapability` 与临时目录。在测试文件内**保留"旧读法"的参考实现**（用 `recall` 的旧条件写成小函数，因为旧读取点代码已被替换；`recall` 的旧分支在 CP6 才删除，所以金标先在 CP3–CP5 阶段对着真实旧分支比对；CP6 删除分支前，把比对结果固化成期望值写进测试，再删分支）。合成数据：同一 campaign 下 3 个 run（含 1 个当前 run）+ 另一个 campaign 的 1 个 run；当前 run 有 3 个 episode（2 个不同的 `episode_goal_id`，其中 1 个是空章，1 个是异常空章）；某 episode 下 4 个 task 记录（2 个 `task_goal_id`，其中一个目标重试过一次）；两个 task 各若干 act。比对项：run 工作集、run 背景、episode 工作集、episode 背景、act 工作集——新读法与旧参考实现取到的**记录序列（`payload` 与 `content`）逐条相同**；task 背景按 X1 的新口径断言（同 `task_goal_id`、非本 task、`total_acts` 升序、首末帧为 `None`）。

另需的测试：
- `select_expansion` 固定实现：目录空、`rounds_left=0`、部分已展开、全部未展开四种情形；`BrainLlmConfig(expansion="progressive")` 抛 `NotImplementedError`。
- `read_background`：选择器返回目录外 id、重复 id、已展开 id 各抛 `AssertionError`；`max_rounds=1` 时只调用一次选择器；返回顺序按目录顺序（用一个反序返回的假选择器验证）。
- X2：`summarize_run` 素材含异常空章，且顺序为执行序。
- X3：`store_empty_chapter` 在本局已有 2 条 task 记录时，`pointers`、`tasks_used`、`acts_used` 的取值；无记录时为空与 0；本局已有正式 episode 记录时不覆盖、不写账。
- `store_run_memory`：已存在不重复写、不写账；不存在则写一条并写账。
- task 背景首圈读一次：用计数的假 memory 端口，跑 task `perceive` 三圈，`index(episode_id)` 只被调用一次。
- `recall` 收缩：空 `query` 被拒；knowledge 检索行为不变（沿用现有用例）。
- `output.memory` 删除后，`EpisodeOutput`、`TaskOutput` 的序列化形状里不再有 `memory`。

## 九、验收

- 全量基线先取（以实测为准，`failures=0`、`errors=0`、`skipped=72`）；最终同口径；现有断言只在 X1–X4 与 D13、D14 允许的范围内改，其余**一条都不改**，改了的逐条列清单。
- 守卫四条 `[ OK ]`；ruff 三项；两种 `git diff --stat` 逐行一致；`CHANGELOG.md` 顶部新增 713b 条目（五段），"影响面"里写明 X1–X4、`recall` 的参数收缩、`state_schema_hash` 旧值与新值、新增的配置项 `loop.memory_expansion`。
- `git grep` 复查并贴输出：`pokemon_agent/harness/` 下对 `memory.recall(` 的调用只剩两处知识检索；`_task_index`、`TaskInput.task_index`、`EpisodeOutput.memory`、`TaskOutput.memory` 为 0；`recall` 的 `conditions` 为 0。
- 汇报含：核实项结论；第二节每个读取点的"改动前 `recall` 请求 → 改动后 `index`/`expand` 请求"对照表；X1–X4 对应的测试与断言改动清单；"需要用户删除"清单。

## 十、停止条件

遇到下列任一情形停下汇报，不要重试、不要绕过：改动超出允许范围；起点不是全绿；713a 未合入；金标比对出现 X1–X4 之外的差异；`output.memory` 有第三节之外的读取点；`select_expansion` 固定实现需要调用模型或写 trace 调用账；`state_schema_hash` 变化后别处还需改动；需要改 `pokemon_agent/prompt/` 或 `pokemon_agent/direct/trace/`；需要执行被禁止的 git 命令；任何真实模型调用。

## 十一、不做

不做渐进实现、`select_expansion` 的提示词、模型、预算与 `situation` 的填充（700）；不引入字符上限与截断；不改 `index`/`expand` 的服务端行为（713a）；不动知识检索；不改 `decide_action`；纯改名（`working_set`、`background` 等 state 字段名、`Goal`、`PlanEntry`、`eval_` 前缀）留给 712b-Ⅱ；文档同步另案（697b）。

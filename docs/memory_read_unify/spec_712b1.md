# spec —— 712b-Ⅰ：记忆记录的存盘字段（goal_id、entry_id 改名，新增 task_goal_id 与 campaign_id）

> 编号 712b-Ⅰ。每个任务一个 worktree；执行方不提交；删除由用户做。分支建议 `feat/record-fields`，工作树 `.worktrees/record-fields`。
> 依据：`docs/memory_read_unify/intent.md`（第三节命名与 id 规则、第五节顺序）。本任务只动**存盘字段**及其直接携带者，是冻结种子之前必须定下的最后一次存盘格式变更；其余纯改名（`Goal`、`PlanEntry`、`working_set`/`background`、`eval_` 前缀）留给 712b-Ⅱ。
> 前置：712a 已合入更好（不强制，文件基本不交集）。
> 本 spec 里的事实均由设计侧读代码核实；"待执行方核实"的项在对应检查点先核实，与此处不符就停下汇报。

## 一、要解决的问题

四种存盘记录里，"目标 id"这个概念命名混乱或缺失：

- `EpisodeMemory.goal_id`：所属 episode 目标的 id（来自 run 层目标表条目的 `task.task_id`）。
- `TaskMemory.entry_id`：所属 task 目标的 id（来自 episode 任务表的 `entry_id`），类型 `str | None`。
- `ActMemory`：只有 `episode_id`、`task_id`（执行 id）、`run_id`，**没有** task 目标 id，链条断在这里。
- `RunMemory`：没有 campaign 归属，无法表达"同一 campaign 下的过往 run"。

统一规则（intent 第三节）：每层两种 id——目标 id `<层>_goal_id`（逻辑的，重试不变）与执行 id `<层>_id`（一次派发一个）；顶层只有 `campaign_id`。本任务把存盘字段改成这套名字。**id 的值格式一律不动。**

## 二、决定

| 编号 | 决定 |
|---|---|
| D1 | `pokemon_agent/schemas/memory/datastore/episode_memory.py`：字段 `goal_id` 改名 `episode_goal_id`（`str`，默认 `""`），描述改为"所属 episode 目标的 id；与 `run_id` 共同限定背景范围"，去掉"L1 goal"字样 |
| D2 | `pokemon_agent/schemas/memory/datastore/task_memory.py`：字段 `entry_id` 改名 `task_goal_id`，类型由 `str \| None`（默认 `None`）改为 `str`（默认 `""`），描述改为"所属 task 目标的 id"。测试里给它传 `None` 的改为传 `""` 或省略 |
| D3 | `pokemon_agent/schemas/memory/datastore/act_memory.py`：`ActMemory` 新增 `task_goal_id: str = Field(default="", description="这条经验属于哪个 task 目标（harness 盖章）")`，放在 `task_id` 之后 |
| D4 | `pokemon_agent/schemas/memory/datastore/run_memory.py`：`RunMemory` 新增 `campaign_id: str = Field(default=DEFAULT_CAMPAIGN_ID, ...)`；同文件定义模块级常量 `DEFAULT_CAMPAIGN_ID = "default"` 并导出（`pokemon_agent/schemas/memory/__init__.py` 同步导出），作为全仓唯一来源。默认值取 `"default"` 的理由：在 plan L0 落地之前所有 run 同属一个 campaign，`index(campaign_id="default")` 恰好等价于现在的 `runs=all` |
| D5 | **盖章** `ActMemory.task_goal_id`：`pokemon_agent/harness/task/perceive/store_step_episode_memory.py` 里 `entry.model_copy(update={...})` 已盖 `run_id`、`task_id`，在同一处加 `"task_goal_id": state.entry_id`（`TaskState.entry_id` 是现成的 task 目标 id）。落盘 metadata 不加此键（713 再定） |
| D6 | **盖章** `TaskMemory.task_goal_id`：`FromHarnessToBrainToolSummarizeTaskReq`（`schemas/harness/communication/FromHarnessToBrainToolSummarizeTaskReq.py`）的字段 `entry_id` 改名 `task_goal_id`；`pokemon_agent/direct/brain_tool.py` 里 `TaskMemory(...)` 组装处（约第 918–921 行）`entry_id=req.entry_id` 改为 `task_goal_id=req.task_goal_id`；调用方 `harness/task/task_done/summarize_task.py`（约第 41 行）与 `harness/task/task_done/mechanical.py`（约第 26 行）里的 `entry_id=state.entry_id` 改为 `task_goal_id=state.entry_id`（**`TaskState.entry_id` 本身不改名**，留给 712b-Ⅱ） |
| D7 | **盖章** `EpisodeMemory.episode_goal_id`：`FromHarnessToBrainToolSummarizeReq`（`schemas/harness/communication/FromHarnessToBrainToolSummarizeReq.py`）的字段 `goal_id` 改名 `episode_goal_id`，描述去掉"L1 goal"；`direct/brain_tool.py` 约第 749–753 行 `goal_id=req.goal_id` 改为 `episode_goal_id=req.episode_goal_id`；调用方 `harness/episode/episode_done/summarize_episode.py`（约第 46 行）、`harness/episode/episode_done/leave_chapter.py`（`store_empty_chapter` 的形参 `goal_id` 改名 `episode_goal_id`，函数体内 `EpisodeMemory(goal_id=...)` 同步；`leave_chapter` 调用处约第 109 行）、`harness/run/act/settle_episode_error.py`（约第 29 行 `store_empty_chapter(goal_id=...)` 的实参名）按新名传，**值不变**（仍取 `state.goal.task_id` / `episode_input.goal.task_id`） |
| D8 | **`campaign_id` 链路**：`pokemon_agent/harness/run/run_state.py` 的 `RunState` 新增 `campaign_id: str = Field(default=DEFAULT_CAMPAIGN_ID, ...)`（这是本任务唯一的 state 改动，`state_schema_hash` 会变，见 D14）；`pokemon_agent/harness/run/run_entry.py` 的 `new_run(...)` 新增关键字参数 `campaign_id: str = DEFAULT_CAMPAIGN_ID`，写进初始 `RunState`；`pokemon_agent/harness/run/harness.py` 的 `RunHarness.run(...)` 同样新增并转调；`pokemon_agent/harness/run/summarize_run/__init__.py` 的 `_chapter(...)` 与 `_request(...)` 盖 `campaign_id=state.campaign_id`；`FromHarnessToBrainToolSummarizeRunReq` 新增 `campaign_id: str = DEFAULT_CAMPAIGN_ID`；`direct/brain_tool.py` 约第 837 行 `RunMemory(...)` 组装处带上 `campaign_id=req.campaign_id`。评测 runner（`evals/.../solver/runner/one.py`）**不传** `campaign_id`，用默认值 |
| D9 | **memory 服务端**（`pokemon_agent/memory/recall.py`，同一份存盘格式的一部分）：① `_memorize_episode` 的 metadata 键 `goal_id` 改为 `episode_goal_id`（值取 `memory.episode_goal_id`）；② `_memorize_run` 的 metadata 增加 `"campaign_id": memory.campaign_id`；③ `recall` 的条件键 `goal_id` 改为 `episode_goal_id`：docstring、`"run_goal is not an episode scope; use run_id and episode_goal_id"` 的报错文案、`goal_id and not run_id` 校验（改名后的报错文案同步为 `episode_goal_id recall requires run_id`）、`_recall_episode_summaries` 里的等值键白名单 `("run_id", "episode_id", "goal_id")` 全部同步 |
| D10 | `pokemon_agent/schemas/harness/communication/FromHarnessToMemoryToolRecallReq.py`：docstring 与字段说明里的 `goal_id`、"L1 goal" 改为 `episode_goal_id`、"episode 目标"；`pokemon_agent/harness/episode/perceive/retrieve_episode_index.py` 的 `conditions`（约第 33 行）、断言（约第 44 行 `memory.goal_id`）、查询日志串（约第 57 行）改用 `episode_goal_id`，值不变 |
| D11 | **prompt 记录镜像**：`pokemon_agent/prompt/records.py` 里镜像存盘记录的两个类跟着改：`TaskRecord.entry_id` → `task_goal_id`（类型对应 `str`，默认 `""`），`EpisodeRecord.goal_id` → `episode_goal_id`；查 `prompt/` 下是否有读取这两个字段名的渲染代码，有则同步，**提示词文本内容不得变化**（同一份输入渲染出的字符串逐字相同）。`records.py` 里镜像 **state** 的类（如 `TaskEntryRecord` 的 `entry_id`）不动 |
| D12 | **trace 账**：`pokemon_agent/direct/trace/render.py` 的 `_EPISODE_BODY_DROP` 里的 `"goal_id"` 改为 `"episode_goal_id"`（它是 `EpisodeMemory` 字段，丢弃集合必须跟着字段名走，否则这个字段会漏进写账正文）；`_TASK_BODY_DROP` 本来不含 `entry_id`（它一直进写账正文），改名后正文里的键由 `entry_id` 变为 `task_goal_id`，**不新增丢弃项**；**`run_memory_write`（约第 748 行起）里内联的丢弃集合必须新增 `"campaign_id"`**：它与 `run_id` 同属来源章身份，而 `WriteRunMemoryContent`（`direct/trace/content.py`）是 `extra="forbid"` 的严格解析模型，漏掉会让 `write_run_memory` 账解析失败；`ActMemory.task_goal_id` 不加丢弃项（`write_act_memory` 没有严格解析模型）。**生命周期账**（`episode_start`、`episode_end`、`task_start`、`task_end`、`settle_goal`、`settle_task` 里的 `goal_id`、`entry_id` 键，以及 `direct/trace/content.py` 的 `EpisodeStartContent.goal_id`、`SettleGoalContent.goal_id`、`TaskStartContent.entry_id`、`TaskEndContent.entry_id`）镜像的是 state，**不改**，留给 712b-Ⅱ |
| D13 | **不改**（留给 712b-Ⅱ）：`EpisodeOutput.goal_id`（`schemas/harness/domain/episode_io.py`）、`harness/episode/episode_done/close_episode.py`、`harness/run/review_and_judge/review_and_judge.py` 里 `outcome.goal_id`、`TaskEntry.entry_id`、`TaskInput.entry_id`、`TaskOutput.entry_id`、`TaskState.entry_id`、`GoalEntry`、`plan_episode._to_tasks(goal_id=...)` 的形参名、`harness/planning.py`。这些是 state 或模块内部名，与存盘格式无关 |
| D14 | `state_schema_hash` 守卫：`RunState` 新增字段会改它，把 `tests/budget/test_budget_settlement.py` 里 `test_state_schema_is_frozen_after_advisory_budget_separation` 的常量改成当次算出的新值，汇报里写明旧值与新值（eval_freeze spec 的 D12 有先例）。若还有别的测试因此要改，只改该常量，别处出现需要改动即停下汇报 |
| D15 | **冻结数据不碰**：`evals/dataset/**` 下的所有 `.json` 数据与 `.schema.json`、`evals/common/legacy_requests/**`、`eval_assets_pack*` 一律不改（数据集版本一经发布不可变；`legacy_requests` 是冻结 v1 请求的只读审计契约，自带旧模型副本）。数据里的旧键 `goal_id`、`entry_id` 被当前模型忽略（`datastore` 下的模型没有设 `extra="forbid"`）。`evals/dataset/brain_calls/scope_audit.py`、`independent_reference.py` 等 **`.py` 工具**若读取了被改名的记忆字段（`memory.goal_id`、`request.goal_id` 一类），按新名改；若它们读的是冻结数据里的旧键，则保持读旧键，不做兼容层，并在汇报里说明 |
| D16 | 不新增兼容逻辑：不写 `AliasChoices`、不读旧键。仓库里现有 `memory/` 只有 `knowledge_memory`，没有 episode、run、task、act 记录需要迁移 |

## 三、检查点

| 检查点 | 内容 | 核对点 |
|---|---|---|
| CP0 核实 | 第五节核实项，贴 grep 输出 | 与本 spec 事实一致 |
| CP1 记录模型 | D1–D4 | 四个模型字段如上；`pokemon_agent/schemas/memory/__init__.py` 导出 `DEFAULT_CAMPAIGN_ID` |
| CP2 盖章链路 | D5–D8 | 摘要路径与机械摘要路径都盖章；`campaign_id` 从 `new_run` 一路到 `RunMemory` |
| CP3 服务端与信封 | D9、D10 | metadata 键与条件键同步，往返读写用例通过 |
| CP4 镜像与账 | D11、D12、D15 | 提示词输出逐字不变；`write_run_memory` 账仍能被 `parse` 解析（含 `campaign_id` 已丢弃）；写账正文的键名变化已在汇报列出 |
| CP5 测试与守卫 | D14 与第六节 | 全量绿，`state_schema_hash` 常量已更新 |

## 四、允许范围

- `pokemon_agent/schemas/memory/datastore/{episode_memory,task_memory,act_memory,run_memory}.py`、`pokemon_agent/schemas/memory/__init__.py`
- `pokemon_agent/schemas/harness/communication/{FromHarnessToBrainToolSummarizeReq,FromHarnessToBrainToolSummarizeTaskReq,FromHarnessToBrainToolSummarizeRunReq,FromHarnessToMemoryToolRecallReq}.py`
- `pokemon_agent/memory/recall.py`
- `pokemon_agent/direct/brain_tool.py`（只改上述组装处与 `Summarize*Req` 字段名）
- `pokemon_agent/direct/trace/render.py`（只改 D12 的丢弃集合，含 `run_memory_write` 的内联集合）
- `pokemon_agent/prompt/records.py`（D11；渲染代码若需同步，限 `pokemon_agent/prompt/` 下读这两个字段名的位置）
- `pokemon_agent/harness/task/perceive/store_step_episode_memory.py`、`pokemon_agent/harness/task/task_done/{summarize_task,mechanical}.py`
- `pokemon_agent/harness/episode/episode_done/{summarize_episode,leave_chapter}.py`、`pokemon_agent/harness/episode/perceive/retrieve_episode_index.py`
- `pokemon_agent/harness/run/act/settle_episode_error.py`、`pokemon_agent/harness/run/run_state.py`、`pokemon_agent/harness/run/run_entry.py`、`pokemon_agent/harness/run/harness.py`、`pokemon_agent/harness/run/summarize_run/__init__.py`
- `evals/dataset/brain_calls/` 下的 `.py` 工具（仅 D15 说明的情形）
- 依赖上述字段的测试与夹具（`git grep -w -E "goal_id|entry_id" -- tests` 的命中，约 76 处，按 D1–D12 判断是否属于存盘字段），只改依赖部分
- `CHANGELOG.md`

不改：`docs/`（除本 spec）、`evals/dataset/**` 数据文件、`evals/common/legacy_requests/**`、`eval_assets_pack*`、数据集与冻结种子、`pokemon_agent/brain/`、D13 列出的 state 与内部名。

## 五、待执行方先核实（动手前必须核）

1. `git grep -n -w -E "goal_id|entry_id" -- pokemon_agent evals scripts tests`：全部命中按"存盘字段（本任务改）/ state 与生命周期账（D13、D12，不改）/ 冻结数据与旧模型（D15，不改）"三类对账，贴分类表；放不进三类的命中停下汇报。
2. `pokemon_agent/schemas/memory/datastore/*.py` 的模型没有设 `extra="forbid"`（设计侧核实：`episode_memory`、`task_memory`、`run_memory` 无 `model_config`；`act_memory` 仅 `Facts` 子类 `extra="allow"`）。若有 `forbid`，停下汇报。
3. `prompt/` 下渲染代码有没有直接读 `record.goal_id` 或 `record.entry_id`（`TaskRecord`、`EpisodeRecord` 的）；设计侧只核实到 `prompt/tasks/fragments/task_table/v1/assemble.py` 读的是 `TaskEntryRecord.entry_id`（state 镜像，不改）。
4. `direct/trace/render.py` 里 `_EPISODE_BODY_DROP`（约第 646 行）、`_TASK_BODY_DROP`（约第 625 行）、`_STEP_BODY_DROP`（约第 612 行）与 `run_memory_write` 内联丢弃集合（约第 757 行）的现状；确认 `direct/trace/parse.py` 的 `CONTENT_MODELS` 里只有 `WRITE_RUN_MEMORY` 对应严格模型（设计侧核实：没有 `write_act/task/episode_memory` 的严格模型）；贴出。
5. `evals/dataset/brain_calls/scope_audit.py`（第 11、42、50、93 行）与 `independent_reference.py`（第 123 行）读的 `goal_id` 来自哪里（当前模型还是冻结数据旧键）；贴结论。
6. `TaskMemory` 在测试里被构造时 `entry_id` 的各种用法（`None`、省略、字符串）：列出，改成新名后保持测试意图。
7. 全量基线**先跑**，必须全绿再动手；不绿停下汇报。

## 六、测试要求

不调用真实模型，不启动模拟器。新增合成测试（放 `tests/memory/` 与 `tests/harness/` 下合适位置，沿用现有夹具）：

- 往返：`memorize` 一条带 `episode_goal_id` 的 `EpisodeMemory`，`recall(conditions={"run_id": ..., "episode_goal_id": ...})` 只取回同 `episode_goal_id` 的；`conditions` 里带旧键 `goal_id` 时不再生效（按实现应抛错或被忽略，以现有白名单行为为准，写进断言）。
- `RunMemory` 默认 `campaign_id == "default"`，显式给值时 `memorize` 后 metadata 里有该值。
- `ActMemory.task_goal_id`：走一遍 `store_step_episode_memory`，落库的记忆里 `task_goal_id == state.entry_id`。
- `TaskMemory.task_goal_id`：机械摘要路径与摘要器路径各一例，值等于 `state.entry_id`。
- `new_run(campaign_id="c1")` 到 `RunMemory.campaign_id == "c1"` 的合成端到端（用现有替身 harness，不起模拟器）。
- 写账可解析：带 `campaign_id` 的 `RunMemory` 经 `run_memory_write` 渲染后，能被 `direct/trace/parse.py` 的 `parse` 读成 `WriteRunMemoryContent`（不抛 `extra="forbid"` 错误）。
- 提示词不变：对 D11 涉及的渲染，用改动前后同一份 `EpisodeMemory`、`TaskMemory` 输入，渲染字符串逐字相同（现有 golden 用例已覆盖则不重复新增，在汇报里指出是哪几个）。

## 七、验收

- 全量基线先取（预期以实测为准，`failures=0`、`errors=0`、`skipped=72`）；最终同口径；**现有断言一条都不改**（改的只是字段名与夹具构造；`state_schema_hash` 常量除外，见 D14）。
- 守卫四条 `[ OK ]`；ruff 三项；两种 `git diff --stat` 逐行一致；`CHANGELOG.md` 顶部新增 712b-Ⅰ 条目（五段），"影响面"里写明：存盘字段名变化、写账正文键名变化、`state_schema_hash` 旧值与新值。
- `git grep -n -w "goal_id" -- pokemon_agent` 的剩余命中只能是 D13、D12 列出的 state 与生命周期账位置；`git grep -n -w "entry_id" -- pokemon_agent` 同理；贴输出。
- 汇报含：核实项分类表；每个检查点的改动文件清单；D15 的处理说明；"需要用户删除"清单（预期为空）。

## 八、停止条件

遇到下列任一情形停下汇报，不要重试、不要绕过：改动超出允许范围；起点不是全绿；要修改冻结数据或 `legacy_requests`；数据集契约测试因改名失败；`datastore` 模型带 `extra="forbid"`；提示词渲染结果有任何字符差异；`state_schema_hash` 变化后别处还需要改动；需要执行被禁止的 git 命令；任何真实模型调用。

## 九、不做

不改 state 与生命周期账里的 `goal_id`、`entry_id`（712b-Ⅱ）；不新增 `run_goal_id`（campaign 层落地时再加）；不改 id 的值格式；不改 `index`/`expand`（713）；不动 prompt 文本；文档同步另案（697b）。

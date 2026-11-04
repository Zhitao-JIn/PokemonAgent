# spec —— 部分展开的记忆树：数据模型、读口、渲染、调用点

> 流程位置：intent.md（待确认）→ **spec.md** → plan → 落码
> 依据：`docs/memory_tree/intent.md`。本文把 intent 落到数据形状、函数契约、渲染格式与文件范围；
> 步骤顺序与派工归 plan。
> 编号：CHANGELOG 846 / 847 / 848 = CP1 / CP2 / CP3（`overlap.py` 核得下一个可用编号为 846）。

---

## 一、总览

三层背景（task / episode / run）统一为：开局读一棵**部分展开的记忆树**，用同一个读口读、同一个片段渲染。

| 项 | 现状 | 目标 |
|---|---|---|
| 读口 | `read_background` / `read_background_with_directory`，`fixed` 与 `progressive` 两条路径 | 一个 `read_prior_siblings`，只有渐进展开一条路径 |
| 过滤 | task 按 `task_goal_id`、episode 按 `episode_goal_id` | 只按父单元身份，不含当前单元 |
| 请求字段 | `task_background` + `task_directory`；`episode_background`；`run_background` | `task_background` / `episode_background` / `run_background` 三个名字保留，类型都改为 `list[MemoryTreeNode]`；删除 `task_directory` |
| prompt | 展开项各渲染成一行；task 另附 JSON 目录 | 一个树块，折叠行 + 展开节点的正文与子节点 |
| 索引行 | 无成败 / 终止类别 / 规模；`child_count` 为 `len(pointers)` | 带 `stamp`；`child_count` 为实际直接子行数 |
| 配置 | `loop.memory_expansion` 取 `fixed` / `progressive` | 删除该开关 |

## 二、数据模型

### 2.1 `MemoryIndexRow` 增加 `stamp`（memory 模块，`schemas/memory/datastore/index_row.py`）

`stamp` 是按 `kind` 区分的联合类型，必填、无默认值，字段全部取自已有记忆的来源章：

| `kind` | stamp 字段 | 取自 |
|---|---|---|
| `task` | `termination`、`steps_used`、`total_acts` | `TaskMemory` 同名字段 |
| `episode` | `termination`、`steps`、`acts_used` | `EpisodeMemory` 同名字段 |
| `run` | `termination`、`episodes`、`succeeded` | `RunMemory` 同名字段 |
| `act` | `step`（act 不入树，只为联合类型完整） | `ActMemory.step` |

- 成败不另存，由 `termination == "goal_done"` 推出（run 行看 `succeeded` / `episodes`）。
- 索引行由 `memory/recall.py::index()` 按已存记忆现算，不改任何已存记忆文件，**无需迁移旧记忆**。
- `child_count` 改为实际直接子行数：run 行 = 该 run 下 episode 条数，episode 行 = 该 episode 下 task 条数，
  task 行与 act 行 = 0（act 不入树）。由 `index()` 对相应存储按 `run_id` / `episode_id` 计数得到；
  不再使用 `len(pointers)`。

### 2.2 `MemoryTreeNode`（`schemas/memory/datastore/memory_tree.py`，新增）

```
MemoryTreeNode
  row:       MemoryIndexRow
  body:      TaskMemory | EpisodeMemory | RunMemory | None   # 展开时填；折叠为 None
  children:  list[MemoryTreeNode]                            # 展开时填；折叠为空
```

约束（写成 `model_validator`）：
- `body is None` ⇒ `children == []`。
- `body` 的类型与 `row.kind` 一致（`task→TaskMemory` 等）；`row.kind == "act"` 的节点不允许出现。
- `body` 里的 `first_frame` / `last_frame` 为 `None`（背景不带图，读口负责去掉）。
- 子节点的 `row.parent_id == 本节点 row.id`，且子节点本身不要求折叠（后续轮次可展开）。

`schemas/memory` 对外出边仍为零：本类型只引用同包类型。

### 2.3 prompt 侧记录（`prompt/records.py`，brain 方言）

新增 `TreeNodeRecord`，字段为 `MemoryTreeNode` 的扁平镜像，不依赖 `schemas`：

```
TreeNodeRecord
  kind: "task" | "episode" | "run"
  id: str                    # 渲染用身份：task_id / episode_id / run_id
  goal: str
  child_count: int
  has_detail: bool
  index: IndexRecord
  stamp: TaskStamp | EpisodeStamp | RunStamp       # 与 2.1 同字段
  body: TaskRecord | EpisodeRecord | RunRecord | None
  children: list[TreeNodeRecord]
```

删除 `TaskDirectoryRecord`。`MemoryParams` 里 `entries` 的 `index` 模式不再被背景使用（见 5.3）。

## 三、读口 `read_prior_siblings`（`harness/memory_reads.py`）

```
read_prior_siblings(
    memory: MemoryToolPort, selector: SelectExpansionPort, scope: dict[str, str], *,
    keep: Callable[[MemoryIndexRow], bool], purpose: str, situation: str = "",
    max_rounds: int, max_expanded: int,
    trace: TraceToolPort | None = None, trace_meta: dict[str, str | int] | None = None,
) -> list[MemoryTreeNode]
```

承诺：返回根节点列表（顺序即 `memory.index(scope)` 的返回顺序，过滤 `keep` 后保持）；
被选中展开的节点有 `body` 与 `children`，其余折叠。

前置条件（assert）：`purpose` 非空；`max_rounds >= 0`；`max_expanded >= 0`。

算法：
1. `rows = memory.index(scope).rows`；`roots = [折叠节点(row) for row in rows if keep(row)]`。
2. 第 `n = 1..max_rounds` 轮（已展开节点数达到 `max_expanded` 时提前结束；每轮传给选择器的 `max_ids` = `max_expanded` 减去已展开数）：
   - `available` = 树中**当前可见**（根，或已展开节点的子节点）、尚未展开、`row.has_detail`、`row.kind != "act"` 的节点；
     先序遍历得到，顺序固定。`available` 为空则结束。
   - 对 `available` 生成 `CatalogEntry`（沿用现有字段：`id / kind / goal / headline / keys / summary`），调选择器。
   - 校验选择：条数 ≤ 剩余额度、无重复、均在 `available` 内、不含已展开 id。违规计一次失败，两次失败结束；
     `MaxRetriesExceeded` / `BudgetExhausted` 的处理、账与现有 `_read_progressive_background` 一致（原样保留）。
   - 选择为空则结束。否则 `memory.expand(ids)`，按 `row.kind` 把 `payload` 转为类型化 `body`（去帧），
     并读取其直接子行（见下）作为 `children`（折叠节点）。
3. 返回 `roots`。

子行的取法：`run → memory.index({"run_id": row.run_id})`；`episode → memory.index({"episode_id": row.episode_id})`；
`task → []`。memory 服务的 `index(scope)` 只返回直接子级，不需再过滤 `kind`（现有 `kind != "act"` 过滤删除）。

后置条件（assert）：节点满足 2.2 的约束；`ids` 全部来自 `available`；根节点均满足 `keep`。

删除：`read_background`、`read_background_with_directory`、`fixed` 路径（含 `descend` 参数）、`_flatten_rows`、
`_child_rows` 的旧实现。`build_situation` 保留。

## 四、三个调用点

| 文件 | scope | keep | 写入 |
|---|---|---|---|
| `harness/task/perceive/retrieve_task_background.py` | `{"episode_id": 本 episode}` | `row.task_id != 当前 task_id` | `task_ctx.background: list[MemoryTreeNode]` |
| `harness/episode/perceive/retrieve_episode_index.py` | `{"run_id": 本 run}` | `row.episode_id != 当前 episode_id` | `ep_ctx.background: list[MemoryTreeNode]` |
| `harness/run/perceive/read_plan_context.py` | `{"campaign_id": …}` | `row.run_id != 当前 run_id`（不变） | `plan_ctx.background: list[MemoryTreeNode]` |

- task：删除 `task_ctx.background_directory`；删除 `memories.sort(total_acts)` 与手工去帧（服务端顺序已是 `total_acts` 升序，去帧在读口内做）。
- episode：删除 `episode_goal_id == goal_id` 过滤与"必须同 goal"的 assert，只保留 `run_id` 一致的断言；删除手工 `EpisodeMemory(**payload, markdown=…)` 转换。
- run：只换读口。
- 读账：episode / run 层原有的读账保留，`refs` 取"被展开的节点 id"（与原来"实际读到的记忆"同义），`query` 文字改为描述新范围；账名（`READ_*`）与 `purpose` 字符串不变。task 层原本没有读账，本次不新增；三层统一新增选择与展开两本旁路账（`READ_SELECTION` / `READ_EXPANSION`）。
- 每个单元开局只读一次的机制（`background_loaded` 等）保持。
- 相应的 `TaskContext` / `EpisodeContext` / `PlanContext` 字段类型随之改变。

## 五、请求与 prompt

### 5.1 请求类型

| 文件 | 变更 |
|---|---|
| `FromHarnessToBrainToolChooseOnceReq` | `task_background: list[MemoryTreeNode]`；删除 `task_directory`；改 docstring |
| `FromHarnessToBrainToolJudgeReq` | `task_background` / `episode_background` / `run_background` 类型改为 `Sequence[MemoryTreeNode]`；改 docstring |
| `FromHarnessToBrainToolDecomposeReq` | `episode_background: list[MemoryTreeNode]` |
| `FromHarnessToBrainToolPlanOnceReq` | `run_background: list[MemoryTreeNode]` |

对应的调用方 `harness/*/plan_*`、`harness/*/review_and_judge`（见第七节文件范围）随之传树。
brain 门面 `direct/brain_tool.py` 沿用现有的"请求 → prompt 参数"转换路径，转换点由执行方先定位，
新增 `MemoryTreeNode → TreeNodeRecord` 的转换；转换在 tool 层，brain 保持零 `pokemon_agent.*` 依赖。

### 5.2 prompt 参数

`decide_action`、`judge_success`、`decompose`、`run_plan` 四个任务的 `params.py`：
`*_background` 字段类型改为 `list[TreeNodeRecord]`；`decide_action` 删除 `task_directory`。

### 5.3 共享片段 `memory_tree` v1（`prompt/tasks/fragments/memory_tree/`）

`compose("memory_tree", MemoryTreeParams(nodes=[...]))` 返回树文字；为空返回空串。四个任务共用，不自写渲染。

折叠行（沿用 `memory_records` 现有标签的顺序与分隔符 `｜`，缩进由深度决定）：

```
task:    - {task_id}｜{goal}｜{成功|未成功}｜{termination|-}｜{steps_used} 键｜{tail}{子项}
episode: - {episode_id}｜{goal}｜{成功|未成功}｜{termination|-}｜{steps} 步｜{acts_used} 键｜{tail}{子项}
run:     - {run_id}｜{run_goal}｜{succeeded}/{episodes} 局成功｜{termination|-}｜{tail}{子项}
```

- `tail`：`{headline}（keys：{a、b}；含：{x、y}）`；`headline` 为空时 `（无正文）`（与现有 `_index_tail` 一致）。
- `{子项}`：折叠且 `child_count > 0` 时追加 `｜子项 {n} 个未展开`；否则不追加。
- 成败文字：task / episode 由 `termination == "goal_done"` 推出；run 行不写成败，写 `succeeded/episodes`。

展开节点：折叠行之后，缩进 `2 × (深度 + 1)` 个空格，依次输出（空项省略，`reason` 为空时不输出"结论"行）：

```
  结论：{reason}
  摘要：{summary}
  可复用做法：
    - …
  关键决策：
    - …
  失败点：
    - …
```

之后列出 `children`，每个子节点缩进深度 +1，按同一规则递归渲染（可能是折叠行，也可能再展开）。

- 同级顺序 = 输入顺序，不重排；相同输入渲染文字逐字节相同。
- 正文含 `reason`（结论说明，由蒸馏时的 LLM 对该单元终局原因的判断，是与 `summary` 不同的视角）、`summary`、
  `reusable_patterns`、`critical_decisions`、`failure_points`；不含 `quality_*`、`tags`、`markdown`。
  `reason` 与 `summary` 同属蒸馏产物，同样只作历史线索，不能证明当前状态；该提醒由各任务沿用的
  `index_hint` 覆盖，不另写。
- 一个节点的"身份"取 `task_id` / `episode_id` / `run_id`，不显示内部 uuid。

### 5.4 各任务的新版本

| 任务 | 新版本 | 变更 |
|---|---|---|
| `decide_action` | v18 | `Block.INDEX` = 固定提示（沿用 `index_hint`）+ 树块；删除 `_task_index` 中目录 JSON 与 `directory` 标签；其余块逐字节与 v17 一致 |
| `judge_success` | v14 | 三处背景（L005 / L006 / L007 标签）内容改为各自的树块；其余与 v13 一致 |
| `decompose` | v16 | `Block.INDEX` 与 `indices` 改用树块 |
| `run_plan` | v11 | `Block.INDEX` 改用树块 |
| 新片段 `memory_tree` | v1 | 见 5.3 |

`registry.json` 的 `active` 在 CP3 切换，不在 CP2 切换。旧版本不在本次删除。
`prompt_layout` 不变（`Block.INDEX` 已存在）。

## 六、配置、reviewer、evals

- 配置：`settings/schema/loop.py` 删除 `memory_expansion` 字段，把 `memory_expansion_max_rounds`、`memory_expansion_max_ids` 改为按层的 `memory_expansion: {task: {max_rounds, max_expanded}, episode: {…}, run: {…}}`（键名实现时可调整，须一层一组、必填、无默认值）；取值（`max_expanded` / `max_rounds`）：task 层 3 / 2，episode 层 4 / 3，run 层 5 / 4。三个调用点各读自己那一层。
  `config.json` 删除 `memory_expansion` 键；`pokemon_agent/build.py:134` 的 `expansion=…` 入参随之删除并向下清理其接收方。
- reviewer：`reviewer/hub/context.py` 的 `_index_line(item)` 改为对 `MemoryTreeNode` 递归输出缩进行（自己的实现，不依赖 prompt 模块）。
- evals：`evals/common/legacy_requests/{decompose,judge}.py`、`evals/dataset/brain_calls/{scope_audit,rubrics}.py`、
  `evals/dataset/brain_annotations/evidence.py` 里对 `*_background` 的读取要跟着类型改动，保证导入与单测通过。
  旧格式的冻结数据集**不迁移**；仅审计旧数据的测试按既有约定 skip（原因前缀 `D33:`），数据待新框架完成后重新生成。
- 文档：`docs/mcp/memory-*`（索引行契约）、`docs/spec/` 中描述背景读取的段落、`docs/brain_scope/{intent,spec}.md`
  相应表格行与细则同步为最终版，不留修订历史。

## 七、检查点与文件范围

文件范围为预估；派工时以逐项核实后的允许清单为准（`overlap.py` 先检查）。

### CP1（846）—— memory 侧：索引行 `stamp`、实际 `child_count`、`MemoryTreeNode`

- `pokemon_agent/schemas/memory/datastore/index_row.py`、`memory_tree.py`（新）、`schemas/memory/__init__.py`
- `pokemon_agent/memory/recall.py`
- `pokemon_agent/mcpclient/memory_local.py`（若索引行经此转换）
- `tests/memory/` 下对应索引测试、`tests/_harness_fixtures/memory.py`
- 不改调用方；本检查点内读口与 prompt 保持原状，全量相关测试通过。

### CP2（847）—— prompt 侧：`TreeNodeRecord`、`memory_tree` v1、四个任务新版本（未激活）

- `pokemon_agent/prompt/records.py`
- `pokemon_agent/prompt/tasks/fragments/memory_tree/`（新：`v1/prompt.md`、`assemble.py`、`meta.json`、`params.py`）
- `pokemon_agent/prompt/tasks/{decide_action,judge_success,decompose,run_plan}/` 各自新版本目录与 `params.py`
- `tests/prompt/` 下渲染测试（含逐字节确定性、折叠 / 展开 / 子节点、空树）、`tests/prompt/unit_fixtures.py`
- `registry.json` 不改（新版本未激活）；harness 不改。

### CP3（848）—— 接线：读口、调用点、请求类型、转换、激活、配置清理

- `pokemon_agent/harness/memory_reads.py`
- `pokemon_agent/harness/{task,episode,run}/perceive/…`、`harness/task/task_state.py`、`harness/episode/episode_state.py`、`harness/run/run_state.py`
- `pokemon_agent/harness/{task/plan_task,task/review_and_judge,episode/plan_episode,episode/review_and_judge,run/plan_run,run/review_and_judge}/…`
- `pokemon_agent/schemas/harness/communication/FromHarnessToBrainTool{ChooseOnce,Judge,Decompose,PlanOnce}Req.py`
- `pokemon_agent/direct/brain_tool.py`（转换）
- `pokemon_agent/prompt/registry.json`（切 `decide_action` v18 / `judge_success` v14 / `decompose` v16 / `run_plan` v11 / `memory_tree` v1）
- `pokemon_agent/settings/schema/loop.py`、`config.json`、`pokemon_agent/build.py`
- `pokemon_agent/reviewer/hub/context.py`
- `evals/` 中第六节列出的文件
- 测试：`tests/harness/memory_reads/*`、`tests/harness/{episode,run,task,review}/…`、`tests/settings/*`、
  `tests/prompt/*`、`tests/integration/test_brain_scope_consistency.py`、`tests/reviewer/test_memory_view.py`、
  `tests/direct/prompts/test_decide_action_prompt.py`、`tests/evals/test_brain_call_dataset.py`
- 文档同步（第六节）。

`state_schema_hash` 因 `TaskContext` 等字段变化会改变：按既有约定更新对应常量，不为旧值保留分支。

## 八、契约（assert）

- `read_prior_siblings`：前置、后置见第三节。
- `MemoryTreeNode` 约束写成 `model_validator`（属于数据校验，不是 assert）。
- 渲染片段入口 assert 节点 `kind != "act"`、折叠节点无 `children`。
- 三个调用点出口 assert：所有根节点 `row` 不是当前单元；task 层根节点 `row.episode_id == 本 episode`，episode 层 `row.run_id == 本 run`。

## 九、测试（用法示范式）

CP1：
- `index()` 对 run / episode / task 各返回正确的 `stamp` 与实际 `child_count`；缺字段的旧式行构造失败（必填）。

CP2：
- 空树、仅折叠、展开一个、展开节点带折叠子节点、子节点再展开（深度 2）：五种输入的渲染文字逐字节固定。
- 同样的树渲染两次文字相同。
- 折叠行含成败 / 终止类别 / 规模 / headline；`child_count > 0` 的折叠节点带"子项 n 个未展开"。
- 四个任务新版本渲染出的 prompt：除 `Block.INDEX` 外与旧版逐字节一致。

CP3：
- task：同一 episode 内 task A 失败、B 目标与 id 均不同——B 的请求含 A；不含 B；不含其他 episode 的 task。
- 目标相同的重试仍被纳入。
- episode：同一 run 内两个目标不同的 episode——乙含甲；不含乙；不含其他 run。
- run：现有范围行为不变。
- 渐进展开：选择器选父节点 → 下一轮可选其子节点；父未展开时子不可选；`max_rounds=0` 或 `max_expanded=0` 全折叠；展开总数不超过 `max_expanded`；选择失败两次结束；选择器调用的账保持。
- 无选择器调用：根为空时不调用选择器。
- 配置：加载含 `memory_expansion` 键的配置应响亮失败（严格 schema）。
- 回放：用 `v13_run2` 的 trace 数据，task2 第 1 步的请求含 task1 的折叠行（"未成功""12 键""预算耗尽"）。
- 清理：仓库内不再出现 `read_background`、`read_background_with_directory`、`task_directory`、`TaskDirectoryRecord`、`fixed` 展开分支。

## 十、风险与待定

- **选择器调用量**：由原来 task 层 `fixed` 一次选择（至多 `max_rounds` 轮、展开 `max_expanded` 个），变为逐层可展开；每轮 `available` 规模可能比以前大。需要在真实数据上实测调用数与耗时。
- **缓存**：树只在单元开局读取一次，单元内不变；但不同 task 的树内容不同，task 边界处 `Block.INDEX` 必然变化，属原有行为。
- **`child_count` 计数成本**：`index()` 每个 run / episode 行多一次按父键的计数；数据量小，若成为瓶颈再另议。
- **折叠行与选择器目录的字段重复**：选择器用 `CatalogEntry`（含 `summary`），折叠行不含 `summary`——两者有意不同：选择器需要更多信息来选，prompt 折叠行保持短。
- **episode 层放宽**对 mid 样本无可见变化，只影响多 episode 的长期任务。
- **真实模型对照**：在商店起点对比放宽前后 choose 是否仍反复对同一人按 `a`，需要真实调用，按每 20 元确认一次的约定先问用户；不属于任何检查点的验收。

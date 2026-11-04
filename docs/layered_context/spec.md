# spec —— 分层静态检索与动态上下文增量归并

> 流程位置：intent.md（已确认）→ **spec.md** → plan → 落码
> 依据：`docs/layered_context/intent.md`。本文把 intent 落到数据形状、单元契约、trace 账与验收映射；步骤顺序与派工归 plan。
> 基线：以 `main`（11c499f）的代码为准——主工作区所在分支 `codex/mid-baseline-20261102` 落后于 main。
> 编号：CHANGELOG 850 / 851 / 852 / 853 = CP1 / CP2 / CP3 / CP4（`overlap.py --main main` 核得下一个可用编号为 850）。

---

## 一、现状核对

读 main 代码，各层 perceive 每圈实际在做什么（核对 intent 第二节）：

| 层 | 动态工作集 | 静态背景 | 静态知识 |
|---|---|---|---|
| task | 每圈 `read_task_working_set`：`index`+`expand` 本 task 全部 ActMemory | **已经一次**：`read_task_background` 以 `task_ctx.background_loaded` 守卫（memory_tree 848） | 无自己的检索；`TaskInput.knowledge` 由 episode 整份交下，task 内只读 |
| episode | 每圈 `read_episode_working_set`：`index`+`expand` 本局全部 TaskMemory | **每圈** `read_episode_background` → `read_prior_siblings`（有候选即调 selector） | `retrieve_knowledge_semantic_memory`：首圈、场景变化、上次检索后有 task 失败，三种情况重查 |
| run | 每圈 `read_plan_context`：`index`+`expand` 本 run 全部 EpisodeMemory | **每圈** `read_prior_siblings`（selector） | **每圈** `retrieve_run_knowledge` |

与 intent 的两处差异，在此定案：

1. task 背景已经只读一次。本 spec 不改它的行为，只把它纳入计数验收。
2. episode 知识不是每圈检索，而是三触发重查；intent 第四节 Episode-4 要求"scene 变化或 task 失败不自动重查"，因此取消三触发（D6）。

## 二、与既有设计的关系

- **修订 713b D11**（`docs/memory_read_unify/spec_713b.md`）：当时为避免 state 与库里各存一份同一条记录，删除了 `EpisodeOutput.memory` / `TaskOutput.memory`。本任务要求子层结果增量传给父层，因此恢复这两个字段，并且让它**正常序列化、进 trace**（4.2）：trace 记录的是实际流过的东西，不隐藏结算里携带的内容；记忆库仍是持久化的唯一来源。`tests/harness/memory_reads/test_output_serialization.py` 断言的是旧口径（`model_dump()` 不含 memory），随本任务改成"含 memory"（CP1 允许清单）。
- **不动 memory_tree（846–848）的读口**：`read_prior_siblings`、`MemoryTreeNode`、`loop.memory_expansion.{run,episode,task}` 限额原样。本任务只改"何时调用它"。
- 取代 `docs/brain_scope/intent.md`、`docs/memory_tree/spec.md` 中"每圈装配"的口径；这两份文档不改，以本 spec 为准。

## 三、定案（对 intent 第七节待定项逐条）

| 编号 | 决定 |
|---|---|
| D1 | **生命周期字段**：三层载体字段名与写法同构（4.1），各有三个布尔 `knowledge_loaded` / `background_loaded` / `working_loaded`（task 的 `background_loaded` 已有）。载体生命周期内只会由 False 变 True 一次，首次装载成功后立即置位，不重置。载体生命周期 = 一个 `TaskState` / `EpisodeRunState` / `RunState`。 |
| D2 | **selector**：沿用 `read_prior_siblings` 的"多轮选择、每个节点至多展开一次"，不改它。"一次"指**每个作用域只调用一次该读口**，不是只许一轮选择。 |
| D3 | **交界契约**：`TaskOutput.memory: TaskMemory \| None`、`EpisodeOutput.memory: EpisodeMemory \| None`（4.2）。ActMemory 不跨图，在 task 内由 store 单元直接并入。 |
| D4 | **knowledge 的 query 与元数据**：沿用 `build_knowledge_query(obs, goal)`，task 层传 task goal；不新增检索 metadata、不改知识库 schema。"适用地图"由知识正文自带，来源由 trace `refs`（命中记录的 `source`）保留。 |
| D5 | **失败/重开 task**：静态 task 上下文随 `TaskState` 生命周期。失败后重开的 task 是新的 `task_id`、新的 `TaskState`，自然重新装载；同一 `TaskState` 内不重置，也不因 map_id 变化重查。 |
| D6 | **episode 知识**：只在首圈查一次；删除"场景变化""上次检索后有 task 失败"两个触发及其字段（`knowledge_scene`、`knowledge_at_tasks`、`_needs_refresh`）。本版不引入其它刷新条件。 |
| D7 | **trace**：新增一个账名 `absorb_working_set`；既有账名与 `meta.source` 不删不改。 |
| D8 | **结果里没有记忆的情形**（异常收场、空章、`memorize` 报 `existing`）：父层按 id 补读一条（4.3），不静默丢。 |
| D9 | **task prompt 的知识**：task 自检索结果在前、episode 交下的在后，全文逐字去重后合并为同一个 `knowledge` 字符串；prompt 文本与版本不动。 |

## 四、数据契约

### 4.1 生命周期字段（三层同构）

三层上下文载体（`TaskContext` / `EpisodeContext` / `PlanContext`）字段名与写法完全一致：

| 字段 | 含义 |
|---|---|
| `knowledge: list[str]`、`knowledge_loaded: bool` | 静态知识（默认空 / False） |
| `background: list[MemoryTreeNode]`、`background_loaded: bool` | 静态背景树 |
| `working_set: list[<本层下一级记忆>]`、`working_loaded: bool` | 动态工作集（task=ActMemory、episode=TaskMemory、run=EpisodeMemory） |

- 变更：`EpisodeContext.knowledge_semantic_memory` 改名 `knowledge`（类型 `list[str]`，默认空，去掉 None 哨兵）；`PlanContext.working_set` 改为默认空，`PlanContext()` 可直接空构造；`TaskContext` 新增 `knowledge`、`knowledge_loaded`、`working_loaded`（`background_loaded` 已有）。
- **CP1** 只加新增字段与新增布尔；**CP3** 再做 episode 的改名并删 `knowledge_scene`、`knowledge_at_tasks`。
- 三层 `perceive` 的装载单元写法一致：`if ctx.<x>_loaded: return {}` → 装载一次 → 置 `<x>_loaded=True`；顺序一致：`absorb → sense → working → background → knowledge`。run 的 `plan_ctx` 为 None 时，装载单元用 `PlanContext()` 起手，不再靠"plan_ctx 是否存在"判断是否已装载。
- `current_knowledge(state)` 在 CP3 改为直接返回 `list(state.ep_ctx.knowledge)`。

### 4.2 结算携带记忆

```
TaskOutput.memory:    TaskMemory | None    = None
EpisodeOutput.memory: EpisodeMemory | None = None
```

- 不设 `exclude`：`model_dump()`、trace、检查点都带它。`TASK_END` / `EPISODE_END` 的渲染在原有字段之外增加 `memory`，复用 `WRITE_TASK_MEMORY` / `WRITE_EPISODE_MEMORY` 现有的记忆渲染方式（同一个 `_body` 与同一份 drop 集，代表帧不进正文，真源仍在记忆库），不另造形状；`memory` 为 None 时省略该键。`direct/trace/content.py` 的 `TaskEndContent` / `EpisodeEndContent` 同步加可选 `memory`（解析模型是 `extra="forbid"`）。
- 这条路径同时消除了"状态在节点边界 dump/validate 往返后字段丢失"的风险。
- 写入方：
  - `TaskState.memory: TaskMemory | None = None`（新增，task_done 写）。`summarize_task` 返回 `{"reason", "memory"}`；`memorize` 返回里 `existing` 非空时 `memory` 返回 `None`；`close_task` 用 `memory=state.memory` 装 `TaskOutput`。
  - `EpisodeRunState.memory: EpisodeMemory | None = None`；`summarize_episode` 返回 `{"reason", "memory"}`（同样处理 `existing`）；`close_episode` 同。
  - `leave_chapter`、各 fallback、`settle_task_error`、`settle_episode_error`、`error_summary`、`task_entry._settle_task_error` 的结算保持 `memory=None`，由 4.3 补读。
- 携带的对象就是刚写进库的那一个对象；读回路径（`TaskMemory.model_validate(payload)`、`EpisodeMemory(**payload, markdown=content)`）必须与它逐字段相等（验收 T-EQ）。
- `schemas/harness/domain` 需要引用 `schemas/memory` 的类型；若出现循环 import，停下汇报，不用字符串类型绕开。

### 4.3 父层吸收规则

新模块 `pokemon_agent/harness/working_set.py`：

```
merge_memory(current: Sequence[M], incoming: M, *, key: Callable[[M], Hashable],
             order: Callable[[M], Any] | None = None) -> list[M]
```

- 断言 `key(incoming)` 不在 `current` 中（重复吸收是 bug，不静默跳过）。
- 追加后若给了 `order`，按它稳定排序（并列保持到达序）。键与排序：

| 类型 | key | order |
|---|---|---|
| ActMemory | `(task_id, step)` | `step` |
| TaskMemory | `task_id` | `total_acts` |
| EpisodeMemory | `episode_id` | 无（到达序 = 派发序） |

  此排序与记忆服务 `index()` 的行序一致（`memory/recall.py` 各 kind 的 `order`）。

`memory_reads.py` 新增：

```
read_child_memory(memory, scope, *, match: Callable[[MemoryIndexRow], bool]) -> FromHarnessToMemoryToolRecallItem | None
```

`memory.index(scope)` 取行，`match` 过滤后至多一行（多于一行 assert），`memory.expand([row.id])`；无匹配返回 `None`。不做其它读。

**吸收**（episode 的 `absorb_task`、run 的 `absorb_episode`）：

1. `out.memory is not None` → 来源 `carried`，直接用。
2. 否则 → 来源 `store_catchup`，用 `read_child_memory` 补读：task 用 scope `{"episode_id": …}`、`match = row.task_id == out.task_id`；episode 用 scope `{"run_id": …}`、`match = row.episode_id == out.episode_id`。读不到则无增量。
3. 并入父层 `working_set`（`merge_memory`），并记一条 `absorb_working_set`：`query = "absorb origin=<carried|store_catchup>"`，`refs` 为并入的那一条 id（task 用 `"(episode_id, task_id)"`，episode 用 `episode_id`；无增量为空列表）。

前置条件：对应载体 `working_loaded` 为 True（只有首圈 `pending_*` 为 `None`，首圈不吸收）。

`guarded(...)` 的 `absorb` 钩子会先于 `perceive` 调同一个吸收函数；吸收函数清掉 `pending_*`，紧随其后的 perceive 内同名单元是空操作。这条既有性质不变，是吸收幂等的依据。

### 4.4 trace

- 新增 `TraceKind.ABSORB_WORKING_SET = "absorb_working_set"`，渲染复用 `render.retrieve_node`（`{query, refs}`）。登记点与 `READ_*` 一致：`schemas/harness/domain/trace_kind.py`、`direct/trace/__init__.py` 渲染表、`trace/langfuse_support.py` 的 retriever 类型集合。`direct/trace/parse.py` 现状只登记了 `READ_RUN_MEMORY`，新账**不登记**。
- `meta.source` 值域新增：`retrieve_task_knowledge`（`READ_KNOWLEDGE`）、`absorb_task`、`run.absorb_episode`（`ABSORB_WORKING_SET`）。`tests/_harness_fixtures/node_io.py` 的 `*_SOURCES`、`NODE_FINGERPRINTS`、`CELL_SOURCES` 同步。
- task 层 ActMemory 的并入不另记账：`write_act_memory` 与并入发生在同一单元同一次调用内。
- 既有读账全部保留，含义收窄为"首次装载"：`read_act_memory` / `read_task_memory` / `read_episode_memory` / `read_run_memory` / `read_knowledge` / `read_selection` / `read_expansion` / `select_expansion_call` 在每个载体生命周期内不再重复出现。

## 五、逐层契约

### 5.1 task（`harness/task/`）

perceive 单元序（`perceive/__init__.py`）：
`sense → detect_stall → store_step_episode_memory → close_step → read_task_working_set → read_task_background → retrieve_task_knowledge → get_action_space`。

- `store_step_episode_memory`：落库成功后把 `entry` 并入 `task_ctx.working_set`（`merge_memory`，键 `(task_id, step)`、按 `step` 排序），返回 `{"task_ctx": …}`；上一圈没按键时仍返回空增量。
- `read_task_working_set`（`retrieve_act_memories.py`）：`working_loaded` 为 True 即返回空；否则 `read_working_set(memory, {"task_id": …})` 装载一次并置位，记原有 `READ_ACT_MEMORY` 账。
- `read_task_background`：不改。
- `retrieve_task_knowledge`（新文件 `perceive/retrieve_task_knowledge.py`）：`knowledge_loaded` 为 True 即返回空；否则用 `build_knowledge_query(task_ctx.observation, state.goal.goal)` 调 `memory.recall(limit=config.memory.recall_limit)`，取 `kind == "knowledge"`，写 `task_ctx.knowledge`（正文列表）并置位；记 `READ_KNOWLEDGE` 账（`source="retrieve_task_knowledge"`，`refs` 为各命中记录的 `source`）。前置条件：`task_ctx.observation` 非空（排在 `close_step` 之后，首圈新帧此时已转正）。
- 消费方 `plan_task`、task 层 `review_and_judge`：`knowledge="\n\n".join(task_prompt_knowledge(state))`。`task_prompt_knowledge`（`task_state.py`）= `task_ctx.knowledge`，后接 `state.knowledge` 中不在前者里的条目（全文逐字比较、保序）。
- `task_entry._settle_task_error` 用 `read_task_acts` 现读，不变。

### 5.2 episode（`harness/episode/`）

perceive 单元序不变：`absorb_task → sense → read_episode_working_set → read_episode_background → retrieve_knowledge_semantic_memory → merge_retrieval`。

- `absorb_task`：除原有的键数 / 失败连击 / `task_outputs` 外，按 4.3 把该 task 的 TaskMemory 并入 `ep_ctx.working_set` 并记账（`source="absorb_task"`，步号 `state.step + 1`）。
- `read_episode_working_set`：`working_loaded` 守卫，首圈装载一次。
- `read_episode_background`：`background_loaded` 守卫，首圈调一次 `read_prior_siblings`，记原有的 `READ_EPISODE_MEMORY`、`READ_SELECTION`、`READ_EXPANSION`、`SELECT_EXPANSION_CALL`；后续圈不调、不记。
- `retrieve_knowledge_semantic_memory`：`knowledge_loaded` 守卫，首圈查一次，写 `ep_ctx.knowledge`；删 `_needs_refresh`。
- `dispatch_task` 照旧把 `current_knowledge(state)` 放进 `TaskInput.knowledge`。

### 5.3 run（`harness/run/`）

perceive 单元序：`absorb_episode → sense → read_run_working_set → read_run_background → retrieve_run_knowledge`。

- `absorb_episode`：除原有计数外，按 4.3 把该局的 EpisodeMemory 并入 `plan_ctx.working_set` 并记账（`source="run.absorb_episode"`）。此时 `plan_ctx` 必已存在且 `working_loaded` 为 True，断言之。
- `read_plan_context.py` 拆成与另两层同构的两个单元 `read_run_working_set`、`read_run_background`（同文件，`perceive` 顺序登记；`meta.source` 仍为 `run.perceive`）：各自按 `working_loaded` / `background_loaded` 守卫，`plan_ctx` 为 None 时以 `PlanContext()` 起手，装载一次（`read_working_set` / `read_prior_siblings`）后置位，记原有两本读账。
- `retrieve_run_knowledge`：`plan_ctx.knowledge_loaded` 守卫，首圈查一次，写 `plan_ctx.knowledge`。
- `summarize_run`、`leave_chapter` 等收尾读取不变。

## 六、知识库现状（2026-11-04 核对；不在本任务范围内）

`memory/knowledge_memory/` 里只有 `map_connections.md` 提到常青市（地图 1）：南面出口通向 1 号道路（地图 12），再向南是真新镇（地图 0）。**没有任何一条记录写明常青市宝可梦中心的位置或入口。** `pokemon_center.md` 与 `pokemon_center_and_shop.md` 不含"常青"。

因此即使 task 层 query 精确，现有知识库也召回不到"常青市中心在哪"这条事实——这是数据缺口，不是检索问题。补这条知识是人维护的知识数据，不在本任务的允许清单内；本任务验收的是"机制"（task 目标进 query、命中记录进 choose prompt），用合成知识记录测（T-KNOW）。M05 真实模型对照之前，需要用户先补该条知识，否则对照里 task9 的改善无从谈起。

## 七、不变量

- **I1 观测优先**：静态知识、背景、工作集都不写 `observation` / `ram` / `place`，也不覆盖它们。
- **I2 计数上界**（每个载体生命周期内）：每个 `meta.source` 的 `READ_KNOWLEDGE` ≤ 1；`SELECT_EXPANSION_CALL`、`READ_SELECTION` 的轮数 ≤ `loop.memory_expansion.<层>.max_rounds`；各层 `READ_*_MEMORY`（工作集与背景）≤ 1（首次装载）。
- **I3 单一来源**：正常路径下，父层 `working_set` 的内容 = 同一作用域对记忆服务做一次 `index+expand` 的结果（相等、同序，并列项按到达序）。
- **I4 不重不漏**：每个已结算的 task / episode 恰好并入父层一次；重复并入断言失败。
- **I5 静态与动态分账**：动态失败经验不进 knowledge；task 的 `knowledge` 只来自 `recall`，不来自 `working_set`。

## 八、验收映射（intent 第七节）

| intent 验收项 | 本 spec 的测试 |
|---|---|
| task9 的 task-scoped query 命中含来源的知识并进 choose prompt | **T-KNOW**：合成知识记录（带 `source`、含地图连接正文），用 task goal + 一帧观测跑 `retrieve_task_knowledge`，断言 query 含 task goal 与 `map:<id>`、`task_ctx.knowledge` 含该记录、`plan_task` 请求的 `knowledge` 中该记录排在 episode 知识之前且不重复 |
| 背景只在各 scope 首次装配 | **T-ONCE**：三层各跑 ≥ 3 圈，计 `selector` / `index` / `expand` / `recall` 调用数，断言守卫生效；task 层复核 `read_task_background` 不变 |
| 新记录增量进入父层、不漏不重 | **T-EQ**：用真实 `MemoryCapability`（临时目录）写 act / task / episode，携带对象与 `read_working_set` 读回对象逐字段相等、同序；**T-CARRY**：多 task 的 episode 图回归（含失败 task、场景变化），正常路径吸收来源全为 `carried`，结束时 `ep_ctx.working_set` 与库内读回一致；**T-CATCHUP**：`memory=None` 的异常结算走 `store_catchup` 并入且仅一次；**T-DUP**：重复吸收断言失败 |
| trace 可证明各层次数；工作集不再每圈全量 index+expand | **T-TRACE**：`scripts/context_read_audit.py` 对测试产出的 trace 输出每层每作用域计数，越界退出码非零；`tests/_harness_fixtures/node_io.py` 契约通过 |
| 离线/合成回归，再 M05 单变量对照 | T-CARRY 为离线合成回归；M05 真实模型对照不在本 spec 内，CP4 合入后另案，须先向用户确认费用，且以第六节知识补齐为前提 |

## 九、清理

CP3 后 `git grep` 不再出现：`knowledge_scene`、`knowledge_at_tasks`、`_needs_refresh`、`knowledge_semantic_memory`（已改名 `knowledge`）。CP2 后 `read_task_working_set` 不再每圈 `index+expand`。

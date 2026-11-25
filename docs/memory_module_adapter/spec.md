# spec —— Pokemon_Agent 适配独立记忆模块

> 流程位置：intent → **spec** → plan → 落码
> 状态：v11（2026-11-25 14:20；用户改判：`evals/memory_store_recall/` 只删动态记忆部分，知识召回评测与数据集保留；929 前先做 M1）
> v10 说明：（2026-11-25；P12 按分支 `02a089d` 核实改为精确清单，并记入用户裁决：`pointers` 一并删除；trace 种类保留以读历史记录；评测旧请求契约自带冻结副本）
> v9 说明：（2026-11-25；按 927–928 实际落地补记：子层输出携带总结与 act、删除 `store_catchup`、背景类型改为 `RetrievedNote` 并传到 brain 信封与提示词参数、三层共用写入辅助 `harness/memory_writes.py`、`assert_mcp_server_ready` 的 `require_ready` 参数；见 P6.4、P9、P14、P15 D13–D16）
> v8 说明：（2026-11-24；在 v7 基础上补入三层兜底路径对存储的确定性读取（`task_entry.py` 异常结算、`task_done/fallback.py`、`episode_done/fallback.py`、`summarize_run/fallback.py`），改用进程内状态，见 P6、P14、P15 D12）
> v7 说明：（2026-11-24；在 v6 基础上：接入层归位到现有 tool 层（端口在 `direct/interface`、信封在 `schemas/harness/communication`、门面与转换在 `mcpclient/memlab_*`），只经 MCP 接入 memlab（删除 REST 与进程内实现），评测每个样本起一个 memlab MCP 服务进程，三层背景读取同构，删除 run 存在性检查。修订 P1、P2、P3、P4、P5、P6、P9、P10、P11、P12、P13，新增 P15）
> 依据：`docs/memory_module_adapter/intent.md`（即 memlab intent v4）、memlab `docs/spec.md` v3（契约版本 3；下文以 M 条款号引用；memlab 仓库位于 `D:\Users\GummiGu\PycharmProjects\memlab`，接口细节见其 `API.md`）。
> 编号：PC1 = 926、PC2 = 927、PC3 = 928、PC4 = 929、PC5 = 930。
> 代码事实依据：2026-11-24 对 Pokemon_Agent 主线（b9d7caf）的只读核对。仍标"〔未核实〕"的由执行方在对应检查点核实。

---

## P0 原则

- **Pokemon 适配模块**：模块契约不因 Pokemon 修改；领域语义只出现在 Pokemon 侧的门面、转换与领域配置里。
- **接入沿用现有 tool 层**：harness 只认端口；端口的实现是 `mcpclient/` 下的 MCP 门面；数据结构转换在门面内完成。不另起平行的适配包。
- **只经 MCP**：Pokemon 不 import memlab；装配点只递服务地址与凭据环境变量名。
- **不设行为对等**：读取策略与提示词渲染重新设计，评测重新设计后再切换；旧实现打 git tag 封存，不留回退分支。
- **总结器留在 Pokemon**：task、episode、run 的总结仍由 Pokemon 生成，以单元总结提交给模块。
- **Memory 对象保留**：`ActMemory`、`TaskMemory`、`EpisodeMemory`、`RunMemory` 仍是 Pokemon 进程内与 brain 之间的数据形状；变化的只是存取。
- **Pokemon 自己的 trace 不变**：选择日志由 Pokemon 落 trace。
- **分支长期不合入主线**：合入须待评测重设计完成并经用户确认。

## P1 映射总表

| 现有对象 | 写入点（现状） | 适配后 | memlab 操作 |
|---|---|---|---|
| ActMemory | `harness/task/perceive/store_step_episode_memory.py` 经 `memorize` | transcript 事件（供 dream 使用）；当前 task 的 act 在进程内随 task 输出上抛 | `events_ingest` |
| TaskMemory | `harness/task/task_done/`（`summarize_task.py`、`mechanical.py`、`fallback.py`） | 单元总结（按作用域提交，存放位置由 memlab 决定） | `units_note` |
| EpisodeMemory | `harness/episode/episode_done/`（`summarize_episode.py`、`fallback.py`、`leave_chapter.py`） | 同上 | 同上 |
| RunMemory | `harness/run/store_run_memory/` | 同上 | 同上 |
| 机械字段（termination、步数、成败等） | 各 Memory 对象内 | 单元总结的 `stamp` | 同上 |
| 背景记忆 | `read_prior_siblings`（三层） | 检索 agent | `agent_retrieve` |
| 静态知识 | `memory/knowledge_memory/` + Meilisearch，经 `MemoryToolPort.recall` | **不变** | — |
| 评测样本记忆 | `evals/common/shared_memory.py` 经 `/eval/spaces` | 每个样本起一个 memlab MCP 服务进程 | `memlab serve` |
| run 存在性检查 | `harness/run/run_entry.py` 经 `run_exists` | **删除** | — |

## P2 领域配置

- memlab 的领域配置写在 memlab 服务配置文件的 `domain` 下，只有三项（M11）：

```yaml
domain:
  purpose: "在宝可梦游戏的多次尝试中，记住屏幕上读不到的目标、计划、验证过的规则与陷阱。"
  levels: [campaign, run, episode, task]
  index_depth: 2
```

- Pokemon 在仓库根放一份 memlab 服务配置 `memlab_service.yaml`（含 `server`、`data_root`、`domain`、`search`、`llm`），供启动 memlab 使用；评测按它生成每个样本的临时配置（覆盖 `data_root`、`server.port`，`search.enabled=false`）。Pokemon 运行时不把领域配置传给模块。
- 戳块键是 Pokemon 门面内的常量：task 用 `termination, summary_source, steps_used, total_acts`；episode 用 `termination, summary_source, steps, acts_used`；run 用 `termination, summary_source, episodes, succeeded, acts_used`。值须单行。

## P3 事件转换（ActMemory → Event）

- 转换函数 `act_to_event(act, campaign_id) -> dict` 与 `event_to_act(event) -> ActMemory`，放在 `pokemon_agent/mcpclient/memlab_events.py`，只被 memlab 门面使用。
- ActMemory 是原始事实：`direct/brain_tool.py::reflect` 机械组装，不调用模型。
- 信封：`{schema_version: "3", id, scope, seq, kind, text, payload, occurred_at}`。
  - `scope = "campaign/<campaign_id>/run/<run_id>/episode/<episode_id>/task/<task_id>"`。
  - `id = "act:<run_id>:<episode_id>:<step>"`；`seq = step`；`kind = "act"`（Pokemon 约定，memlab 不校验种类）。
  - `text`：紧凑可读文本——动作、地点（map_id、x、y）、朝向、场景、对话文本、选项、变化列表、before/after 的 RAM 关键差异；不放 `screen` 全文与帧图。
  - `payload`：ActMemory 的 `model_dump()` 去掉 `before_frame`、`after_frame`；原图在 Pokemon 本地 trace 的 `WRITE_ACT_MEMORY` 条目里。〔未核实：是否有路径读取过往 ActMemory 帧图；926 核实〕
  - `occurred_at`：写入时刻（ISO 8601）。

## P4 单元总结的渲染与解析

- 转换函数对 `render_unit_note(memory) -> (description, stamp, body)` 与 `parse_unit_note(text, scope) -> Memory 对象`，三层各一对，放在 `pokemon_agent/mcpclient/memlab_notes.py`，只被 memlab 门面使用。
- `parse_unit_note` 读的是 `agent_retrieve` 返回的 `notes[].text`：按 API.md 的笔记文本格式跳过第一行描述行（`<!-- description: … -->`）与戳块，再解析正文；层级标识由 `scope` 与戳块还原。
- **往返无损**：把 `render_unit_note` 的结果按 memlab 的格式拼成笔记文本，再经 `parse_unit_note` 还原，与原对象去掉图片字段与 `pointers` 后逐字段相等（契约测试）。
- 正文结构（固定顺序，空节也写节标题）：一级标题 = `index.headline`（空则用目标文本）；`## 目标`、`## 结论说明`、`## 总结`、`## 可复用模式`、`## 关键决策`、`## 失败点`、`## 质量`、`## 适用场景`、`## 标签`、`## 检索键`、`## 正文`。列表一项一行。无法由作用域与戳块还原的字段（如 `episode_goal_id`、`task_goal_id`、`run_goal`）写在 `## 目标` 的固定行里。首帧、末帧图片不进笔记。
- **描述**（必填，≤100 字，超出由 memlab 截断）：`index.headline` → 目标文本 → `summary` 首句。
- 无证据引用；`pointers` 不存储。

## P5 写入路径

| 时机 | 节点 | 调用 |
|---|---|---|
| 每一键之后 | `harness/task/perceive/store_step_episode_memory.py` | `memlab.ingest(acts=[act])`；task 工作集的本地并入不变 |
| task 结束 | `harness/task/task_done/summarize_task.py`、`mechanical.py`、`fallback.py` | `memlab.units_note(memory)` |
| episode 结束 | `harness/episode/episode_done/summarize_episode.py`、`fallback.py`、`leave_chapter.py` | 同上 |
| run 结束 | `harness/run/store_run_memory/__init__.py` | 同上 |

- 同一单元再次提交即整篇替换。
- memlab 不可达或返回错误：本地 trace 照常写；写入失败计入 trace，在单元结束时重试一次，仍失败则该 run 标记"记忆缺口"，不中断游戏。
- 现有 `memorize` 对 (run_id, episode_id) 的 step 单调前置校验移到门面内。
- **删除 run 存在性检查**（P15）：`harness/run/run_entry.py` 不再在开跑前查询记忆库。

## P6 读取路径

Pokemon 不再有确定性读取存储：本局内的子层记忆由子层输出在进程内上抛；背景记忆全部交给 memlab 的检索 agent。

| 现状节点 | 适配后 |
|---|---|
| `harness/task/perceive/retrieve_act_memories.py` | 不读模块：当前 task 的 act 在进程内随 task 输出上抛 |
| `harness/episode/perceive/retrieve_task_memories.py`、`episode_done/leave_chapter.py` | 不读模块：用本 episode 内各 task 的输出 |
| `harness/run/perceive/read_plan_context.py::read_run_working_set` | 不读模块：用本 run 内各 episode 的输出 |
| `absorb_task.py`、`absorb_episode.py` | 不读模块：直接用子层输出 |
| `harness/task/task_entry.py::_settle_task_error`（经 `task_done/fallback.py::read_task_acts`） | 不读模块：用异常前最后一次快照 `latest_state.task_ctx.working_set` |
| `harness/task/task_done/fallback.py`（`read_task_acts`、`write_fallback_task_memory`） | 不读模块：act 由调用方从进程内状态传入 |
| `harness/episode/episode_done/fallback.py` | 不读模块：用本 episode 状态里已收到的各 task 输出 |
| `harness/run/summarize_run/fallback.py` | 不读模块：用本 run 状态里已收到的各 episode 输出 |
| 三层背景读取 | `memlab.retrieve(...)`，见下 |
| 知识检索 | 不变 |

### P6.1 三层背景读取（同构）

| 层 | 文件 | 函数 | 允许范围 | 排除 |
|---|---|---|---|---|
| run | `harness/run/perceive/retrieve_run_background.py`（新建，`read_run_background` 从 `read_plan_context.py` 移出） | `read_run_background(state, runtime)` | 本 campaign | 本 run |
| episode | `harness/episode/perceive/retrieve_episode_background.py`（由 `retrieve_episode_index.py` 改名） | `read_episode_background(state, runtime)` | 本 run | 本 episode |
| task | `harness/task/perceive/retrieve_task_background.py`（文件名不变） | `read_task_background(state, runtime)` | 本 episode | 本 task |

- 三个函数结构相同，只差一张层范围表；步骤统一由 `harness/memory_reads.py` 的共用函数 `retrieve_background(...)` 执行：
  1. 本层已装载则返回空增量；
  2. `task = build_situation(...)`；
  3. 按层范围表生成 `instructions`：读取目的（沿用现有 `purpose` 取值的含义）、允许的作用域前缀、要排除的作用域、最多篇数（沿用 `loop.memory_expansion.<层>.max_expanded`）；
  4. 调 `memlab.retrieve(task, instructions)`；
  5. 按 `scope` 机械过滤：`scope` 为空的保留（dream 产生的主题、wiki）；有 `scope` 的丢弃不在允许前缀下或落在排除作用域下的；截到上限；
  6. 写一条 `READ_SELECTION`（见 P6.3）；
  7. 结果写入本层上下文。
- `max_rounds` 不再有对应项；检索 agent 的轮数与工具调用上限是 memlab 服务配置。
- 调用时点：只在单元开始各调一次；不传 `commit`（即 `main`）。

### P6.2 出错与空结果

- `notes` 为空且 `error` 为空：没有相关记忆，按无背景继续。
- `error` 非空：写入 trace，有返回的笔记照常使用。
- 调用失败（MCP 传输错误、memlab 返回 413 / 429 / 502、不可达）：按无背景继续，trace 记"记忆缺口"，不中断游戏。

### P6.3 渲染与选择日志

- 有 `scope` 的单元总结经 `parse_unit_note` 成对象后由提示词片段渲染；没有 `scope` 的笔记以原文渲染。
- `memory_tree` 片段新增 v2，输入为"被选笔记列表"（扁平）；`pokemon_agent/prompt/registry.json` 把 `memory_tree` 切到 v2，v1 目录保留。`memory_records` 是否需要新版本由 928 以快照测试确认。
- 每次检索一条 `READ_SELECTION`：`selection_round=1`、`catalog_count` 不填、`selected_ids`（过滤后的 `notes[].id`）、`selection_reason=reason`、`selection_source="memory_module"`，另附被过滤的 `id`、`usage`、`error`。`READ_EXPANSION`、`SELECT_EXPANSION_CALL` 不再产生。

### P6.4 子层交接（927–928 落地）

- 三层总结的输入只来自本层工作集，工作集只由子层输出填充：`summarize_task` 用本 task 进程内并入的 act；`summarize_episode` 用 `absorb_task` 吸收的 `TaskOutput.memory`；`summarize_run` 用 `absorb_episode` 吸收的 `EpisodeOutput.memory`。
- `TaskOutput` 新增 `acts: list[ActMemory]` 与 `campaign_id`；`EpisodeOutput` 新增 `campaign_id`；`memory` 字段语义改为"本单元生成的总结，供父层进程内吸收；为空表示交接缺失"。
- `absorb_task`、`absorb_episode` 的 `store_catchup`（按 id 回库补读）删除。输出未带 `memory` 时父层保留结算、写一条 `absorb origin=missing`，工作集不变。
- 所有结算路径（正常总结、机械或空章、预算停止、异常兜底）都把总结放进输出；episode 的异常汇总纳入尚未吸收的 `pending_task`；run 兜底从进程内的 episode 结算汇总。

## P7 Agent 工具

- Pokemon 的 brain 经 OpenAI 兼容接口调用模型，不挂任何记忆工具；读取全部由 harness 驱动。
- memlab 的检索 agent 与 dreaming 用 Haiku（memlab 服务配置），与 Pokemon 的 brain 模型无关。

## P8 Dreaming 的接入

930 之后另议，默认关闭。预留调用点：run 结束后以本 run 各 episode 作 `scopes` 发起 `correct`（`dreams_start`，异步），`dreams_status` 轮询；`conflict` 时在最新版本上重发，`rejected` 只记 trace；已有 dream 在跑（409）时跳过。

## P9 接入层（端口、信封、门面）

| 层 | 位置 | 内容 |
|---|---|---|
| 端口 | `pokemon_agent/direct/interface/ports.py` 新增 `MemlabToolPort`，经 `direct/interface/__init__.py` 导出 | 三个方法：`ingest`、`units_note`、`retrieve` |
| 第一跳信封 | `pokemon_agent/schemas/harness/communication/` 新增 `FromHarnessToMemlabTool{Ingest,UnitsNote,Retrieve}{Req,Resp}`，经该包 `__init__.py` 导出 | 见下 |
| 门面 | `pokemon_agent/mcpclient/memlab_local.py` 的 `MemlabTool` | 实现端口；信封 ↔ memlab 请求与响应；调用 `memlab_events.py`、`memlab_notes.py` 做转换 |
| 裸 MCP 调用 | `pokemon_agent/mcpclient/memlab_tool.py` 的 `MemlabMcpTool`，经 `mcpclient/__init__.py` 导出 | 经 `McpClient`（streamable HTTP，`Authorization: Bearer <MEMLAB_TOKEN>`）调用 `events_ingest`、`units_note`、`agent_retrieve` |

- 信封形状（harness 只见 Pokemon 自己的对象，不见 memlab 的字段）：
  - `IngestReq{campaign_id, acts: list[ActMemory]}` → `IngestResp{stored, existing, rejected: list[{id, code, message}]}`
  - `UnitsNoteReq{campaign_id, memory: TaskMemory | EpisodeMemory | RunMemory}` → `UnitsNoteResp{commit}`
  - `RetrieveReq{task, instructions}` → `RetrieveResp{commit, notes: list[{id, scope, title, description, text, memory: TaskMemory | EpisodeMemory | RunMemory | None}], reason, usage, error}`（门面对有 `scope` 的单元总结调用 `parse_unit_note` 填 `memory`，解析失败时 `memory=None` 并在 `error` 追加说明）
- `list_events`、`pin`、`dreams_*` 不进端口，需要时（930 之后）再加。
- **`MemoryToolPort` 保留**：承担静态知识召回与 `evals/memory_store_recall/`；927、928 不改它的定义与使用方；其动态记忆方法（`memorize`、`index`、`expand`、`run_exists`）在 929 移除。
- **runtime**：三层 runtime 新增依赖字段 `memlab: MemlabToolPort`，与 `memory: MemoryToolPort` 并存。
- **装配**：`pokemon_agent/build.py` 构造 `McpClient(memlab_server_url, headers={Authorization: Bearer <从 memlab_token_env 指定的环境变量读取>})` → `MemlabMcpTool` → `MemlabTool`，并用 `assert_mcp_server_ready` 探活。配置新增 `services.memlab_server_url` 与 `services.memlab_token_env`（默认 `MEMLAB_TOKEN`）。
- **背景类型**：三层背景的元素类型由 `MemoryTreeNode` 改为 `RetrievedNote`（定义在 `FromHarnessToMemlabToolRetrieveResp`），随之传到 brain 请求信封（`FromHarnessToBrainTool*Req` 的 `*_background` 字段）与提示词参数（`records.py` 的 `BackgroundRecord`、各任务 `params.py`）。过渡期信封字段为 `MemoryTreeNode | RetrievedNote`，929 收窄为只留 `RetrievedNote`。
- **写入辅助**：三层写入共用 `harness/memory_writes.py`：act 写入失败时按步号保留待写后缀、在 task 结算时补写；单元总结失败重试一次，仍失败写缺口 trace，并照常向父层交接已生成的对象。
- **探活**：memlab 的 `/health` 只有 `status`，没有 `ready`；`mcpclient/client.py::assert_mcp_server_ready` 新增 `require_ready=True` 参数，装配 memlab 时传 `False`。
- **测试替身**：`tests/_harness_fixtures/memlab.py` 的 `FakeMemlabMcpTool`，与 `MemlabMcpTool` 同方法、返回 memlab 形状的数据，行为对齐 memlab v3（P10 的契约测试）；harness 测试用真实门面 `MemlabTool` 包这个替身，转换代码因此被真实执行。

## P10 契约测试与种子转换

- `FakeMemlabMcpTool` 的契约（对齐 API.md）：
  - `events_ingest`：id 幂等；同 id 不同内容、作用域不是叶单元、同一叶内 seq 倒退的逐条进 `rejected`；列举顺序为叶路径自然序再按 seq（供测试断言）。
  - `units_note`：按作用域整篇替换；`description` 必填，超过 100 字截断；戳块值非单行时报 `stamp_tampered`。
  - `agent_retrieve`：按脚本选笔记，返回 `{commit, notes[{id, scope, title, description, text}], reason, usage, error}`；单元总结带 `scope`，其他笔记 `scope` 为空；`id` 不透明；脚本给出不存在的笔记时忽略并写进 `error`；不调用模型。
  - `text` 按 memlab 的笔记文本格式生成（描述行 + 可选戳块 + 正文）。
- 930 用同一套契约测试检验真实 memlab MCP 服务。
- 种子转换：仓库没有在用的记忆种子（11 个数据集版本的 `initial_memory` 均为 null）。`scripts/convert_memory_seeds.py` 读入旧格式种子目录，输出 `events.jsonl` 与 `notes.jsonl`（每单元一条 `{scope, description, stamp, body}`），并提供装载函数：对一个 memlab（或替身）调用 `events_ingest` 与 `units_note`。只用合成种子测试，不在数据集目录产出文件。

## P11 评测：每个样本一个 memlab 服务进程

- 新增 `evals/common/memlab_instance.py`：上下文管理器 `memlab_instance(base_config, tmp_dir)`：
  1. 以仓库根 `memlab_service.yaml` 为底，生成临时配置：`data_root=<tmp_dir>/data`、`server.port=<空闲端口>`、`search.enabled=false`；
  2. 生成本样本的随机 `MEMLAB_TOKEN`，以子进程启动 `memlab serve --config <临时配置>`（memlab 可执行文件路径由评测配置给出）；
  3. 轮询 `/health` 直到就绪（超时报错）；
  4. 产出 `{memlab_server_url, token}`；
  5. 结束时终止子进程并删除 `tmp_dir`；需要导出时先复制 `data_root`。
- `evals/common/shared_memory.py::eval_memory_space` 在原有知识空间之外，为每个样本进入 `memlab_instance`；旧 MCP 空间只留给知识召回（`knowledge_exclude_topics` 仍由它处理）。
- `export_memory_dir` 改为复制样本的 `data_root`；`ignore_initial_memory` 含义不变。
- 检索 agent 会调用 Haiku：评测须设 `ANTHROPIC_API_KEY`，花费由 memlab 的 `llm.spend_limit_usd` 与评测预算共同约束。
- 927 的单元测试用 `FakeMemlabMcpTool`，不起进程；起进程的路径在 930 实测耗时。

## P12 移除清单（929）

2026-11-25 按分支 `feat/memlab-adapter` 的 `02a089d` 逐项核实。用户裁决：Task / Episode / Run 记忆的 `pointers` 一并删除；`evals/memory_store_recall/` 只删动态记忆部分（14:05 曾选"整体退役"，14:20 因知识线 E2、T1-a 在用该目录及 925b 新数据集，改判为只删动态部分）。删除前设计侧在 `02a089d` 打 tag `pre-memory-module`。

### P12.1 整文件删除

- `pokemon_agent/memory/`：`store.py`、`retrieval.py`、`index_journal.py`、`index_metadata.py`、`embedding_provider.py`、`reranker_provider.py`、`fastembed_text.py`、`fastembed_reranker.py`（只服务本地动态存储；知识线走 Meilisearch 自带的 embedder，不用它们）。
- 旧动态记忆信封：`schemas/harness/communication/FromHarnessToMemoryTool{Memorize,Index,Expand,RunExists}{Req,Resp}.py`。
- 选择器：`schemas/harness/communication/FromHarnessToBrainToolSelectExpansion{Req,Resp}.py`、`brain/interface/domain/memory_selection.py`、`prompt/tasks/select_expansion/`。
- 旧背景类型：`schemas/memory/datastore/index_row.py`、`memory_tree.py`；`prompt/tasks/fragments/memory_tree/v1/`（registry 已不选用）。
- 评测（只删动态记忆部分）：`evals/memory_store_recall/{__main__,dataset,scorer,solver}.py`（旧动态存储的"先写后读"评测入口、数据模型与打分）、`tests/evals/memory_store_recall/test_run_memory_mcp.py`。知识召回（`knowledge_recall.py`、`knowledge_sweep.py`、`compare.py`、`__init__.py`、`dataset/v*_knowledge/`）及其测试保留，知识线继续在 `evals/memory_store_recall/dataset/` 出数据集。

### P12.2 改为只留新路径

- `MemoryToolPort` 只留 `recall`（静态知识）；`mcpclient/memory_local.py`、`memory_tool.py` 同步。
- `memory/recall.py` 的 `MemoryCapability` 只留知识检索，构造不再需要 embedding / reranker / 动态存储根；`memory/ports.py` 删 `MemoryStorePort`；`memory/__init__.py` 出口同步。
- `mcp_servers/memory_server.py` 删 `memorize`、`index`、`run_exists`、`expand` 四个工具，健康检查与 `/eval/spaces` 只为知识召回保留；`eval_memory.py` 删 `SharedEmbedding` / `SharedReranker`；`eval_spaces.py`、`space_port.py` 跟随。
- 配置：`settings/schema/memory.py` 与 `config.json` 删 `rrf_k`、`fuse_multiplier`、`fuse_floor`、`embedding_model`、`reranker_model`；`settings/schema/models.py` 删 `run.select_expansion` 档位。
- brain 与装配：`brain/`、`direct/brain_tool.py`、`direct/node_brain_factory.py`、`direct/interface/ports.py`（`SelectExpansionPort`）、三层 runtime 删选择器依赖。
- 读取：`harness/memory_reads.py` 删 `read_working_set`、`read_child_memory`、`read_prior_siblings` 及只为它们服务的辅助函数，只留 `build_situation`、`retrieve_background` 及其辅助。
- 背景类型收窄：`FromHarnessToBrainTool*Req` 的 `*_background` 与三层 `*_state.py` 只留 `RetrievedNote`；`prompt/records.py` 删 `TreeNodeRecord`，`BackgroundRecord` 只剩 `BackgroundNoteRecord`；`memory_tree/v2`、`run_plan/v13` 的组装删旧节点分支。
- `pointers`：从 `TaskMemory`、`EpisodeMemory`、`RunMemory` 删除，生成处（`brain_tool.py`、`task_done/mechanical.py`、`task_done/fallback.py`、`episode_done/{fallback,leave_chapter}.py`、`summarize_run/{__init__,fallback}.py`、`mcpclient/memlab_notes.py`）同步。`MemoryIndex`（headline / keys / evidence）保留，memlab 笔记仍用。
- `errors.py` 删 `RunIdConflict`。
- 评测入口：`evals/registry.py` 删指向已删 `__main__` 的 `memory_store_recall` deepeval 条目；知识召回仍以 `python -m evals.memory_store_recall.knowledge_recall` 运行。`scripts/check_knowledge_atoms.py`、`scripts/build_knowledge_queries.py` 不动。
- 评测旧请求契约：`evals/common/legacy_requests/` 是冻结的只读审计契约，新增本包内的冻结副本 `memory_tree.py`（`MemoryTreeNode` 及其 index row），`plan.py`、`decompose.py`、`judge.py` 改为引用副本，旧数据集照常可读。
- `scripts/convert_memory_seeds.py` 读旧格式种子时不再依赖被删的类型（需要时在脚本内自带最小解析）。

### P12.3 不动

- trace 种类（`SELECT_EXPANSION_CALL`、`READ_EXPANSION`、`READ_{ACT,TASK,EPISODE,RUN}_MEMORY` 等）及其渲染与解析保留，只是不再有产出方：历史 trace 仍要可读，trace 结构变更另经开发者确认。
- 提示词文本与 registry 中仍在用的版本；`tests/prompt/golden/` 下的 `.prompt.txt` 必须逐字节不变（`.req.json` 里多出的 `pointers` 被模型忽略，不改）。
- docs、`AGENTS.md`、`CLAUDE.md` 中的提及由设计侧另行处理。

## P13 检查点

- **PC0 评测重设计**（另立任务）。
- **926 PC1 接入层**：P2（`memlab_service.yaml`）、P3、P4、P9 的端口、信封、门面与裸 MCP 调用、P10 的替身与契约测试、种子转换。只改 `ports.py`、`direct/interface/__init__.py`、`schemas/harness/communication/__init__.py`、`mcpclient/__init__.py` 四个现有出口文件的导出，其余为新增；harness 不动。
- **927 PC2 写入路径与评测服务**：P5（含删除 run 存在性检查）、P9 的 runtime 与装配、P11。
- **928 PC3 读取路径**：P6（子层输出上抛、三层兜底路径改用进程内状态、三层背景读取同构、`memory_tree` v2 与 registry、选择日志）。927 对兜底文件只改写入，读取在 928 改。
- **929 PC4 移除与封存**：P12。
- **930 PC5 实测**：起真实 memlab MCP 服务跑 P10 契约测试与一局端到端；测每键 `ingest` 延迟、每样本起服务耗时、检索耗时与花费。

## P14 核对结果与风险

**已核对（主线 b9d7caf）**
- ActMemory 机械组装；`(episode_id, step)` 唯一稳定；含两张完整 PNG data URI。
- Memory 对象有多处按字段读取的读者 → 往返无损。
- run 成功计数来自运行时状态。
- 评测不读 `READ_SELECTION` / `READ_EXPANSION`。
- `retrieve_episode_index.py` 过滤条件：同 run 内除本 episode 外。
- 数据集无在用记忆种子。
- `MemoryToolPort` 另有使用方 `evals/memory_store_recall/solver.py`、`tests/_harness_fixtures/memory.py`、`tests/harness/episode/test_frozen_episode_plan.py`。
- `memory_tree` 版本由 `prompt/registry.json` 选择。
- `McpClient` 支持自定义请求头与 streamable HTTP，`assert_mcp_server_ready` 打 `/health`，与 memlab 的 `/mcp`、`/health` 一致。
- run 存在性检查只有一个调用点（`run_entry.py`），另有 `errors.py::RunIdConflict` 与 `tests/harness/run/test_run_id_guard.py`。
- 兜底路径对存储的确定性读取共三处：`task_done/fallback.py::read_task_acts`（`task_entry.py::_settle_task_error` 也调用它，只捕获 `AgentError`）、`episode_done/fallback.py`、`summarize_run/fallback.py`，均经 `memory.index` + `expand`。未捕获的异常与进程被杀不产生输出，改造前后一致。

**剩余待核实**
- 是否有路径读取过往 ActMemory 帧图（926）。
- `memory_records` 是否需要新版本（928）。
- ActMemory `text` 体量分布（926，用合成与测试夹具数据）。
- 配置新增字段的确切文件（`settings/schema/deployment.py`、`config.json`、`config_snapshots/`，927 派工前核实）。

**风险**
- 检索 agent（Haiku）的选择质量与原 selector 不同，需新评测衡量。
- 删除 run 存在性检查后（P15），若同一个 memlab 数据目录里复用了 run_id，事件会因同 id 不同内容被拒收、单元总结会被整篇覆盖，且没有报错，只有 `rejected` 计数与 trace。
- 每键一次 MCP 调用写事件的延迟（930 测量）；过慢时改为按 task 批量。
- 每样本起一个服务进程的耗时与评测花费（930 测量）。
- 本局内的子层记忆只在进程内：进程崩溃后只能从检索拿回。
- 往返解析依赖固定节格式与 memlab 公布的笔记文本格式；开启 dream 前须定 `correct` 改写单元总结后解析失败的兜底。

## P15 已确认的决定（2026-11-24）

| # | 决定 |
|---|---|
| D1 | 评测每个样本起一个 memlab MCP 服务进程（临时数据目录，关闭知识检索），结束即停、删目录 |
| D2 | 检索范围与篇数写进 instructions，返回后按 `scope` 机械过滤并截断 |
| D3 | 每次检索一条 `READ_SELECTION`，不再有 `READ_EXPANSION` |
| D4 | 描述：`index.headline` → 目标文本 → `summary` 首句 |
| D5 | 有 `scope` 的解析成对象，其他按原文渲染 |
| D6 | 926 在 v3 下的产出按本版返工 |
| D8 | 接入层归位到现有 tool 层：端口 `direct/interface`、信封 `schemas/harness/communication`、门面与转换 `mcpclient/memlab_*`、替身在测试夹具 |
| D9 | 只经 MCP 接入 memlab，删除 REST 与进程内实现 |
| D10 | 三层背景读取同构：`retrieve_<层>_background.py` / `read_<层>_background`，共用 `memory_reads.retrieve_background` |
| D11 | 删除 run 存在性检查；依赖每次启动 memlab 时指定的数据目录避免 run_id 混用 |
| D13 | 子层输出携带总结（task 另带 act），删除 `store_catchup`，缺失记 `origin=missing`（2026-11-25 追认 927–928 落地） |
| D14 | 背景类型改为 `RetrievedNote` 并传到 brain 信封与提示词参数；过渡联合类型在 929 收窄 |
| D15 | 三层写入共用 `harness/memory_writes.py`（act 补写、总结重试一次、缺口 trace） |
| D16 | `assert_mcp_server_ready` 增加 `require_ready` 参数以适配 memlab 的 `/health` |
| D12 | 三层兜底路径不再读存储，改用进程内状态（task 用异常前最后一次快照的工作集，episode、run 用已收到的子层输出）；归 928 |

# 958 Wiki 表示与索引注入：宿主接入设计

> **作废（用户裁决，2026-11-28）**：958 范围取消。Dreaming（`correct` / `represent`）由用户手动发送给 Memlab；Pokemon 不触发、轮询、审批或记录 trace。索引注入是 Memlab 自身配置，不设 Pokemon 开关。Wiki 无 scope 的现有读取行为已有测试覆盖。本文以下设计不再生效，仅保留历史记录。

> 状态：设计验收；实现仍属于 958 同号续做，须在原会话补发正式实施清单后开始。
> Pokemon_Agent 基线：`4e3c704a2fea6b6f62fd2091bb1edfe9cd01e64b`。
> Memlab 只读基线：`2b9fcc48c39bec3b7afc420c6a2dc33d6c963c19`。

## 1. 结论

将三个开关分开管理：

1. **索引注入**由 Memlab 服务配置 `agent.inject_index` 控制；默认 `false`。它同时影响检索 agent 和所有 dreaming agent 的首轮提示，不是单独的宿主调用参数。
2. **run 结束后的 dreaming**由 Pokemon 配置显式控制；默认关闭。P8 已预留的 `correct` 继续只校正本 run 各 episode 作用域下的单元总结。
3. **Wiki 表示**使用 Memlab 已实现的 `represent` 作业；它从指定作用域的事件和单元总结生成 `wiki/` 对象页。只有 959 给出并验收 Wiki 作用域策略后才接通此调用。未提供有效作用域时记录跳过原因，不发空 `scopes`。

`correct` 与 `represent` 不是同一工作：前者改有来源的单元总结，后者从这些来源构建可检索的对象页。不要把 `represent` 默认为 P8 的替代或自动后继。若实验要测试“先校正、再表示”，必须显式按序启动两次 dream，第二次从最新 `main` 开始并独立记账。

## 2. 当前能力与缺口

| 能力 | Memlab 已有实现 | 当前运行配置 | Pokemon 宿主现状 |
|---|---|---|---|
| 注入 `index.md` | `src/memlab/retrieve/retriever.py` 和 `src/memlab/dream/runner.py` 在首轮前注入所 pin 版本的 `index.md`；标题为 `## 记忆索引（只读，代码生成）`。M3.3 的索引硬上限仍适用。 | `src/memlab/config/service.py::AgentLimits.inject_index` 默认 `false`。根目录 `memlab_service.yaml` 没写此项，因此按 `AgentLimits` 默认值关闭。R8 测试覆盖开启时与读取器逐字相同、关闭时旧提示不变。 | 不存在宿主开关，也不需要宿主拼索引文本。当前主配置只记录 Memlab 地址和凭据环境变量名。正在运行的外部服务实际加载了哪份配置，本检查点未启动服务核验。 |
| `represent` | M9.2 已有 `RepresentJob`、提示词和 `wiki/` 写入；每个 scope 一个 batch，输入该 scope 下事件、单元总结和现有 Wiki 页。M9.3 对改动路径、删除和 `## Sources` 做门禁。Wiki 页可由检索 agent 返回，`scope` 为空；`index.md` 不作为检索结果返回。R9/R10 有 FakeLLM 测试。 | 服务须支持当前 Memlab 版本的 `represent` 作业。配置不负责启用该作业；是否启动由宿主调用决定。 | `MemlabMcpTool` 尚未包装 `dreams_start` / `dreams_status`；`MemlabToolPort` 没有 dreaming 方法；run 图没有 post-run dream 节点。 |
| Dream API | `MemoryService.dream()` 异步启动；公开 `OPERATIONS` 表有 MCP/REST 一一对应的 `dreams_start` 与 `dreams_status`。`DreamStatus` 返回状态、base/merge commit、门禁、usage 和 error。 | 模型、工具循环、提示 token 上限和服务级费用上限均由 Memlab 服务配置控制。服务缺省为 Haiku、每次模型调用最多 12 轮 / 24 次工具调用、提示估算上限 150,000 token、`spend_limit_usd=1.0`。 | 宿主现在既不能启动，也不能轮询 dream。P8 写了异步启动、轮询、冲突重发和 409 跳过，但仍是未落地预留。 |
| 来源笔记解析失败 | 不适用；Memlab 不知道 Pokemon 的三层笔记 schema。 | 不适用。 | 已有安全降级：`MemlabTool.retrieve()` 解析失败时保留 note 原文、令 `memory=None` 并把解析问题附到 `error`；`memory_tree/v2` 对 `memory=None` 使用原文；`retrieve_background()` 将 error 写入 `READ_SELECTION`，但仍使用返回笔记。因此 P8 的格式往返风险有可运行的降级路径。 |

`represent` 的 `sources` 门禁只检查 `## Sources` 至少列一条路径且路径存在于 `base_commit`；它不判断来源文字是否支持页面陈述，也不要求来源路径属于当前 batch scope。具体 Wiki 归属和来源边界应由 959 明确；不能把现有门禁误读成语义证据校验。

### 配置与调用边界

- Memlab 的索引注入位于**服务端** `ServiceConfig.agent.inject_index`。把它改为 `true` 会同时改变检索 agent 和 dreaming agent 的首轮上下文；它不是 REST/MCP 请求中的字段。
- 开启后，整个已 pin 索引会先进入 Memlab agent 提示；Pokemon 的 P6 scope 过滤发生在 agent 返回后，无法把未授权 Wiki 标题从这个提示里隐藏。因此注入实验同样需要固定在隔离实例和已确认的数据范围内。
- Memlab 的 `spend_limit_usd` 由 `ModelRunner` 在每轮前检查服务账本累计费用。费用在收到一轮响应后才可知，因此最后一轮响应仍可能越过配置值。上限按**一个服务实例的累计模型账本**执行，不是单个 dream 的独立预算；同实例之前的检索调用也占用它。
- `DreamRunner` 在每个 scope batch 运行一个 agent，并将 usage 累加到该 dream 的状态中；但目前没有由 Pokemon 设置的 dream 专属费用上限。实验必须使用隔离 Memlab 实例并设置明确的服务级费用值，同时将作用域数和冲突重试次数纳入最坏费用估算。
- Memlab 的 `dreams_start` 返回 409 `dream_conflict` 表示已有 dream 在运行；MCP 工具错误以 `isError` 返回稳定错误码。`dreams_status` 是只读查询，可安全有限重试；有歧义的启动超时不能自动重发，因为服务可能已经接受了请求。

### Pokemon 当前接线

- `pokemon_agent/build.py::build_real()` 从 AppConfig 读取 Memlab URL，经 `MemlabTool.build()` 建立 MCP 连接；`ServicesSection` 目前没有 dream 设置。不得在 `build.py` 直接导入 Memlab 实现。
- 实际 `MemlabToolPort` 除 P9 最初列出的 `ingest`、`units_note`、`retrieve` 外还声明 `knowledge_search`；本设计只为同一端口增加 dreaming 能力，不改静态知识路径。
- run 图当前为 `store_run_memory → run_done → END`。`run_done` 写入 `RUN_END`；`run_entry` 在图结束后返回结果。post-run dreaming 应放在 `RUN_END` 之后，不能改变游戏的终止结论或 RunResult。
- episode 笔记作用域由适配层按 `campaign/<campaign_id>/run/<run_id>/episode/<episode_id>` 生成。`correct` 的 `scopes` 取本 run 已结算的 `episode_outputs`，保持执行顺序并去重；没有 episode 时显式跳过。
- `evals/agent_goal_run/solver/run_process.py::_worker_services()` 在子进程运行期间创建隔离 Memlab 实例，子进程退出后关闭服务。若实验中启动 async dream，必须在 worker 退出前等到终态，否则临时服务会被关闭，无法完成或读回结果。
- 评测覆盖层目前只注入临时 Memlab URL 和 token 环境变量名；服务配置由 `memlab_instance()` 从 `memlab_service.yaml` 派生。要评估注入或 dreaming，须为隔离实例增加显式服务配置覆盖，不能修改生产默认文件来“顺带开启”。

P15 的宿主边界继续生效：评测每样本一个隔离 Memlab；背景检索继续由 harness 给 `instructions`、按 scope 机械过滤并截断；每次检索继续写 `READ_SELECTION`；单元笔记仍由适配层尝试还原、失败退到原文；Memlab 仍只经 MCP；三层背景读取路径及调用时点不变。

## 3. 职责和启用矩阵

| 场景 | Pokemon `dream.mode` | Memlab `agent.inject_index` | 作用与边界 |
|---|---|---|---|
| 默认生产 / 普通评测 | `off` | `false` | 不调用 dreaming；不新增 dream 模型费用；当前行为保持不变。 |
| 注入单因素实验 | `off` | `true`，仅写入隔离实例配置 | 只测检索链路收到目录索引的影响。由于该开关共享，若同一实例启动 dream，其首轮提示也会注入索引。 |
| P8 校正实验 | 显式 `correct` | 首轮固定 `false`；若测试注入，再开独立对照臂 | 对 run 中每个 episode 作用域执行校正。属于 post-run 付费模型作业；仅在每样本隔离 Memlab、费用配置和授权齐全时运行。 |
| Wiki 表示实验 | 显式 `represent` | 首轮固定 `false`；若测试注入，再开独立对照臂 | 只能使用 959 已批准的 Wiki 作用域列表。959 尚未验收时，配置校验拒绝启用此模式。 |
| 先校正再表示实验 | 实验控制器显式串行发起两次 job，各自记账 | 两个阶段使用同一实验臂的索引设置 | 仅用于比较派生顺序；`correct` 必须终态后才启动 `represent`，后者以 `main` 读取前者合并结果。不得由默认 run 模式自动级联。 |

宿主配置建议新增类型化的 `dream` 节，至少包含 `mode: off | correct | represent`、轮询间隔、轮询期限、最大 conflict 重试数。`mode` 默认 `off`；费用和 `agent.inject_index` 留在 Memlab 服务配置，不复制进 Pokemon config。实验服务覆盖记录实际服务配置快照。`represent` 模式还必须依赖 959 提供的已核准作用域契约，不接受空列表作为“全 Wiki”隐式授权。

建议将 `max_conflict_retries` 固定为 1，避免冲突下无界地产生模型作业。若第 2 次最终仍为 `conflict`，写完整状态并停止重发。为保证 per-sample Memlab 在关闭前结束作业，实验 worker 的外部超时必须不早于经核准的 dream 轮询期限；服务级模型费用仍负责限制模型花费。

## 4. 运行与失败语义

1. `run_done` 写 `RUN_END` 后进入单独的 `dream_after_run` 节点；模式为 `off` 时直接返回，不访问 Memlab。该节点把 `run_id`、`campaign_id` 和已结算 episode 身份交给 `MemlabToolPort`，不在 harness 拼 Memlab scope 字符串。
2. `MemlabTool` 将 Pokemon 自有的 episode scope 模型映射为 Memlab 路径，发 `dreams_start(job, scopes, base_commit="main")`，返回 `run_id` 后调用 `dreams_status` 轮询。
3. `running` 按配置间隔轮询；`merged` 记录 commit 和 usage 后结束；`rejected` 记录 gate、usage、error 后结束，不重跑；`conflict` 以 `main` 重启一次。启动返回 `dream_conflict`（HTTP/MCP 409）表示服务正忙，记录 skip，不排队、不重试。
4. 启动调用出现传输超时或非法响应时，状态视为未知：记录错误，不再次启动，避免重复收费。已有 `run_id` 的状态查询是只读的，可在配置期限内重试。已知 Memlab 错误、传输错误和响应解析错误均从 tool 层翻译为 harness 的具名失败；post-run dream 的这些预期失败不改变已完成的游戏结果。
5. 轮询期限耗尽时记录最后状态及 `pending`。生产服务仍可继续运行，但当前 run 不再持有它；评测实例会随 worker 退出而停止，因此实验开关必须确保在 worker 生命周期内得到终态，否则该实验配置不合格，不可把未完成 dream 当成功样本。
6. Memlab 对 `correct` 的结构化笔记解析失败时沿用现有 raw-text 降级和 `READ_SELECTION.error` 记账；该失败不丢弃检索结果，也不由 Pokemon 把未经解析的正文重写成结构化记忆。

Dream 内部若遇 `PromptTooLarge`、`SpendLimitExceeded` 或模型 API 错误，Memlab 的 `DreamRunner` 会将累计 usage 与错误写入终态 `rejected`；宿主通过 status 读回后记账，不重复启动。检索 API 的超限错误仍走现有 `READ_SELECTION` 错误路径。

## 5. 第一跳契约草案

Memlab 公开操作已存在；新增的是 Pokemon 的适配能力与第一跳类型，不改 Memlab API。协议模型归 Pokemon harness，`MemlabTool` 负责双向转换，harness 不 import Memlab schema。

| Pokemon 第一跳模型 | 字段 | 适配后的 Memlab 调用 |
|---|---|---|
| `FromHarnessToMemlabToolDreamsStartReq` | `job: Literal["correct", "represent"]`；`scopes: list[PokemonMemoryScope]` | `dreams_start{job, scopes: list[str], base_commit:"main"}`。启动范围非空、唯一，顺序稳定；`PokemonMemoryScope` 用 `campaign_id/run_id/episode_id[/task_id]` 字段表达，不传 slash path。 |
| `FromHarnessToMemlabToolDreamsStartResp` | `outcome: started \| already_running`；`run_id: str \| None` | 成功返回 Memlab `run_id`；`dream_conflict` 翻译成 `already_running`。其他错误转具名异常。 |
| `FromHarnessToMemlabToolDreamsStatusReq` | `run_id: str` | `dreams_status{run_id}`。 |
| `FromHarnessToMemlabToolDreamsStatusResp` | `run_id, job, status, branch, base_commit, commit, gate_report, usage, error` | 将 Memlab 响应转换为 Pokemon 自有 Pydantic 模型；`usage`、gate checks/details 都有显式模型。 |

模型和 Req/Resp 放 `schemas/harness/communication/` 并由该包出口导出；`MemlabToolPort` 在 `direct/interface/ports.py` 加 `dreams_start`、`dreams_status`。`memlab_tool.py` 只收发 MCP 外部结构；`memlab_local.py` 负责 Memlab 字段到 Pokemon 响应的转换与错误翻译。运行配置仅接受 `correct` / `represent`，不向主流程暴露 `structure`、`promote`、`gaps`、`goal` 等其它服务作业。

## 6. 流程图

```plantuml
@startuml
start
:Run 图完成游戏结算;
:run_done 追加 RUN_END;
if (dream.mode == off?) then (是)
  :不调用 Memlab;
  stop
else (否)
  :从 episode_outputs 生成稳定、非空的 PokemonMemoryScope;
  if (job == represent?) then (是)
    if (959 Wiki 作用域策略已通过?) then (否)
      :写 trace skip=wiki_scope_policy_missing;
      stop
    else (是)
      :使用 959 给出的允许作用域;
    endif
  endif
  if (scopes 为空?) then (是)
    :写 trace skip=no_scopes;
    stop
  endif
  :dreams_start(base_commit=main);
  if (已有 dream, MCP 409?) then (是)
    :写 trace skip=dream_conflict;
    stop
  endif
  repeat
    :dreams_status(run_id);
  repeat while (status == running?) is (是)
  if (status == conflict and retry_count < 1?) then (是)
    :以最新 main 重发一次 dreams_start;
  endif
  :记录 terminal status、gate、usage、error;
  :保留已完成的 RunResult;
endif
stop
@enduml
```

## 7. 数据流图

```plantuml
@startuml
left to right direction
skinparam componentStyle rectangle

component "Pokemon AppConfig\n(dream=off 默认)" as Config
component "RunState\nepisode_outputs" as State
component "dream_after_run\n+ Pydantic envelopes" as Harness
component "MemlabToolPort" as Port
component "MemlabTool\nPokemon ↔ Memlab 转换" as Adapter
component "MemlabMcpTool" as McpTool
component "Memlab OPERATIONS\nMCP: dreams_start/status" as Ops
component "DreamRunner\ncorrect / represent" as Dream
database "Memlab events + notes\nindex.md / wiki/" as Store
component "retriever / dreaming agent" as Agents
component "Pokemon TraceTool\nMEMORY_IO / ERROR" as Trace
component "959 已验收的 Wiki scope policy" as ScopePolicy

Config --> Harness : 开关与轮询策略
State --> Harness : run/campaign/episode IDs
ScopePolicy --> Harness : represent 允许作用域
Harness --> Port : typed Req/Resp
Port --> Adapter
Adapter --> McpTool : job + 转换后的 scopes
McpTool --> Ops : bearer MCP call
Ops --> Dream : start / status
Store --> Dream : pinned events、notes、现有 wiki
Dream --> Store : dream branch；gate 后 merge 与重建 index
Store --> Agents : pin 下的笔记与索引
Agents --> Store : retrieve 仅返回选中的原文页
Adapter --> Harness : started / terminal status / 具名错误
Harness --> Trace : 每次 start/status/skip/error 的结构化账
@enduml
```

`index.md` 仅由 Memlab 代码生成并供其 agent 注入；Pokemon 不读取、拼接或直接返回这个文件。Dream 合并后的 Wiki 仍经现有 `agent_retrieve` 返回；Pokemon 继续按 P6 的 `scope` 规则过滤和截断，空 scope 的 wiki 页保留。

## 8. Trace 草案与验证

建议增加单一 `TraceKind.MEMORY_DREAM = "memory_dream"`。每次启动、每次状态查询、跳过和可预期失败各追加一条事件，source 为 `run.dream_after_run`，run 级 meta 使用 `episode_id=task_id=run_id`、`step=state.step+1`。成功调用用 `EventType.MEMORY_IO`，预期失败用 `EventType.ERROR`。正文用有名 Pydantic 类型，至少包括 `operation`、`job`、Pokemon scopes、Memlab run id、status、base/commit、gate report、usage、error code/message；不记录 bearer token 或模型 prompt。每条 status 里的 usage 是 Memlab 返回的累计快照，分析成本时只取每个 Memlab run id 的 terminal status，不能把轮询快照相加。

这是供后续设计审阅的 trace 契约草案，不作为本检查点的最终批准。正式实施前需确认事件落点、字段和前端解释；落地时同步 `TraceKind`、trace Req、render/parse/content、TraceTool 注册和机械对齐测试。

未来实施验收（本检查点未新增或执行测试）：

- **端口与门面**：新增 Req/Resp 的公开出口；`MemlabToolPort` 的 fake 和真实门面签名一致；验证 scopes 到 Memlab 路径转换、409 结构化识别、status 响应完整往返。
- **run 集成**：默认 off 不调用 dream；启用 correct 时事件顺序为 `RUN_END` 后再 start/status；scope 与结算 episode 对应且不为空；merged/rejected/conflict/409/transport timeout/invalid response 各有 trace 和确定的返回语义；错误不改写 RunResult。
- **Wiki 前置**：959 scope policy 未通过时 represent 不可启用；通过后仅提交它给出的非空作用域；来源门禁拒绝不合规页时不将其视为成功。
- **trace 契约**：追加事件可由公开读口解析；request/response 与终态 usage 可逆；重复 poll 的累计 usage 不被重复计费；`meta`、`kind`、`type` 与 trace 词表机械一致。
- **实验配置**：只在每样本隔离 Memlab 中验证；把 `inject_index`、service 级费用值写入该样本服务配置快照；确保 worker 外部超时覆盖已批准的 poll 窗口。所有验收使用 FakeLLM，不连接真实模型。
- **已有 Memlab 证据**：R8 的 `tests/retrieve/test_inject_index.py`，R9/R10 的 `tests/dream/test_represent.py`、`tests/dream/test_gate.py` 和 wiki 检索测试；本设计未运行这些测试。

## 9. 实施清单、回退和未决项

建议实施顺序：

1. 契约先行：`pokemon_agent/schemas/harness/communication/` 新增上述 start/status Req/Resp 及 scope/usage/gate 模型；更新该包出口；扩展 `pokemon_agent/direct/interface/ports.py` 与出口。
2. 接线与转换：在 `pokemon_agent/mcpclient/memlab_tool.py` 封装现有 `dreams_start/status` 并扩展其内部 `MemlabOperations`；在 `memlab_local.py` 转换响应并把 `dream_conflict` 映射成 `already_running`。同步 `tests/_harness_fixtures/memlab.py`，保证 Fake 与真实门面的签名一致。不改 Memlab 仓库的操作表或协议。
3. 配置：新增 `pokemon_agent/settings/schema/dream.py` 并接入 `settings/schema/app_config.py`、`settings/schema/__init__.py` 和根 `config.json`；默认 `mode=off`。扩展 `evals/common/memlab_instance.py` 接收仅供隔离服务的 `agent.inject_index` 与 LLM 服务配置覆盖；由 `evals/common/overlay.py`、`evals/agent_goal_run/solver/solver.py` 和 `run_process.py` 传递、记录实验臂，不改生产默认 Memlab 配置。
4. run 流程：新增 `pokemon_agent/harness/run/dream_after_run.py` 和单一关注点的 `dream_utils.py`；在 `run_graph.py` 中接 `run_done → dream_after_run → END`。`RunRuntime` 已持有 `memlab`、`trace`、`config`，无需新增第三方实现依赖。
5. trace：按本节草案新增 trace 请求、kind、content、render/parse 映射与机械核对，再经设计审阅确认后落码。
6. 测试：在现有 `tests/mcpclient/memlab_tool/`、`tests/harness/run/`、`tests/direct/trace/` 与 `tests/evals/` 添加公开调用示范及跨层集成核对；不扩大到 969–975 的正式效果评测。

实施涉及的精确路径：

- 新增 `pokemon_agent/schemas/harness/communication/FromHarnessToMemlabToolDreamsStartReq.py`、`FromHarnessToMemlabToolDreamsStartResp.py`、`FromHarnessToMemlabToolDreamsStatusReq.py`、`FromHarnessToMemlabToolDreamsStatusResp.py`（`PokemonMemoryScope` 放在 start Req 文件内）。
- 新增 `pokemon_agent/settings/schema/dream.py`。
- 新增 `pokemon_agent/harness/run/dream_after_run.py`、`pokemon_agent/harness/run/dream_utils.py`。
- `pokemon_agent/direct/interface/ports.py`、`pokemon_agent/direct/interface/__init__.py`
- `pokemon_agent/schemas/harness/communication/__init__.py`、`pokemon_agent/schemas/harness/domain/trace_kind.py`
- `pokemon_agent/mcpclient/memlab_tool.py`、`pokemon_agent/mcpclient/memlab_local.py`
- `pokemon_agent/harness/run/run_graph.py`
- `pokemon_agent/settings/schema/app_config.py`、`pokemon_agent/settings/schema/__init__.py`、`config.json`
- `evals/common/memlab_instance.py`、`evals/common/overlay.py`、`evals/agent_goal_run/solver/solver.py`、`evals/agent_goal_run/solver/run_process.py`（仅实验服务配置与 worker 生命周期）
- `tests/_harness_fixtures/memlab.py`（Fake 与真实门面契约同签名）
- Trace 落地时还涉及 `pokemon_agent/schemas/harness/communication/TraceActionReq.py`、`pokemon_agent/direct/trace/content.py`、`render.py`、`parse.py`、`__init__.py`，以及 `tests/direct/trace/test_trace_event_alignment.py`、`test_trace_parse.py`、`test_trace_render.py`。
- 新增调用示范：`tests/mcpclient/memlab_tool/test_dream_facade.py`、`tests/harness/run/test_dream_after_run.py`、`tests/evals/test_memlab_dream_isolation.py`。

回退方式：将 Pokemon `dream.mode` 设回 `off`，恢复实验实例的 Memlab 覆盖为 `inject_index=false`，再移除新增接线。默认生产数据不接受此实验作业；实验只用隔离实例，因此不需要回退生产 Memlab 笔记。`index.md` 仍由 Memlab 重建，不能手工回退。代码数据格式一旦变更，按项目不兼容旧数据规则处理。

前置与限制：

1. **959 前置**：Wiki 页路径、作用域选取/归属、跨 episode 合并边界由 959 决定。本设计不发明范围策略，也不以 `scopes=[]` 授权整库表示。959 未通过时 represent 只可用于 Memlab 独立 FakeLLM 能力测试，不可从宿主启动。
2. **费用边界**：当前 Memlab 只有服务实例累计 `spend_limit_usd`，没有 host 可设置的单 dream 费用契约；服务端按轮前检查，最后一轮可超出阈值。实验开始前需用最大 episode/scopes 数、一次 conflict 重试和已批准的 per-service 上限计算预算。若项目要求硬性单 dream 上限，先由 Memlab 提供累计预算契约，Pokemon 不自行模拟一个不能强制的“硬上限”。
3. **运行配置未核实**：本次只读源代码与仓库内配置模板；真实服务的启动配置未读取或探活。启用前应由服务拥有者确认实际 Memlab config 的 `agent.inject_index`、`llm.spend_limit_usd`、`agent.max_turns/max_tool_calls` 与 `llm.max_prompt_tokens`，并把脱敏后的有效值存入实验配置快照。
4. **最终 trace 定案**：本文件给出了可实现的字段草案，但 trace 落点与结构仍须与开发者讨论确认后才能实现或改动生产 trace。

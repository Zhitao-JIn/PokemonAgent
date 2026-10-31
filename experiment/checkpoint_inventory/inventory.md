# Checkpointer / 恢复体系盘点

> 只读盘点依据：`docs/checkpoint/intent.md`、`spec.md`、`plan.md`，`docs/eval/tiers.md`，`docs/eval/long_tasks/intent.md` 的“不做”节；结合当前代码与 `git grep`。行号以 2026-10-28 工作树为准。未执行代码测试。

## 1. 结论

规模为中等偏大：核心恢复实现集中在 6 个 checkpoint 模块，但 trace 血缘、运行配置、运行结果、评分、memory 管理接口和测试有横向耦合；可以按 5–6 个独立提交移除，不能安全地只删 `harness/checkpoint/` 后一次收尾，因为 `branch`、Langfuse 寻址和 memory 管理 Port 仍有外部消费点。主要风险是分支语义残留导致 scorer 选错线、历史 trace schema/校验器不同步、以及把启动 `.state` 与 checkpoint 世界快照一并删掉。

## 2. 分类表

### 删除

| 路径:行 | 作用 | 分类及处理 |
|---|---|---|
| `pokemon_agent/harness/checkpoint/__init__.py:1-30` | 统一导出存档、manifest、saver、恢复入口 | 删除：整个 checkpoint 包出口 |
| `pokemon_agent/harness/checkpoint/checkpointer.py:1-246` | 三级存档、manifest 生成、图状态定位、memory/world 快照、存档 trace 账 | 删除：只服务中途存档恢复 |
| `pokemon_agent/harness/checkpoint/restore.py:1-214` | 打开分支、恢复 world/memory/RunState、resume 图执行 | 删除：图内恢复主路径 |
| `pokemon_agent/harness/checkpoint/manifest.py:1-184` | manifest schema、兼容性校验、清单列表 | 删除：checkpoint 专用清单 |
| `pokemon_agent/harness/checkpoint/saver.py:1-74` | 构建 LangGraph sqlite saver 与反序列化白名单 | 删除：图状态持久化后端 |
| `pokemon_agent/harness/checkpoint/errors.py:1-26` | checkpoint 错误类型 | 删除：只供恢复栈使用 |
| `pokemon_agent/build.py:40,150-169` | 构建 saver、run 图挂 saver、CheckpointManager 实例 | 删除关联代码；但保留三图编译与 run 图调用，改为无 saver |
| `pokemon_agent/harness/run/run_graph.py:20,39-76` | run 图 compile 接收 `checkpointer` | 删除 saver 参数/依赖，普通 `graph.compile()` |
| `pokemon_agent/harness/run/act/__init__.py:48-70` | 读恢复计划、存 episode 档、选择 resume_episode | 删除恢复分支；保留普通 run_episode 与错误结算 |
| `pokemon_agent/harness/episode/episode_entry.py:2,97-123,138` | `resume_episode` 用 update_state + invoke(None) 恢复子图 | 删除该函数与导出；`begin_episode/run_episode/close` 保留 |
| `pokemon_agent/harness/task/task_entry.py:34-48` | begin_task 前保存 task 档 | 删除存档调用；开局账与初态装配保留 |
| `pokemon_agent/harness/run/run_entry.py:177-178,207-210,268-294` | checkpoint_only、run 存档、按 thread 恢复 invoke/durability | 删除 checkpoint_only 与存档依赖；普通启动仍 reset 后进图 |
| `pokemon_agent/harness/run/harness.py:79,96-108` | `RunHarness.run` 暴露 checkpoint_only | 删除参数与传递 |
| `pokemon_agent/harness/run/runtime.py:58,106`、`pokemon_agent/harness/episode/episode_runtime.py:66,118`、`pokemon_agent/harness/task/task_runtime.py:45,96` | 三层 runtime 注入 Checkpointer | 删除字段与类型引用 |
| `pokemon_agent/schemas/harness/domain/checkpoint*.py`（以 `git grep CheckpointMark/CheckpointManifest` 定位） | 存档标记/manifest 跨层数据模型 | 删除 checkpoint-only schema；检查 `schemas/harness/domain/__init__.py` 导出 |
| `pokemon_agent/schemas/harness/domain/trace_kind.py:146-150`、`pokemon_agent/direct/trace/__init__.py:115-117`、`pokemon_agent/direct/trace/render.py:1039-1080` | checkpoint_save/restore/error 账类型及渲染 | 删除这三类账与映射 |
| `pokemon_agent/direct/trace/lineage.py:1-110`、`pokemon_agent/trace/langfuse_trace.py:21-31,234+` | 从 save/restore 推导分叉血缘、为恢复线伪造 Langfuse 锚点 | 删除：恢复线血缘功能；普通 Langfuse span 结构需保留 |
| `pokemon_agent/mcpclient/memory_local.py:1-17,88-105`、`pokemon_agent/mcpclient/memory_tool.py:24-100`、`pokemon_agent/mcp_servers/memory_server.py:60-66,115-153` | checkpoint 管理用 snapshot/restore MCP 能力与 admin 开关 | 删除管理端点及只为它们的信封/异常/注册；若 MemoryStore 的通用 snapshot/restore 另无调用者，可同步删除，否则先单独审计 |
| `pokemon_agent/schemas/harness/communication/FromHarnessToMemoryTool*Snapshot*`、`*Restore*` | snapshot/restore MCP 请求响应信封 | 删除：只供 checkpoint 管理面 |
| `evals/agent_short_goal_run/solver/runner/one.py:4-5,100-105` 与 `evals/common/overlay.py:38-52` | 为样本写 checkpoint 目录与运行线配置 | 删除 overlay 的 checkpoint 路径；以普通 trace/memory/work 路径仍需要的字段为准 |
| `evals/agent_short_goal_run/scorer/stream.py:1-4,78-107` | local 通过 checkpoint_restore 自动猜 branch，Langfuse 用 `(run_id, branch)` 定址 | 自动恢复线检测删除；普通样本按单一 `main` 读账，路径见“需要改” |
| `tests/harness/checkpoint/test_checkpoint_restore.py:1-235`（3 tests） | 三级存档、跨分支恢复与图续跑 | 删除：纯恢复测试，且当前硬 skip |
| `tests/harness/checkpoint/test_restore_empty_plan.py:1-64`（1 test） | 空计划下 open_branch 与恢复 reset | 删除：纯恢复测试 |
| `tests/harness/checkpoint/test_schema_compatibility.py:1-61`（2 tests） | manifest 状态 schema 拒绝/读取 | 删除：纯 manifest 测试 |
| `tests/direct/trace/test_trace_branch.py:1-100` | trace 血缘与分支图 | 删除 checkpoint 血缘后删此专测；trace 普通筛选覆盖另留 |
| `tests/trace/langfuse/test_langfuse_trace.py:494-700`（其中恢复分支用例） | Langfuse 恢复父锚、伪造祖先与分支读取 | 删除这些 checkpoint 专属用例；前半普通层级 span 用例保留 |
| `tests/trace/langfuse/test_langfuse_seed.py:1-60` | 以 `(run_id, branch)` 生成 Langfuse trace id | 若 execution identity 统一成 run_id，删除/改成仅 run_id 的寻址测试 |
| `tests/mcp_servers/test_mcp_memory_e2e.py:217-226`、`tests/mcpclient/memory_tool/test_memory_admin_validation.py:90-280`、`test_memory_mcp_only.py:55-65` | admin snapshot/restore MCP 契约与 roundtrip | 删除 checkpoint 管理面相关测试；Store 通用 snapshot 算法测试需评估是否继续支持 |
| `docs/checkpoint/`（intent/spec/plan/plan-v1/p0-findings 等） | 旧中途恢复设计与实施记录 | 按用户指定删除整目录，历史由 git 保留 |
| `docs/spec/checkpoint/`（若存在）、`experiment/real_check/check_checkpoint.py` | checkpoint spec 索引与真实恢复核验 | 删除并清理 spec 索引/real_check 注册 |

### 保留

| 路径:行 | 作用 | 分类及处理 |
|---|---|---|
| `pokemon_agent/harness/run/run_entry.py:190-206` | 每次新 run reset 世界一次，world 默认/显式 start state 在此前配置 | 保留：启动时世界起点语义，不依赖图内恢复 |
| `pokemon_agent/mcpclient/world_tool.py:119-133,197-226` | reset 的 `state_base64` 起点及 world save/load 状态传输 | 保留启动 `.state` 加载（`use_start_state`/reset）；checkpoint 额外的 save/load 调用可删，接口可否缩减需按其它使用审计 |
| `pokemon_agent/mcp_servers/world_server.py:138-172,217-222` | world reset 可选 state bytes，另有运行时 save/load | 保留 reset 的 `state_base64`；save/load 若只用于 checkpoint 则删除，不与启动 reset 混同 |
| `evals/agent_short_goal_run/dataset/schemas.py:16-22` | 样本 start 声明 archive/state、source_state 与 SHA256 | 保留路径与哈希校验；`archive` 是历史兼容值，可在后续数据格式清理中移除，但不等于 checkpoint manifest |
| `evals/agent_short_goal_run/dataset/loader.py:68-88,119-123` | 加载样本、验证 `.state` 文件存在与哈希 | 保留：启动世界样本完整性校验 |
| `evals/agent_short_goal_run/solver/runner/one.py:109-115` | `game.use_start_state(state_path)` 后由 harness 启动 | 保留：样本 `.state` 启动恢复 |
| `evals/agent_short_goal_run/dataset/v20261028_mid/samples.jsonl:1-5` 及其余 5 条 | 中期 `start.kind=state` 样本 | 保留：当前 5 条直接 state 样本与 source hash |
| `evals/common/overlay.py:38-52` 的 `paths.trace/memory` | 每样本隔离落盘路径 | 保留；`paths.checkpoint` 子项删除 |
| `evals/common/capture_control.py:16-56`、`tests/evals/test_capture_control.py:37-104` | 采集批次 worker 停止后重新启动、新 attempt 继续剩余样本 | 保留：这是评测批次控制/重跑，不是恢复 harness 图状态 |
| `pokemon_agent/harness/run/perceive/read_plan_context.py:50-70` | `_read_run_index` 从当前 memory store 读取其他 run 的 RunMemory，过滤本 run | 保留：只依赖 recall 结果与 run_id；种子目录复制到新 memory 根即可，不查 checkpoint |
| `evals/agent_short_goal_run/solver/solver.py` memory 服务临时根准备（配合 `eval_services.py`） | 每样本构建隔离 memory 根与清理 | 保留并扩展 seed-copy：评测前把 frozen memory 复制进去即可 |

### 需要改

| 路径:行 | 作用 | 分类及建议 |
|---|---|---|
| `pokemon_agent/settings/schema/deployment.py:12-17,26-27,32-35` 与 `settings/default.json` | run.branch、checkpoint.enabled、paths.checkpoint 配置 | 改：移除 checkpoint 节/路径；branch 是否改成常量或删字段，取决于是否仍支持同一 run_id 多次独立尝试 |
| `pokemon_agent/schemas/harness/domain/run_io.py:51-79` | RunResult 含 branch 与运行统计 | 改：去掉恢复执行线字段；仅当 trace/scorer 仍需以 attempt 标识读取时保留等价字段 |
| `pokemon_agent/harness/run/run_state.py:55-59` | RunState 含 branch | 改：图状态不再分叉，branch 可删；trace 的 `run_id` 仍保留 |
| `pokemon_agent/direct/trace/__init__.py`（`_stamp_meta`）及 `schemas/harness/domain/trace_meta.py` | trace meta 必须含 branch、由 tool 盖章 | 改：单执行线语义可把 branch 固定为 `main` 或移除键；trace 的 replay/审计协议需同步 |
| `evals/agent_short_goal_run/scorer/stream.py:71-107` | local 自动检测恢复线；Langfuse 按 run_id+branch 寻址 | 改：固定 main 后 scorer 不再扫 restore 账；Langfuse 是否仍需显式 run_id 来区分不同 trace |
| `evals/agent_short_goal_run/solver/runner/one.py:100-105,146,179-182`、`solver/record.py:8-32` | 为 scorer 保存 branch 与 config overlay | 改：固定 main 后可取消持久化 branch；若 Langfuse trace id 保留 run_id 单键则 run_id 仍传递 |
| `evals/common/overlay.py:38-52` | paths 含 checkpoint 目录，另有 run.branch | 改：去掉 checkpoint 路径，移除或固定 branch |
| `pokemon_agent/direct/trace/lineage.py` 消费点 `TraceTool.read_events` | 从恢复账拼祖先线 | 删除 lineage 本体；普通 `read_events(meta=...)` 的等值筛选保留 |
| `pokemon_agent/mcpclient/memory_tool.py` / `memory/ports.py` / store 的 snapshot/restore | 服务端管理 API 与独立 store 算法耦合 | 改：删除服务面 checkpoint endpoints；store 层 snapshot/restore 是否一并删需查非 MCP 调用者，长期 seed copy 不需要它 |
| `AGENTS.md:223-225,277,298-299,428,488`、`docs/ROADMAP.md:201,229-244`、`pyproject.toml/uv.lock` | 规范仍描述 checkpoint、branch、admin restore、H9/F5；LangGraph saver 依赖 | 改：同步删除过时架构说明与依赖；H9 标注取消，F5 若失败片段改用 `.state` + 初始条件应重写目标 |
| `docs/spec/trace/*`、`docs/spec/DATAFLOW.md`、`docs/mcp/memory-admin-spec.md`、`docs/eval/*` | trace 事件/branch/admin API/eval scorer 设计说明 | 改：同步删除 event 与恢复分支；保留启动 `.state` 与评测批次重跑定义 |
| `pokemon_agent/build.py` 与图节点签名 | 装配依赖 `Checkpointer` 并注入三个 runtime，run graph compile 收 saver | 改：删 `Checkpointer` 构建与 runtime 参数；run graph compile 无参数；run.act/task begin 删除存档分支，episode entry 删除 resume 函数 |

## 3. 六个问题

### (1) `start.kind` 是否只有 state？

不是。`SampleStart.kind` 当前允许 `archive` 与 `state`（`evals/agent_short_goal_run/dataset/schemas.py:16-22`）。检索现有 `agent_short_goal_run/dataset/*/samples.jsonl`：40 条 archive（`v20261021_retest5` 15 条、`v20261028_short_frozen` 25 条），5 条 state（`v20261028_mid` 5 条）。没有 archive 文件格式的 checkpoint 加载路径：solver 对两类都按 `source_state` 读取 `.state` 并核哈希（`one.py:109-115`、loader `_validate_start`）。因此 `archive` 是旧字段/枚举残留，不是中途恢复；不能因删 checkpoint 一并误删 `.state` 流程。`world_script_execute`、frames 等其它评测也有 `.state` 数据，但不使用此 `SampleStart` 契约。

### (2) 移除后 trace `branch` 是否必要？所有执行线恒 main 吗？

在新运行模型下每次 `RunHarness.run` 都从启动态 reset 并新建一次 run，没有恢复产生的子执行线，所以**单个 run 的执行线恒为 main**。但“仓库所有运行记录恒为 main”并不成立：同一 run_id 的并发/重复写入、Langfuse 历史 trace、评测采集 worker 的 attempt、以及旧 trace 都可能有非 main 标识。建议新写 trace 固定 main，完成旧结果读写迁移/兼容决策后再从 schema 去 branch；`RunResult.branch` 与 scorer 的恢复自动检测应先拆。若 `run_id` 每次执行唯一，Langfuse 寻址可缩成 run_id；目前 sample run id 带 epoch，但 branch 可能被用作尝试隔离，需明确 attempt 身份策略。

### (3) 纯恢复测试多少？测试计数预估减少多少？

严格只算 checkpoint 专属测试文件：6 个函数（`tests/harness/checkpoint/test_checkpoint_restore.py` 3、`test_restore_empty_plan.py` 1、`test_schema_compatibility.py` 2），另 `tests/direct/trace/test_trace_branch.py` 共 3 个血缘测试；合计至少 9 个。Langfuse 测试文件 494–700 的恢复线相关用例也应删除，此外 memory admin 的 restore 用例分散在 3 个文件；`test_memory_admin_validation.py` 中普通 recall/memorize/admin-disabled 混测，不宜整个删文件。粗估第一阶段 pytest 收缩约 15–25 条（checkpoint 9 + Langfuse 恢复专用约 5–7 + MCP restore 路径约 4–8），具体总量取决于将 memory store roundtrip、branch seed、trace metadata 契约一并移除的范围。**测试不能直接对应所有代码行**；`tests/memory/store/test_store_snapshot_restore.py` 测的是 store API/zip 安全语义，需先判定 snapshot/restore 是否仍保留。

### (4) `capture_control.py` resume 是什么？

它是评测采集批次重跑：worker 停止/失败后重新启动，生成新 token/attempt，续跑未完成样本并保留已有输出（`evals/common/capture_control.py:16-56`；测试 `tests/evals/test_capture_control.py`）。不是 harness 的图状态恢复，保留。

### (5) 删除 checkpoint 包会影响 build、图节点与接口哪些？

`pokemon_agent/build.py` 删除 `Checkpointer/build_saver` import、checkpoint 路径解析、saver build、`compile_run_graph(checkpointer=...)`，三个 runtime 不再收 `checkpointer`。`run_graph.compile_run_graph` 变无参。`run_entry.new_run` 删除 `checkpoint_only` 与 run save；`invoke_run` 不再用 thread_id/get_state/durability（图内照常一次 invoke）。`run.act` 删除 take_resume/save 与 `resume_episode` 分支；`episode_entry.resume_episode` 删除；`task_entry.begin_task` 删除 task save。`RunHarness.run` 去掉 `checkpoint_only`。`RunResult`、`RunState`、trace meta/TraceTool/TracePort 中 branch 是跨层签名影响，不应漏在“包删除”之外。

### (6) 第二个 run 全新启动要什么？`_read_run_index` 是否独立？

把 run 1 冻结 memory 目录复制进新 memory server 的根目录，run 2 按 `.state` 调 `use_start_state`，再走普通 `harness.run` 即可；长期 intent 中 seed 根复制和 hash 校验是评测侧新增工作，不要求恢复整库快照。`_read_run_index` (`pokemon_agent/harness/run/perceive/read_plan_context.py:50-70`) 走 `runtime.memory.recall`，把返回记录解成 `RunMemory` 并滤掉 `run_id == state.run_id`；它不访问 checkpoint、manifest、snapshot/restore。只要 seed 目录中的 RunMemory 文件和索引能被正常 store 启动读取，就能形成跨 run 索引。

## 4. 建议的移除分步

1. **切断运行路径与配置**：先删 build/checkpointer 装配、三个 runtime 字段、run/task save、episode resume、checkpoint_only、run graph saver 参数；移除 checkpoint settings 与 LangGraph saver 依赖。验收：普通 FakeWorld/FakeLLM 与真实启动装配路径都无 checkpoint imports；新 run 每次仅 reset 后从 begin 进入，所有 trace 步骤仍产出。
2. **收窄 trace 协议**：删 checkpoint TraceKind、render、trace lineage 与 Langfuse 恢复祖先锚；更新 node_io/事件白名单与 trace docs。验收：普通 main 线 trace 写读与 review/scorer 查询完整，trace 中不再定义 save/restore/error 三种 checkpoint kind。
3. **明确单执行线身份并改 scorer**：RunState/RunResult/settings/trace meta/overlay/record 移除 branch，或先统一 main 后留兼容字段一阶段；RunStream 不再按 restore 账自动探测。验收：local 和 Langfuse 对同一 run_id 读到唯一完整事件流，含多 run 共享 local trace 根时不串账。
4. **移除 checkpoint memory 管理面**：删 MCP snapshot/restore 工具、信封、admin enable 开关及其专属测试；另决定 store 层通用 zip snapshot/restore 是否保留。验收：默认 MCP registry 只暴露 recall/memorize；种子目录复制后服务能读出 RunMemory index。
5. **清理评测与启动数据边界**：去掉 eval checkpoint overlay/work 子目录与 scorer restore 假设；保留 `.state` source/hash/start 流程，另清理旧 `archive` 名称需独立数据格式变更。验收：40 archive 与 5 state 样本按其 `.state` 正常校验启动；run 2 复制 seed 后 `_read_run_index` 可见 run 1 记录。
6. **删文档/测试/旧产物约定**：删除 `docs/checkpoint/`、恢复核验脚本与 checkpoint 专属测试，改 AGENTS/ROADMAP/spec/MCP/eval 文档和忽略项。验收：`git grep -i checkpoint` 只命中历史 CHANGELOG（若历史保留）及明确说明；无生产代码/活文档引用恢复 API；test collection 减少项与删除清单一致。

## 5. 与指示有出入处

- 指示中的 `start.kind=state` 是启动时世界状态；当前契约还允许 `archive`，但 40 条 archive 样本仍指向 `.state` 文件，并非 checkpoint archive。
- `memory restore 管理接口` 与 `memory store snapshot/restore` 算法层次不同：前者是 checkpoint 专用 MCP admin 面；后者是通用存储实现且有独立 roundtrip/安全测试，是否整块删除需在移除 spec 中明确。
- “所有执行线恒为 main”只对新建 run 的单条执行内部成立；同一 run_id 多次 attempt、旧数据以及当前 Langfuse 定址仍使用 branch，故应迁移后再删除字段。
- 当前 workspace 在本任务开始前已有 `CHANGELOG.md`、`docs/ROADMAP.md` 修改及多个未跟踪项；本盘点未编辑或覆盖这些既有变更。

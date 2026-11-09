# 全项目逐模块审查（2026-11-09）

范围：`pokemon_agent/` 各子包，按依赖从底到顶：settings → schemas → trace → memory → world/MCP → prompt → brain → direct → harness → reviewer。
审查规则见 `docs/audit/review_rules.md`。本文只记录发现与建议，不含修改；每条修复须另行立项（intent/spec/plan）后派工。

标记：🔴 违反已定原则 / 正确性问题　🟡 死代码 / 冗余　⚪ 小问题

## 优先级总表

### P0 正确性（会产生错误结果或卡死）

| # | 问题 | 节 |
|---|---|---|
| 1 | 记录身份由固定 `run.run_id="local"` 派生，生产 memory 根共享 → 第二次 run 新记忆被判 `existing` 丢弃、补读到旧 run 记忆、act 步号断言失败 | §4 §9 |
| 2 | harness 从 trace 读回状态（task 出错键数、run judge 的 RAM 观测、复核依据、RunResult 聚合）；Langfuse 后端最终一致时静默缺条 | §3 §9 |
| 3 | 模型请求超时后孤儿线程占满 8 个 worker，后续健康请求连环超时 | §7 |
| 4 | choose 多段输出被 harness 静默截成首键，与 `_normalize` 多段规则矛盾 | §8 §9 |
| 5 | 截断只在 choose / select_expansion 检查，其余方法记成 ParseFailure；截断后原参数重试 | §7 §8 |
| 6 | world settle 两套实现、server 丢弃 `settled`；reset 与 load_state 对同一 .state 差一帧 | §5 |
| 6a | MCP 客户端超时不取消远端调用，world 脚本超时后仍在推进模拟器 | §11 |
| 6b | 异常原文写进记忆、再作为模型输入 | §11 |

### P1 违反已定原则

| # | 问题 | 节 |
|---|---|---|
| 7 | P-2 未执行：旧 prompt 版本、旧字段、`extra="allow"`、旧 kind 别名、旧账渲染分支、解析失败静默跳过（schemas / trace / memory / direct / prompt 多处） | §0 §2 §3 §4 §6 §8 |
| 8 | 隐式缺省与回退：retrieve 继承 plan、summary/plan 回退 judge、各处 `root=None`/registry None/timeout 默认值 | §1 §3 §4 §6 §7 §8 |
| 9 | 配置旁路环境变量：`POKEMON_EVAL_MEMORY_SPACE`、`EXECUTOR_BRIDGE_*`、`MCP_WORLD_CLIENT_ID` | §1 §5 §7 |
| 10 | 掩码在客户端重算（应只由 world 产出） | §5 |
| 11 | 运行期可写知识库（`memorize kind=knowledge` + `StoreKnowledge`） | §2 §4 |
| 12 | 展示措辞在 Python 里（`render_budgets`、harness 兜底 headline）；trace 内部 id 进 judge prompt | §6 §9 |
| 13 | ActMemory 观测双轨 + 四份观测形状副本 | §2 §4 §6 |
| 13a | harness 解析 MCP 原始 `CallToolResult`；trace 请求为几十个可选字段的万能信封 | §11 |
| 13b | summary 解析宽容、失败不留原因；world 侧 `serialize_incremental` 旧数据兼容 | §11 |

### P2 性能

| # | 问题 | 节 |
|---|---|---|
| 14 | memory 每写一条全量重写含全库分词语料的 index.json（O(N²)） | §4 |
| 15 | index/expand 为目录行整份读 ActMemory（含 base64 截图）；child_count 读全部子记录 | §4 |
| 16 | LocalTrace 每次读全量扫平铺目录 | §3 |
| 17a | 每次 MCP 调用新建 HTTP 会话并握手 | §11 |
| 17 | 每键 3–4 次完整感知（PNG 编码）；gateway 每次渲染重算源文件 hash；每条调用账重复存 base64 图 | §5 §6 §7 |

### P3 死代码与清理

verify 整条链；`render_history` / `history()` 平行渲染；16 个旧 memory 信封；evolve / Reset；作废桩文件（goal_entry、task_entry、brain task.py）；`first_sentence`；`delete_many`；`perception_max_retries`、`vision_dump_dir`；空包；仓库根杂物；脚本 MCP 签名两份真源；过期文档（见各节 ⚪）。

---

## 0. 跨模块

- 🔴 **旧 prompt 版本未删**（P-2 / ROADMAP CP5 未执行）：decide_action v12–v19、decompose v11–v17、judge_success v11–v16、summarize v8–v10、summarize_task v9–v12、summarize_run v7–v8、run_plan v10–v11、select_expansion v1–v2、memory_records v5–v7、prompt_layout v2–v5、script_signature v1–v3、task_frame v1–v2 中仅最后一版激活。
- 🟡 **verify 整条链为死代码**（verify 已并入 summarize）：`Brain.verify`、`BrainTool.verify`（direct/brain_tool.py:642）、`VerifyVerdict`、`FromHarnessToBrainToolVerifyReq`、prompt `verify/v4` 与 registry 条目、trace `VERIFY_CALL` / `VERIFY_VERDICT` 及渲染、`brain/errors.py` 的 `source="verify"`、`harness/budget_nodes.py:40` 映射、`scripts/token_usage_by_provider.py` 的 verify 行。
- 🟡 **空包**：`pokemon_agent/agent_reviewer/`、`pokemon_agent/review_backend/`。
- ⚪ **仓库根杂物**：`_probe_*.xml`、`_state_save_test_*`、`_main_cp4_world_junit.xml`、`_tmp_patch/`、`_to_delete/`、`eval_assets_pack*`（目录 + zip 各两份）、`base.log`、`.tmp/`。`runs_root: "."` 使 `tracelog/`、`memory/`、`config_snapshots/` 直接落在根目录。

## 1. settings

- 🔴 **隐式兜底**（违反“值从哪来只看配置文件”）：
  - `ModelsConfig.inherit_retrieve_from_plan`：未写 `retrieve` 时静默复制 plan 链路。当前 config.json 未写 retrieve → select_expansion 实际用 deepseek-flash 且 thinking=on。
  - `ModelLink.thinking=False`、`cache_marker=None` 有默认值，与 AppConfig“零缺省”矛盾。
- 🔴 **绕过 settings 的环境变量**（第三配置来源，loader 文档“无环境变量”不成立）：
  - `POKEMON_EVAL_MEMORY_SPACE`（mcpclient/memory_local.py:62）——生产代码读评测专用变量。
  - `EXECUTOR_BRIDGE_DIR` / `EXECUTOR_BRIDGE_TIMEOUT_S`（brain/providers.py:993）。
- 🔴 **与 MCP-only 不一致**：`services.memory_server_url` / `world_server_url` 允许 None，基础 config.json 为 null，默认配置不可运行，build 时才报错。应改为必填，加载即校验。
- 🟡 **死字段**：`retry.perception_max_retries`（无读取方）；`debug.vision_dump_dir`（视觉感知已删，需确认 providers 是否仍送图，不送则连同落图逻辑删除）；`ThinkingNode` 中 `episode.verify`、`task.verify`。
- 🟡 **评测配置漏进主配置**：`retry.eval_grader_format_attempts`、`loop.eval_freeze_run_plan` / `eval_freeze_episode_plan`。`eval` 段本是 evals 自管透传，建议收拢。
- ⚪ `PromptSection.registry` 无 min_length、不校验文件存在；models.py 模块文档写“四个位置”，实际五条链路。

## 2. schemas

- 🟡 **旧版 memory 接口信封整批未用**（已被 recall / memorize 两口取代，全仓零引用，只剩 `__init__` re-export）：`FromHarnessToMemoryTool` 下的 `QueryActMemories*`、`QueryRecentActMemories*`、`QueryTaskMemories*`、`QueryEpisodeSummaries*`、`QueryKnowledge*`、`StoreActMemory*`、`StoreTaskMemory*`、`StoreEpisodeSummary*`、`StoreKnowledge*`（共 16 个类）。其中 `StoreKnowledge` 与“knowledge_memory 只由人维护”的决定直接冲突。
- 🟡 **零调用的 world 信封**：`FromHarnessToGameToolResetReq`（零引用）；`FromHarnessToGameToolEvolveReq` 只出现在 `direct/interface/ports.py`，MCP 实现 `world_tool.evolve` 直接抛错“全仓零调用方”——端口、信封、实现三处一起删。
- 🟡 **verify 信封**：`FromHarnessToBrainToolVerifyReq/Resp`（见 §0）。
- 🟡 **作废桩文件**：`harness/domain/goal_entry.py`、`task_entry.py` 内容只有一行“Obsolete module retained for user cleanup”。
- 🟡 **死函数**：`memory/datastore/index_text.py::first_sentence` 零调用（B16 已定索引由 LLM 产出、不回退首句），整文件可删。
- 🔴 **ActMemory 里的旧数据兼容逻辑**（违反 P-2）：
  - `Observation.Facts` 用 `extra="allow"`，注释写明“冻结旧键和未知额外事实通过 extra 原样读入”。
  - `serialize_incremental` 专门把“旧快照未提供的增量字段”从序列化结果里剔除；`terrain_visible` 字段注释为“旧投影是否显示地形图”。prompt `memory_records/v5`、`task_frame/v1–v2` 靠 `model_fields_set` 判断新旧——旧版本删除后这套机制整体可删。
  - `scene` 注释“这一字段之前写下的记录为空”；`task_id` / `task_goal_id` / `run_id` 默认 `""`。TaskMemory、EpisodeMemory 同样大量 `default=""` / `default_factory=list`，属于给旧记录兜底的缺省，应改为必填。
- 🔴 **ActMemory 观测双轨**：`before` / `after`（含旧 `facts` 容器 + 新增 `ram` / `facing_object` / `settled`）与 step-observation 引入的 `observations: list[SnapshotStep]` 并存，同一信息存两份；`outcome` 直接存 MCP 信封 `CallToolResult`。需按 step-observation 设计确定唯一来源后收敛。
- ⚪ **文档过期**：`SNAPSHOT_BLIND` 注释写“这两项”实际只有一项；`before_frame` 注释仍提 `verify_steps` 与“感知失败”（视觉时代）；`schemas/harness/__init__.py` 引用已不存在的 `tools/` 目录，并夹杂 0913/0914 等历史叙事。
- ⚪ **归属**：`Reflector` 不调模型、只机械组装 ActMemory，却放在 `direct/brain_tool.py`，信封也叫 `FromHarnessToBrainToolReflectReq`；`ModelCall` 住在 `harness/communication` 却被 brain 层引用。

## 3. trace

- 🔴 **harness 把 trace 当状态源读**（设计缺陷，最重要）。trace 应是观测/审计账本，但以下控制逻辑依赖读回 trace：
  - `harness/episode/act/settle_task_error.py`：task 出错时 `steps_used` 靠数 trace 里的 `act_call` 条数，决定下一个 task 的键号基数。
  - `harness/run/review_and_judge/review_and_judge.py:136`：run 层 judge 的 `ram_observations` 从整 run trace 里抽。
  - `harness/run/run_entry.py:197`：`RunResult` 的 usage / 墙钟 / 边界聚合读 trace。
  - `harness/reviewing.py:85`：复核素材读 trace。
  后果：① `TracePort` 契约明写 Langfuse 实现“最终一致、append 后不保证立刻可读”，`trace.backend=langfuse` 时这些计数与判定素材会静默缺条；② 关掉或换掉 trace 会改变 agent 行为，违背“trace 不参与控制”的方向（checkpointer 与 trace 解耦时已定过一次）。建议：键数、RAM 观测进 State / 记忆；usage 聚合由 harness 在调用处累加；trace 只供 reviewer、评测打分与人工排查读取。
- 🔴 **LocalTrace 读放大**：全平铺单目录、不按 run 分层、无索引，`read_events` 每次全量扫盘并逐个解析 JSON，再按 meta 过滤。上面几处在 run 内调用，代价随落盘根下**所有历史 run** 的事件总数线性增长。若保留“run 内读 trace”，至少要按 run_id 分目录；更好的是按上一条移除 run 内读取。
- 🔴 **`seq` 只在进程内单调**：world server、reviewer 是独立进程，若它们也写同一落盘根，同刻 `ended_at` 的跨进程事件次序不确定（文档自己承认“同刻仍可能平局”）。需确认写入方是否只有 harness 进程；若是，在契约里写死“单写者”。
- 🔴 **旧格式兼容残留**（P-2）：`_Event` 用 `extra="allow"`，文档称“盘上可能躺着老 json，读端要能一眼看出旧格式”；`_scan_events` 静默跳过解析失败的文件（“旧格式文件解析失败是预期内的”）。按 P-2 旧数据应被删除，解析失败应报错而不是静默少一条——残留的半写文件已由原子写排除。
- 🟡 **`EventType.VIEW`** 注释仍是“世界帧（视觉）”，视觉感知已删；`render.py:485` 仍在产出 `SENSE_FRAME`，需确认是否还有读者。
- ⚪ **隐式缺省**：`LocalTrace(root=None)` 回落到启动目录 `tracelog/`，与“值从哪来只看配置”不符；生产总是显式传入，可去掉缺省。
- ⚪ **文档**：整个包大半篇幅是 0913/0914/0928 的变更史（“已删的三件”“搬走的几件”），应进 changelog；`interface/__init__.py` 写“九属性”，其余处写“八样”；`store.py` 写“本项目跑 3.12”，CI 定的是 3.11；`review_and_judge.py` 注释仍写排序键 `(ts, uuid)`。

## 4. memory（含 mcp_servers/memory_server、mcpclient/memory_*）

- 🔴 **记录身份不唯一，跨 run 会串库**（正确性，最重要）。`run_id` 取自配置 `run.run_id`（当前固定为 `"local"`）；`episode_id = f"{run_id}-ep{n}"`、`task_id = f"{episode_id}-task{n}"`；生产 memory 根是全仓共享的 `memory/`，不按 run 分层。同一配置跑第二次时：
  - `memorize` 对 run/episode/task 按 `{kind}_id` 全局判重 → 新记忆被当作 `existing` 静默丢弃；`absorb_task` 随后“按 task_id 从库里补读”，读到的是**上一次 run** 的记忆。
  - act 记忆的 `_check_step_monotonic` 拿新 run 的 step 0 对比旧 run 的最大 step → AssertionError。
  - `index({"run_id": "local"})` / `{"episode_id": ...}` 把新旧 run 的子节点混在一起。
  评测每样本用临时 memory 根所以没暴露。建议：run_id 由 harness 每次生成（或配置值 + 启动时间戳），并在 build 时断言 memory 根里不存在同名 run；判重键改为 `(run_id, episode_id, task_id)` 全路径。（需先确认本地生产启动前是否手动清库。）
- 🔴 **写放大 O(N²)**：`LocalMemoryStore.put` 每写一条都全量重写 `index.json`，而 index 里除倒排外还持久化了**全库分词语料** `corpus` 与 mtime/hash 表。act 记忆一键一条且跨 run 累积，单次写的代价随库内条数线性增长。docstring 的前提“单文件夹千级记录、几百 KB”对 step_memory 不成立。建议：act/task 这种 append-only、不做语义检索的 kind 改为追加式索引（或按 run 分目录），`corpus` 拆成独立 sidecar。
- 🔴 **index/expand 读放大**：
  - `index({"task_id": …})` 对 act 用 `get_many` 把每条 ActMemory 整份读进来——payload 里含 `before_frame` / `after_frame` 两张 base64 PNG 和逐键观测，只为生成一行目录。
  - `_child_count` 为算一个数字把所有子记录整份读一遍；`expand` 每个 id 依次在 4 个 store 里查，每次都先 `refresh_changed()`（md 类会 stat 全部文件）。
  建议：目录行所需字段放进 metadata 或单独的轻量 index 字段；child_count 用 `filter` 计数即可，不必 `get_many`。
- 🔴 **静默丢记录**：`index()` 遇到解析失败的记录只 log warning 并跳过（`unparsable_counts`），agent 看到的记忆树会悄悄少节点。按 P-2，旧格式应被删除，解析失败应报错。
- 🔴 **运行期可写知识库**：`memorize` 支持 `kind="knowledge"`（`_memorize_knowledge`），并经 MCP 暴露。与“knowledge_memory 只由人维护、运行期不写”的决定冲突；全仓无调用方，连同 `StoreKnowledge*` 信封一起删。
- 🟡 **重复计算**：`rank()` 遇到缺向量的候选时先 `embed` 一次，又调 `_put_vector` 再 `embed` 一次。
- 🟡 **三套相同的数据形状**：`memory/changes.py` 自定义了 `Place` / `FacingObject` / `Ram` / `Change`，与 `schemas/memory/datastore/act_memory.py` 的 `SnapshotPlace` / `SnapshotFacingObject` / `SnapshotRam` / `ObservationChange` 以及 `fact.py` 重复；`_snapshot` 同时兼容“完整观察”和“紧凑观察”两种输入（`data.get("scene") or facts.get("scene")`），是 §2 观测双轨的连带后果。
- 🟡 **死接口**：`MemoryStorePort.delete_many` 文档自己写着“当前没有生产代码调用”。
- ⚪ **并发**：memory server 只给 `memorize` 加了 `_lock`，但 `index` / `expand` / `recall` 也会写盘（`refresh_changed` 重写索引、`rank` 追加向量与语料）。若 FastMCP 并发执行同步工具则有竞态；若串行执行，这把锁多余。需确认后统一。
- ⚪ **评测代码混在生产 server 里**：`--eval-spaces`、`x-eval-space` 头、`POKEMON_EVAL_CONTROL_SECRET` 都在 `memory_server.py` / `memory_local.py` 里（另见 §1 环境变量）。
- ⚪ **隐式缺省与过期文档**：`LocalMemoryStore` / `MemoryCapability` 的 `root=None` 回落到启动目录、`fuse_multiplier=3` / `fuse_floor=10` 有默认值（生产已从配置传入）；MCP `recall` 的 `limit` 默认 8，与配置 `memory.recall_limit` 并存；recall.py 与 memory_server.py 文档仍写“进程内模式与 server 模式共用”，进程内模式已删。

## 5. world（含 mcp_servers/world_*、mcpclient/world_tool、mcpclient/action_space）

- 🔴 **掩码在客户端重算**（违反“action-space mask 只由 world 产出”）：`WorldMcpTool.execute` 用 `mcpclient/action_space.action_space_for(req.observation, …)` 按调用方手里的观测再算一遍掩码做前置校验。虽然调的是同一个纯函数，但 harness 进程因此依赖 world 内部（`world.action_space`、`scripts.catalog`、`scripts.scenes`），而且校验依据的是“决策时的观测”而不是 server 的当前帧。建议：execute 直接交给 server，越界由 server 拒绝（step / 脚本 tool 里已有断言），删掉 `mcpclient/action_space.py`。
- 🔴 **settle 有两套实现，契约与实现不符**：`WorldPort.step(settle=True)` 的契约是“按完给世界演化时间再交回”，但 `PyBoyWorld.step` 完全忽略 `settle` 参数（注释“等待由调用方统一处理”）；真正的等待在 `world_server.step` 里另写一遍（`console.press` + `wait_settled`）。另外 server 丢掉了 `wait_settled` 的结果，超时没稳定（`settled=False`）不会报给客户端，只回 `moved`。建议：等待逻辑只留一处（放进 world），step 的返回带 `settled`。
- 🔴 **reset 与 load_state 差一帧**：`load_state` 契约明写“读档后不 tick，多推一帧会让恢复点偏离存档点”，`reset(start_state=…)` 读同一份字节后却 `_tick(1)`。评测起点走 reset，二者对同一份 .state 产生不同的起始帧。需定一个口径。
- 🔴 **单键的感知开销**：server `step` 为算 `moved` 前后各调一次完整 `perceive_task()`（每次都编码 PNG、读地形、读屏幕、读 RAM）；`PyBoyWorld.get_action_space` 也为拿 overlay 调完整 `perceive_task()`。harness 每步本身还要 perceive 一次，即一键约 3–4 次 PNG 编码。`moved` 只需读坐标，掩码只需读 scene/overlay。
- 🔴 **租约可绕过、不会过期**：`_take_lease(client_id=None)` 直接放行，所以不报 client_id 的调用者可以推进被别人持有租约的世界；持有者崩溃后租约永不释放，只能手动 `release_lease` 或重启 server。另外 `client_id` 缺省读环境变量 `MCP_WORLD_CLIENT_ID`（又一个配置旁路，见 §1）。
- 🟡 **脚本签名两份真源**：`mcp_servers/world_script_tools/*.py` 为 37 条脚本逐个手写 MCP tool 函数（参数 + 描述），与 `world/scripts/catalog.py` 的 `SCRIPT_SPECS` / `SCRIPT_DEFINITIONS` 重复；改脚本参数要改两处，漏改不报错。建议从 `SCRIPT_SPECS` 生成 tool。
- 🟡 **死代码**：`PyBoyWorld.evolve` 与 `world_tool.evolve`（后者直接抛错）；`catalog.py` 先定义 `SCRIPT_FUNCS` 再整体重新赋值为 `capture_script` 包装版，`run_script_by_name` 依赖调用时才查全局名，易误读。
- 🟡 **重叠待确认**：`world/scripts/shop.py`（地图流程 buy_item / sell_item）与 `world/scripts/scenes/shop.py`（接管场合 buy / sell / quit）两套买卖逻辑，register 注释说前者组合调用后者，但 `scripts/shop.py` 文档里描述的确认框代答 `shop_buy` / `shop_sell` 又是第三个名字，需梳理是否还有重复路径。
- ⚪ **WorldPort 协议泄漏**：server 的脚本与 settle 路径 `assert isinstance(_world, PyBoyWorld)`，协议对脚本层形同虚设；`save_state` 接收服务端文件路径，`load_state` / `reset` 接收字节，读写不对称。
- ⚪ **过期文档**：`world_port.py` 仍提“进程内模式下 `mcpclient/game_tools.py`”（文件已不存在）；`perceive_task` 文档说“屏上有字只给 screen，没字只给 walk_map”需对照现状；`readout.py` 写“只进 trace，不进 agent 输入（W2）”，与 step-observation（RAM 读数进观测）及 2026-11-04“RAM evaluation 字段对 judge 可见”冲突；`get_action_space` 客户端文档说“补按键说明、连按用法与地图规则”，实际原样返回。

## 6. prompt

registry / gateway 本身结构干净：启动时整表校验版本、hash、契约类型与片段组合环，渲染只走 gateway。问题集中在周边。

- 🔴 **`render_history` 是一条平行的死渲染路径**：每个 task 版本除 `assemble()` 外还导出 `history()`（部分还有 `goals()`），`direct/brain_tool.py` 每次调用都额外 `render_history(...)` 一遍交给 Brain；而 `Brain` 的文档自己写明这些素材“已经由调用方渲进 prompt 了，这里收下只为独立演进”，除个别非空断言外不使用。代价：
  - 每次模型调用多一次完整记录渲染；
  - 同一份材料两套渲染逻辑，违反“同名块共用一份组装逻辑”：`judge_success/v16` 的 prompt 走共享片段 `scope_material`，`history()` 却用自己的 `memory_blocks()`（L003–L008 标签与 `_records/_record` 在两处各写一份）。
  建议：删掉 `history()` / `goals()` / `render_history` 及 Brain 端对应参数，非空断言改到调用方。
- 🔴 **旧版本与旧字段**（同 §0，P-2 / CP5）：除旧版本目录外，按任务共用的 `params.py` 与 `prompt/records.py` 里仍有只供旧版本用的字段：`ActRecord.Observation.status`（CP6 已定 trace `status` 改为结构化 scene/overlay/place）、`ActRecord.result` 与 `dialog`（step-observation 已定移除，注释还写“旧记忆为空列表”）、`terrain_visible`，以及大量为旧记录兜底的 `default=""`。
- 🔴 **Python 里的展示文字**（违反“所有措辞在 md 里，组装函数只管逻辑”）：`prompt/budget.py::render_budgets` 在 Python 里硬编码“父级建议 / 配置硬限 / 范围= / 来源= / 剩余= / （未提供预算素材，不推测硬上限）”，被 summarize / summarize_task 使用。`fragments/memory_records/v7` 的 assemble/render_helpers 里也有约 25 处中文字面量，需逐条看是否为展示措辞。
- 🔴 **trace 内部标识进了模型输入**：`judge_success/v16` 的 RAM 观测块按 `观测｜time=…｜seq=…｜source=…｜step=…｜trace=<event_id>` 渲染，把 trace 的时间戳、进程内序号和事件 uuid 交给 judge。对判定无用、占 token，且是 §3“harness 从 trace 取状态”的直接产物。
- 🟡 **观测形状第四份副本**：`prompt/records.py::ActRecord` 又是一份 ActMemory 的镜像（另三份见 §2、§4）。prompt 与 memory 解耦需要独立形状可以理解，但应在 §2 收敛观测双轨后同步瘦身，而不是长期跟着旧字段。
- ⚪ **渲染热路径重复哈希**：gateway 每次 `render` / `_compose` 都调用 `version_hash(unit.directory)` 重新读盘计算源文件 hash（防运行中被改）。一次 prompt 牵涉十余个片段，每次模型调用都要重读几十个文件。可改为启动时记录文件 mtime，只在 mtime 变化时重算。
- ⚪ **隐式缺省**：`PromptGateway(None)` 与 `active_versions(None)` 回落到随包 `registry.json`；`load_unit` 同时在随包目录与 registry 所在目录查找单元。生产总由配置传入，可去掉回落。

## 7. brain

- 🔴 **超时后的孤儿请求会耗尽连接池**：`providers._post` 把请求丢进全局 `_POST_POOL`（8 个 worker），总时长超闸后只是不再等结果，请求线程继续挂着（注释自认“孤儿线程占一个 worker，直到网关吐回来或进程退出”）。请求仍在计费；网关慢滴时 8 个 worker 会被占满，之后的调用在 `submit` 处排队，而总时长从提交时就开始计，于是健康请求也会接连超时，表现为“整段时间所有模型调用都失败”。建议：用支持真正取消的 HTTP 客户端（httpx 的总超时）替代线程池硬闸。
- 🔴 **截断检测不全**：provider 的 `complete()` / `describe()` 都返回 `truncated`，但 `Brain._ask()` 把 `describe()` 结果压成五元组时丢掉了它（同时丢掉 `reasoning_content`）；七个方法里只有 `choose` 的纯文本分支和 `select_expansion` 检查截断，`plan` / `decompose` / `judge` / `summarize` / `summarize_run` 两条分支都不查。截断因此伪装成 `ParseFailure` 进重试。
- 🔴 **隐式回退**：`Brain.__init__` 里 `summary_llm or judge_llm`、`plan_llm or judge_llm`；`provider_for` 的 `timeout=45`、`max_tokens=None`（“让各厂商类用自己的默认值 25600”）、`thinking=False`。与 §1 同一类问题：装配漏传时会静默换模型或换参数。
- 🔴 **ExecutorBridgeProvider 混在生产选型表里**：`"executor"` 前缀走文件桥（为长任务种子让执行方 AI 代答），配置来自环境变量 `EXECUTOR_BRIDGE_DIR` / `EXECUTOR_BRIDGE_TIMEOUT_S`；角色靠 `inspect.stack()` 回溯 `pokemon_agent.brain.brain` 里的函数名推断（`_executor_role`）。Brain 方法改名或加一层包装就会静默变成 `"unknown"`。建议：角色由调用方显式传入，桥接配置进 settings，或整体移到 experiment/evals 侧。
- 🟡 **verify 死代码**（§0）：`Brain.verify`、`_parse_verify`、`VerifyVerdict`、`brain/errors.py` 的 `source="verify"`、`_executor_role` 的 `"verify"`。
- 🟡 **作废桩**：`brain/interface/domain/task.py`（“Obsolete module retained for user cleanup”）。
- 🟡 **样板重复**：8 个调用方法里 `ModelCall(payload={...})` 手写 14 次（身份、token、prompt、images、起止时间各拼一遍），字段漂移靠人工同步（例如 reasoning_content 只有 choose 的纯文本分支记了）。payload 是 `dict[str, str]`，token 数被 `str()` 成字符串、起止时间又是 float，类型不一致。建议抽一个“问一次并记账”的公共函数，ModelCall 改成有类型字段。
- 🟡 **每条调用账都存完整 base64 图片**：`ModelCall.payload["images"]` 记“发给什么存什么”，每次带图调用把全部截图的 data URI 再写一遍进 trace。全文 prompt 留存是已定做法，但图片已在 ActMemory 里存过，可改为引用（步号 / hash）。
- ⚪ **接口形状**：`judge` / `plan` / `summarize*` 收 `goal` / `history` 但不用（见 §6 `render_history`）；`select_expansion` 的 `prompt=""` 默认值随后又 `assert prompt`，`max_ids=2` 默认值与配置 `memory_expansion.*.max_expanded` 并存，返回类型标注为 `ExpansionChoice | SelectExpansionResult` 而实际只返回后者。
- ⚪ **过期文档**：`Brain.__init__` 写“judge/verify 放在同一个供应商（火山方舟）”（豆包已不用）、“四个 provider”；`provider_for` 文档仍说返回值“也能喂给 world 的感知”“视觉调用方给 20”（视觉感知已删）；`_identity` 注释“旧替身缺少属性时记空串”是给旧测试替身的兼容。

## 8. direct（tool 层：brain_tool、trace 渲染、端口）

- 🔴 **`Chooser._normalize` 的依据已经不成立，且是世界规则放在 tool 层**：三条按键规则（`a` 强制只按一次、多段链中间只能是方向键、链尾可带一个 `a`）的理由写的是“对话文字只有视觉模型读得出来、链内中间帧看不到”。视觉感知已删，RAM 每步都能读出屏幕文字；而且 `WorldMcpTool.execute` 只接受单键、连按由 harness 展开成多步，中间帧并非不可见。另外“`a` 连按被静默改成 1 次、不留痕”，使 trace 里模型原始输出与实际执行不一致。建议：重新确认这几条规则是否还需要；需要的话归 world 的动作语义（与掩码同源），改写要留痕。
- 🔴 **trace 读侧的旧数据兼容**（P-2）：`direct/trace/__init__.py` 的 `_LEGACY_KIND_ALIASES`（0923 断代表，旧 kind 名映射到新名）；`SENSE_CALL` / `SENSE_FRAME` 及其 content 类型“仅为读取旧账保留”（parse.py、render.py 文档原话）；`render.py` 里“旧账带 `status` 仍可读”“旧观测可以没有这个键”“mock / 旧路径可能没有这个键”等分支。
- 🟡 **死代码**：`Verifier` 整个类、`_verify_images`（§0）；`_attempt_loop` 的 `retry_prompt` / `base_prompt` 两个参数无人传入（文档仍写“只有 decide 会传”）；`render.py:512` 的“显式墓碑”渲染器；`BUDGET_CLAMPED` 只有渲染器没有产出方。
- 🟡 **ModelCall 三份**：`brain.interface.ModelCall`、`direct` 的工作形状、`schemas/harness/communication/ModelCall.py`，`_adopt` 逐字段搬运（文档自认“字段此刻恰好一样”）。依赖方向的理由成立，但三份都是无类型 `dict[str, str]` payload，类型问题应一并在 §7 解决。
- 🟡 **截断重试无效**：`OutputTruncated` 归入 `_PARSE_ERROR_KINDS`，重试只追加一段纠正说明再问一次，`max_tokens` 不变，大概率再次截断，白烧一次调用。截断应直接耗尽或提高上限重问。
- ⚪ **节点 thinking 映射**：`NodeBrainFactory.node` 把 `select_expansion` 固定映射为 `run.select_expansion`，task / episode 层的展开无法单独配置（配合 §1 `ThinkingNode` 词表一起改）；节点覆盖时为一个能力重建整套 5 个 provider。
- ⚪ **装配细节**：`BrainTool.build` 无论哪层都构造 `retrieve` 链路（`link != "retrieve"` 特判）；`prompt_registry=None` 回落随包表，相对路径用 `parents[2]` 自己推仓库根（与 `settings.paths.REPO_ROOT` 重复一份）；文档仍写“旧调用方无节点覆盖时可省略 layer”。

## 9. harness

三层图形状基本同构（perceive → review_and_judge → plan → act → perceive，`*_done` 收尾），三层 context 的 `knowledge` / `background` / `*_loaded` 字段与守卫也已对齐。问题如下。

- 🔴 **trace 当状态源**（§3 的发生点，汇总）：
  - `episode/act/settle_task_error.py`：出错 task 的 `steps_used` 数 trace 里的 `act_call`。
  - `run/review_and_judge/review_and_judge.py` + `recent_ram_observations.py`：run 层 judge 的 RAM 观测从整 run trace 的 `SENSE_FRAME` 事件里抽最近 5 条，连 `event_id` / `seq` / 时间戳一起交给 prompt（见 §6）。
  - `reviewing.py::audit_judgement`：交给复核席的依据是从 trace 里找回“本层刚记的 judge_call”，而不是直接用手里的 judge 请求/响应。
  - `run/run_entry.py`：RunResult 的 usage / 边界聚合。
  以上都应改为 State 携带或调用处直接传递。
- 🔴 **跨 run 串库在 harness 侧的落点**（§4）：`episode/perceive/absorb_task.py` 在 `memorize` 报 `existing` 时“按 task_id 从库里补读”，只按 `episode_id` 圈范围；run_id 重复时会把上一次 run 的 TaskMemory 并进本局工作集，而且这条路径本是为“异常收场”设计的兜底，串库时不会报错。
- 🔴 **choose 输出被静默截断**：`task/plan_task` 只取 `action.sequence[0]` 并把 `times` 改成 1，模型给出的多段动作其余部分直接丢弃、不留痕。同时 §8 的 `Chooser._normalize` 还在校验多段链规则——两层规则互相矛盾，且 `_normalize` 的多段分支实际无效。应在 prompt / 解析层就只接受单键，多段输出按解析失败处理。
- 🟡 **run 层收尾节点未纳入守卫**：`summarize_run`、`store_run_memory` 没有 `guarded(...)` 包装，而 episode / task 的总结写在 `*_done` 里并经 `guarded` 豁免 `_done`。三层收尾结构不同构：run 的总结与落库若抛 `BudgetExhausted` 等，不走统一记账路径。若刻意如此，应在图文档里写明。
- 🟡 **硬编码常量**：`recent_ram_observations` 固定取最近 5 条；episode / run 机械兜底摘要 `keys[:5]`。应进配置或在 spec 里写明。
- ⚪ **harness 里的模型可见文字**：`episode_done/fallback.py`、`run/summarize_run/fallback.py` 在 harness 中硬编码“摘要生成失败：本局机械汇总 N 个 task”这类 headline，它会作为记忆索引进入后续 prompt——措辞落在 prompt 模块之外。

## 10. reviewer

不在本次审查范围：reviewer（`reviewer/`、`reviewer_link/`、`direct/reviewer_tool.py`、`harness/review*.py`）计划整体重写。重写时一并处理：§3 / §9 的 `audit_judgement` 从 trace 取 judge_call；空包 `agent_reviewer/`、`review_backend/`（§0）；`FromHarnessToReviewer*` 信封。

## 11. 按规则复查（规则见 `docs/audit/review_rules.md`）

按规则重扫全部模块（reviewer 除外）。下表先把 §0–§9 的发现归到规则，再列本轮新增的问题。

### 已有发现的规则归类

| 规则 | 对应发现 |
|---|---|
| A1 身份唯一 | §4 固定 run_id 串库；§9 absorb_task 补读 |
| A2 账本不参与控制 | §3、§9 四处 read_events |
| A3 超时即终止 | §7 孤儿线程池；§5 租约不过期 |
| A4 参数生效 | §5 `PyBoyWorld.step` 忽略 settle；§6/§7 goal/history 不用；§8 `_attempt_loop` 死参数 |
| A5 不静默改写 | §9 choose 截首键；§8 `a` 改 1 次；§4 跳过解析失败记录；§3 跳过解析失败事件 |
| A6 重试有效 | §8 截断重试 |
| B1 一处实现 | §5 掩码复算、settle 两套、脚本签名两份；§2/§4/§6 观测形状四份；§8 ModelCall 三份；§6 render_history 两套渲染 |
| B2 配置单一来源 | §1、§5、§7 的环境变量与隐式缺省 |
| B3 评测不进生产 | §1 eval_* 配置键；§4 eval spaces；§7 ExecutorBridge |
| C2 不兼容旧数据 | §2、§3、§6、§8 |
| C3 零调用即删 | §0、§2、§7、§8 |
| C4 依据过期 | §8 `_normalize`；§5 readout 文档 |
| D1/D2 模型输入 | §6 render_budgets、trace id 进 prompt；§9 兜底 headline |
| E1/E2/E3 代价 | §3、§4、§5、§6、§7 |

### 本轮新增

- 🔴 **[A3] MCP 客户端超时不取消远端调用**：`mcpclient/client.py` 用 `run_coroutine_threadsafe(...).result(timeout=120)`，超时只让调用方抛错，协程与 server 端执行都不取消。world 脚本超时后仍在 server 上推进模拟器，而 harness 已按失败继续往下走（下一次 perceive 会读到一个还在变化的世界）。超时值 120 秒写死在构造默认值里，不来自配置（B2）；world 评测自己给脚本留了 300 秒，说明 120 对长脚本不够。
- 🔴 **[C1] harness 解析 MCP 原始结构**：`FromHarnessToGameToolExecuteResp.report` 是 `dict[str, Any]`（原样的 `CallToolResult`），`harness/task/act/act.py::_script_result` 与 `task/perceive/detect_stall.py` 直接 `report.get("structuredContent")`、`payload.get("data")`、`data.get("ok", payload.get("ok", False))` 双路径兜底读取，`direct/trace/render.py:572` 再读一遍。外部结构应在 `WorldMcpTool.execute` 内转成类型化的脚本结果模型。`WorldMcpTool.call_script` 同样返回裸 dict。
- 🔴 **[C1] trace 请求是一个万能信封**：`FromHarnessToTraceToolAppendReq`（279 行）用几十个全可选字段承载 50 多种 kind，哪个 kind 必须带哪些字段只靠各渲染函数里的 assert 维持，类型系统看不出契约。字段里还留着墓碑（如 `count`：“留着槽是为了让老调用方当场炸”）。建议按 kind 分成判别联合（discriminated union）。
- 🔴 **[D2] 异常原文写进记忆、再进 prompt**：`task/task_entry.py` 的 `f"异常退出：{exc_snapshot(exc)}"`、`episode/episode_done/error_summary.py` 的 `f"异常退出：{type(exc).__name__}: {exc}"` 写进 TaskMemory / EpisodeMemory 的 reason / judge_reason，之后作为记忆被渲染给模型。Python 异常文本（含断言消息、内部路径）成了模型输入。同类还有 `judging.py` 的 `f"机械终止：{reason}"`、`task_done/mechanical.py`、`task_done/fallback.py` 的拼接文字（D1）。
- 🔴 **[A5] summary 解析宽容且不留原因**：`Brain._parse_summary` 两种外层写法都收、静默丢弃模型给的 `filename`（注释：模型可能还在给）、`reason` / 各列表字段缺失时补空默认、任何异常 `return None`，失败原因不进调用账。签名里的 `grounding_texts`、`termination` 两个参数从未使用（A4），看起来是一项被删掉但没收尾的校验。
- 🔴 **[C2] world 侧也有旧数据兼容**：`world/interface/domain/frame_observation.py` 与 `facts.py` 各有一个 `serialize_incremental`（“历史观测没有结构化增量时保留原信封”“旧快照未提供的增量字段不进入序列化结果”），`Facts.terrain_visible` 注释为“旧投影是否显示地形图”。§2 只记了 memory 侧的副本，world 侧是源头。
- 🟡 **[E2] 每次 MCP 调用都新建会话**：`McpClient._call_remote_async` 每次调用都新开 streamable-http 连接并 `session.initialize()` 握手。一次按键至少 perceive / get_action_space / step / memorize 四次往返，每次都多一轮握手。应在 `start()` 时建立长连接复用。
- 🟡 **[C3] 更多墓碑与死参数**：`direct/trace/render.py` 的 `plan_failed`、`human_note_injected` 两个函数只为抛“已删除”的错存在，且不在渲染表里；`task_entry.close(task_input)`、`episode_entry.close(episode_input)` 的参数未使用；`Brain.decompose` 的 `goal` / `context`、`Brain.summarize` 的 `goal` / `history` / `success` / `steps` / `max_steps` 均未使用（与 §6 render_history 同源）。
- 🟡 **[C4] 依据过期的注释与逻辑**：`deadline.py::cap_remaining` 注释写“恢复内层检查点时只收紧截止点”（检查点恢复已于 691–694 移除，需确认 `guarded` 里 `cap_remaining(state.remaining_s)` 现在的语义是否还需要）；`brain/providers.py` 有 19 处、`brain/schemas/vision.py` 5 处仍以“视觉 / 感知”为前提的文字，`settings/schema/deployment.py`、`errors.py`、`mcpclient/__init__.py`、`memory/recall.py` 各有提到进程内模式或检查点的描述。

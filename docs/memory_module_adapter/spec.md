# spec —— Pokemon_Agent 适配独立记忆模块

> 流程位置：intent → **spec** → plan → 落码
> 状态：v5（2026-11-24；memlab 对外接口改为与 Claude 记忆工具一致：笔记只经 `memory` 一个入口，`select` 删除、检索 agent 改为 `agent_retrieve`，单元笔记不再限写入方；据此修订 P1、P4、P5、P6、P9、P12、P13，P14 新增 D7。v4 的 D1–D6 仍有效，名称随之更新）
> 依据：`docs/memory_module_adapter/intent.md`（即 memlab intent v4）、memlab `docs/spec.md` v3（2026-11-24 R7 修订后；下文以 M 条款号引用；memlab 仓库位于 `D:\Users\GummiGu\PycharmProjects\memlab`，接口细节见其 `API.md`，逐条差异见其 `SPEC_DIFF.md`）。
> 标“〔待确认〕”的做法已于 2026-11-24 经用户确认（汇总见 P14），标记保留以便追溯。
> 编号：PC1 = 926、PC2 = 927、PC3 = 928、PC4 = 929、PC5 = 930。
> 代码事实依据：2026-11-23 对 Pokemon_Agent 主线（87720c2）的只读核对。仍标"〔未核实〕"的由执行方在对应检查点核实。

---

## P0 原则

- **Pokemon 适配模块**：模块契约不因 Pokemon 修改；领域语义只出现在 Pokemon 侧的适配器与领域配置里。
- **不设行为对等**：读取策略与提示词渲染重新设计，评测重新设计后再切换；旧实现打 git tag 封存，不留回退分支。
- **总结器留在 Pokemon**：task、episode、run 的总结仍由 Pokemon 生成，改为以笔记形式提交给模块。
- **Pokemon 内部的 Memory 对象保留**：`ActMemory`、`TaskMemory`、`EpisodeMemory`、`RunMemory` 仍是 Pokemon 进程内与 brain 之间的数据形状；变化的只是**存取**，由适配器在对象与模块的事件、笔记之间转换。
- **Pokemon 自己的 trace 不变**：本地 trace 继续作为可观测性；选择日志由 Pokemon 落 trace。
- **分支长期不合入主线**：合入须待评测重设计完成并经用户确认。

## P1 映射总表

| 现有对象 | 写入点（现状） | 适配后 | 模块接口 |
|---|---|---|---|
| ActMemory | `harness/task/perceive/store_step_episode_memory.py` 经 `memorize` | transcript 事件（`schema_version="2"`） | M2.3 `ingest` |
| TaskMemory | `harness/task/task_done/`（`summarize_task.py`、`mechanical.py`、`fallback.py`） | 单元笔记 `units/…/task/<t>/note.md` | M6 `memory`（`create`） |
| EpisodeMemory | `harness/episode/episode_done/`（`summarize_episode.py`、`fallback.py`、`leave_chapter.py`） | 单元笔记 `units/…/episode/<e>/note.md` | 同上 |
| RunMemory | `harness/run/summarize_run/`、`store_run_memory/` | 单元笔记 `units/…/run/<r>/note.md` | 同上 |
| 机械字段（termination、步数、成败等） | 各 Memory 对象内 | 单元笔记的戳块 | 同上 |
| 静态知识 | `memory/knowledge_memory/` + Meilisearch，经 `MemoryToolPort.recall` | **不变**，仍经 `MemoryToolPort.recall` | — |
| 评测样本记忆空间 | `evals/common/shared_memory.py` 经 `/eval/spaces` | 每个样本一个独立 memlab 实例（memlab 已无空间）〔待确认〕 | M0、M1 `assemble` |

## P2 领域配置（Pokemon 侧持有）

```yaml
purpose: "在宝可梦游戏的多次尝试中，记住屏幕上读不到的目标、计划、验证过的规则与陷阱。"
levels: [campaign, run, episode, task]
index_depth: 2
```

- memlab v3 的领域配置只有这三项（M11），写在 memlab 服务配置文件的 `domain` 下；`domain`、`event_kinds`、`stamp_keys`、`dream_goals` 已删除。
- 戳块键不再由模块限制，改为 Pokemon 适配器内的常量约定：task 用 `termination, summary_source, steps_used, total_acts`；episode 用 `termination, summary_source, steps, acts_used`；run 用 `termination, summary_source, episodes, succeeded, acts_used`。值须单行。
- 文件位置：`pokemon_agent/memory_adapter/domain.yaml`；进程内实现由唯一装配点读入并传给 `assemble`；REST 实现时它是 memlab 服务配置的来源，Pokemon 运行时不再传给模块。

## P3 事件转换（ActMemory → Event）

- 适配器函数 `act_to_event(act: ActMemory, campaign_id) -> Event` 与 `event_to_act(event) -> ActMemory`，放在 `pokemon_agent/memory_adapter/events.py`。
- **ActMemory 是原始事实**：已核对，`direct/brain_tool.py::reflect` 用两帧结构化观测机械组装，不调用模型。
- `scope = "campaign/<campaign_id>/run/<run_id>/episode/<episode_id>/task/<task_id>"`。
- `id = "act:<run_id>:<episode_id>:<step>"`。已核对：ActMemory 源码注明 `(episode_id, step)` 是"一步一条，唯一且语义稳定"的坐标；加 `run_id` 前缀以防 episode_id 跨 run 复用。
- `seq = step`。已核对：step 是"本局累计键数，跨 task 连续"，在叶单元内单调。
- `kind = "act"`（memlab 不再校验种类白名单，这只是 Pokemon 侧约定）。
- `text`：适配器渲染的紧凑可读文本——动作、地点（map_id、x、y）、朝向、场景、对话文本、选项、变化列表（`ObservationChange.text`）、before/after 的 RAM 关键差异。**不放** `screen` 全文与帧图。
- `payload`：ActMemory 的 `model_dump()`，**去掉 `before_frame` 与 `after_frame`**（两者是完整 PNG data URI；原图仍在 Pokemon 本地 trace 的 `WRITE_ACT_MEMORY` 条目里）。`event_to_act` 还原时两帧为 `None`。〔未核实：是否有路径读取过往 ActMemory 的帧图；926 核实并在汇报中给结论〕
- "agent 当时为什么这么选"若需要记录，由 Pokemon 扩充 ActMemory 字段，自然进入 `payload` 与 `text`，模块无需改动。

## P4 总结笔记渲染与解析

- 适配器函数对：`render_unit_note(memory) -> str`（描述行 + 戳块 + 正文的完整文件内容；戳块格式见 memlab API.md，由适配器自己渲染） 与 `parse_unit_note(text) -> Memory 对象`，三层各一对，放在 `pokemon_agent/memory_adapter/notes.py`。
- **必须往返无损**：`parse_unit_note(render_unit_note(m))` 与 `m` 去掉图片字段与 `pointers` 后逐字段相等，作为契约测试。原因：下列代码按字段读取这些对象——`brain/interface/domain/episode_summary.py`、`run_summary.py`、`brain/brain.py`、`prompt/records.py`、`prompt/tasks/fragments/memory_records/v7/render_helpers.py`、`memory_tree/v1/assemble.py`、`direct/trace/content.py`、`render.py`，以及 `harness/run/summarize_run/`、`episode_done/leave_chapter.py`。
- 正文结构（markdown，固定顺序，空节也写节标题以便解析）：
  - 一级标题 = `index.headline`；为空时用目标文本。
  - `## 目标`、`## 结论说明`（`reason`）、`## 总结`、`## 可复用模式`、`## 关键决策`、`## 失败点`、`## 质量`（分数与理由）、`## 适用场景`、`## 标签`、`## 检索键`（`index.keys`、`index.evidence`）、`## 正文`（`markdown` 字段）。列表字段一项一行。
  - 层级标识（run_id、episode_id 等）由作用域路径与戳块还原；无法由二者还原的字段（如 `episode_goal_id`、`task_goal_id`、`run_goal`）写在 `## 目标` 节的固定行里。
  - 首帧、末帧图片不进笔记。
- **描述行**（M3.2，必填，最多 100 字，超出由 memlab 截断）：取 `index.headline`，为空时取目标文本，再为空时取 `summary` 首句〔待确认〕。适配器把它写成 `file_text` 的第一行 `<!-- description: … -->`（memlab 只校验格式并截断），`index.md` 与检索 agent 都靠它判断是否打开该笔记；`parse_unit_note` 跳过这一行与戳块。
- **证据引用**：删除（memlab v3 无证据格式与校验）。
- `pointers` 字段不再存储：子单元由作用域路径列举，解析时按此重建。
- run 的成功计数来自运行时状态（`summarize_run` 用 `state.episode_outputs`），不依赖读回的笔记。

## P5 写入路径

| 时机 | 现状调用 | 适配后 |
|---|---|---|
| 每一键之后 | `store_step_episode_memory` → `memorize(act)` | `memory_service.ingest([act_to_event(act)])`；task 工作集的本地并入（`merge_memory`）不变 |
| task 结束（LLM、机械、兜底三条分支） | `memorize(task)` | `write_unit_note(port, scope, task)`：`memory` 先 `view` 判断是否存在，存在则 `delete`，再 `create` `/memories/units/<scope>/note.md` |
| episode 结束 | `memorize(episode)` | 同上（`close_unit` 已从 memlab 删除，不再调用） |
| run 结束 | `store_run_memory` → `memorize(run)` | 同上 |

- 同一单元的重新总结再次调用 `write_unit_note`（删后重建，两个 commit）。
- 模块不可达时：本地 trace 照常写；写入失败计入 trace 并在单元结束时重试一次，仍失败则该 run 标记"记忆缺口"，不中断游戏。
- 现有 `memorize` 对 (run_id, episode_id) 的 step 单调前置校验移到适配器，模块侧只做 id 幂等。
- memlab 的提交尾注 `Run:` 由 memlab 自己生成，Pokemon 不再传 `run`；需要对账时以 Pokemon trace 的时间与路径对照 memlab 账本 `writes.jsonl`。
- `run_exists(run_id)` 改为 `list_events(run scope, limit=1)` 非空。

## P6 读取路径

| 现状节点 | 现状读取 | 适配后 | 模块接口 |
|---|---|---|---|
| `harness/task/perceive/retrieve_act_memories.py` | 当前 task 的全部 ActMemory | 当前 task 的全部事件 → `event_to_act` | M2.3 `list(task scope)` |
| `harness/episode/perceive/retrieve_task_memories.py`、`episode_done/leave_chapter.py` | 当前 episode 的 task 记忆全集 | 当前 episode 下 task 单元笔记 → `parse_unit_note` | M6 `memory`：`view …/task` 列目录，再逐篇 `view` |
| `harness/run/perceive/read_plan_context.py::read_run_working_set` | 当前 run 的 episode 记忆全集 | 当前 run 下 episode 单元笔记 → `parse_unit_note` | 同上 |
| `read_plan_context.py::read_run_background` | `read_prior_siblings`，campaign 内除本 run 外 | `agent_retrieve(task, instructions)`，范围写进 instructions，返回后按路径过滤（campaign 内、非本 run） | M6 `agent_retrieve` |
| `harness/episode/perceive/retrieve_episode_index.py` | `read_prior_siblings`，已核对：同 run 内除本 episode 外 | 同上，范围为本 run、排除本 episode | 同上 |
| `harness/task/perceive/retrieve_task_background.py` | `read_prior_siblings`，本 episode 内除本 task 外 | 同上，范围为本 episode、排除本 task | 同上 |
| `absorb_task.py`、`absorb_episode.py` | `read_child_memory` 补读子层记忆 | 读子单元笔记 → `parse_unit_note` | M6 `memory`（`view`） |
| 知识检索 | `MemoryToolPort.recall` + 现有 Meilisearch | 不变 | — |

- memlab 的检索 agent（`POST /agent/retrieve`）是一次请求一次返回：宿主发任务描述，memlab 自己的只读 agent 在内部展开（看 `index.md`、打开正文）后返回结果，中间不和宿主交互。入参只有 `{task, instructions?, commit}`（M6），没有 `scope`、`exclude`、`budget`、`purpose`。映射（D2，已确认）：
  - `task` = 现有 `build_situation` 输出（当前要做的事）。
  - `instructions` = 适配器按层生成的固定文字：读取目的（沿用现有 `purpose` 取值的含义）、允许的作用域前缀与要排除的作用域、最多选几篇（沿用 `loop.memory_expansion.<层>.max_expanded`）。
  - 返回后适配器**机械过滤**（`files[].path` 形如 `/memories/units/<scope>/note.md`）：丢弃不在允许前缀下或落在排除作用域下的文件，并截到 `max_expanded` 篇；被过滤的路径记入 trace。模型是否遵守 instructions 不影响正确性。
  - `max_rounds` 不再有对应项；检索 agent 的轮数与工具调用上限是 memlab 服务配置（`agent.max_turns`、`agent.max_tool_calls`）。
- **确定性读取**（D7）：`memory` 的 `view` 返回的是官方格式——目录为两层内的路径与大小，文件为带行号的内容（每行 `行号\t内容`），超过 16,000 字符截断并提示 `view_range`。适配器 `read_note(port, path)` 去掉行号前缀还原原文，遇截断提示就用 `view_range [N, -1]` 续读，直到读完；`list_child_notes(port, scope)` 对子层目录（如 `…/episode/<e>/task`）做 `view`，取出 `*/note.md`。
- **读取版本**：run 内读笔记一律不传 `commit`（即 `main`）。开启 dream（930 之后另议）时再定是否改为每个 run 开始 `pin`。
- **渲染**：`agent_retrieve` 返回 markdown 原文（`files[].text`），适配器 `parse_unit_note` 成对象后，由提示词片段渲染；只有 `units/` 下的单元笔记能解析成 Memory 对象，`topics/`、`wiki/` 等 dream 产物以原文渲染（D5）；`memory_tree` 片段新增 v2，输入为"被选文档列表"（扁平，不再带 `round`），并在 `pokemon_agent/prompt/registry.json` 中把 `memory_tree` 切到 v2（v1 目录保留）。`memory_records` 片段输入仍是 Memory 对象，不需新版本〔928 以快照测试确认〕。
- **选择日志**（D3）：检索 agent 不返回逐轮记录，只有一次调用的 `files`、`reason`、`usage`、`error`。每次 `agent_retrieve` 写一条 `READ_SELECTION`：`selection_round=1`、`catalog_count` 不填、`selected_ids=[files[].path]`（过滤后）、`selection_reason=reason`、`selection_source="memory_module"`，另附被过滤的路径、`usage` 与 `error`。`READ_EXPANSION`、`SELECT_EXPANSION_CALL` 不再产生。评测代码不读这些记录。
- **过往 ActMemory**：默认不装入。

## P7 Agent 工具

- Pokemon 的 LLM 调用经 `brain/providers.py` 的 OpenAI 兼容实现，不走 Anthropic SDK，原生记忆工具（M8.2）不适用。
- 本文不给 Pokemon 的 brain 挂任何记忆工具；读取全部由 harness 驱动（memlab v3 也不再把记忆工具开放给宿主）。
- 模块的检索 agent 与 dreaming 用 Haiku，与 Pokemon 的 brain 模型无关。

## P8 Dreaming 的接入

- 930 之后另议；本文只预留调用点（run 结束后 `dream("correct", …)`，异步），默认关闭。

## P9 装配、Port 与评测服务

- **新增 `MemoryServicePort`**（`pokemon_agent/memory_adapter/port.py`），方法与 memlab 对外操作一一对应：`ingest`、`list_events`、`pin`、`memory(command, commit=None) -> {content, is_error}`、`agent_retrieve(task, instructions=None, commit="main") -> {commit, files, reason, usage, error}`（M2.3、M6）。`write_unit_note`、`read_note`、`list_child_notes` 是建在 Port 之上的适配器函数，不进 Port。实现：926 的 `FakeMemoryService`（`memory` 须按官方字符串格式返回）；930 的 memlab 进程内（`memlab.assemble`）与 REST（`memlab serve`，Bearer `MEMLAB_TOKEN`）两个。
- **`MemoryToolPort` 保留**，承担静态知识召回（`recall`）与 Meilisearch 路径，以及旧评测 `evals/memory_store_recall/` 的使用；927、928 不改它的定义与现有使用方。其动态记忆方法（`memorize`、`index`、`expand`、`run_exists`）在 927、928 之后不再被 harness 调用，在 929 才从协议与实现中移除。
- **三层 runtime 新增依赖字段 `memory_service: MemoryServicePort`**，与现有 `memory: MemoryToolPort` 并存；harness 的动态记忆读写全部改走 `memory_service`，知识召回仍走 `memory`。
- 唯一装配点 `pokemon_agent/build.py` 构造 `memory_service`；927 内为 `FakeMemoryService`（配置项选择），930 换真实实现。配置项 `memory_server_url`、`memory_space` 在 930 前保持现有含义（指向旧 MCP server，供知识召回）。
- **评测记忆隔离**〔待确认〕：`evals/common/shared_memory.py::eval_memory_space` 现为每个样本 `POST /eval/spaces` 建空间、结束 `DELETE`。memlab v3 一个实例只服务一个宿主、没有空间，建议改为**每个样本一个独立 memlab 实例**：
  - 评测进程内用 `memlab.assemble(ServiceConfig(data_root=<样本临时目录>, domain=..., search=SearchConfig(enabled=False)))` 建实例（不起 Meilisearch，知识召回仍走旧 MCP 空间），包装成 `MemoryServicePort`；样本结束 `close()` 并删目录。
  - 需要导出时复制该样本的 `data_root`（取代 `export_memory_dir` / `spaces_export`）；`ignore_initial_memory` 含义不变。
  - `knowledge_filter=exclude_topics` 只与知识线有关，继续由旧 MCP 空间处理。
  - 并发样本各自一个实例，互不共享；927 用 `FakeMemoryService` 时每个样本一个新 Fake 即可。
- `mcp_servers/memory_server.py` 不在 927、928 中改动；929 移除其动态记忆部分。

## P10 种子转换

- 已核对：仓库记忆根 `memory/` 只有 `knowledge_memory/`；`evals/agent_goal_run/dataset/` 下全部 11 个数据集版本的样本 `initial_memory` 均为 null，**当前没有任何在用的记忆种子目录**。
- 因此 926 只交付转换脚本 `scripts/convert_memory_seeds.py` 与基于合成旧格式种子的测试（夹具在测试内生成，写在 basetemp），**不在数据集目录下产出任何 `.memlab/` 目录**。
- memlab v3 没有种子包接口。脚本功能改为：读入一个旧格式种子目录（`step_memory/`、`task_memory/`、`episode_memory/`、`run_memory/`），输出 `events.jsonl` 与每个单元一条 `{scope, description, stamp, body}` 的 `notes.jsonl` 到指定新目录，旧目录不动；生成对账表。装载 = 对一个新实例调用 `ingest` 与 `memory` 的 `create`（适配器提供 `load_seed(port, dir)`）。

## P11 移除清单（929）

候选，派工前逐项核实无其他读者后列出精确路径：
- `pokemon_agent/memory/` 下动态记忆部分：`store.py`、`retrieval.py`、`recall.py` 的 index / expand / memorize / run_exists、vector sidecar、`meilisearch_*` 中仅服务动态记忆的部分（知识线保留）。
- `MemoryToolPort` 的动态记忆方法及其信封；`tests/_harness_fixtures/memory.py` 中对应替身方法。
- `harness/memory_reads.py` 的 `read_prior_siblings` 及 selector 相关的 brain 调用与提示词。
- `schemas/memory/datastore/index_row.py`、`memory_tree.py`；Memory 对象中的 `pointers`。
- `mcp_servers/memory_server.py` 的动态记忆部分与 `/eval/spaces` 中动态记忆的部分。
- `evals/memory_store_recall/` 中依赖旧动态存储的部分（或整体退役，另报）。
- docs、`AGENTS.md`、`CLAUDE.md` 中的 `MemoryToolPort` 提及，另报。
- 删除前打 tag `pre-memory-module`。

## P12 检查点

- **PC0 评测重设计**（另立任务）。
- **926 PC1 适配器、Port、Fake 与种子转换脚本**：P2、P3、P4、P9 的 Port 与 Fake、P10。只新增文件。**注意**：926 执行方在 v3 下已有未提交产出（worktree `.claude/worktrees/memory-module-pc1-adapter-c1553a`：`memory_adapter/` 的 domain.yaml、events、fake、fake_rules、notes、port 与测试、转换脚本），须按 v5 返工：领域配置三项、描述行、去证据、Port 改为 `ingest` / `list_events` / `pin` / `memory` / `agent_retrieve`、单元笔记经 `memory` 写入、`view` 结果解析（D7）、种子输出格式。
- **927 PC2 写入路径与评测服务**：P5、P9 的装配与评测部分。
- **928 PC3 读取路径**：P6、`memory_tree` v2 与 registry 切换、选择日志。
- **929 PC4 移除与封存**：P11。
- **930 PC5 接真实 memlab**。

## P13 核对结果与剩余风险

**已核对（主线 87720c2）**
- ActMemory 由 `reflect` 机械组装 → 可作原始事实。
- `(episode_id, step)` 唯一且稳定；step 在局内跨 task 连续。
- ActMemory 含两张完整 PNG data URI → payload 去图。
- Memory 对象有多处按字段读取的读者 → 往返无损的渲染与解析。
- run 成功计数来自运行时状态。
- 评测不读 `READ_SELECTION` / `READ_EXPANSION`。
- `retrieve_episode_index.py` 过滤条件：同 run 内除本 episode 外。
- 数据集无在用记忆种子。
- `MemoryToolPort` 另有使用方 `evals/memory_store_recall/solver.py`、`tests/_harness_fixtures/memory.py`、`tests/harness/episode/test_frozen_episode_plan.py` → 保留该 Port，新增 `MemoryServicePort` 并存。
- `memory_tree` 版本由 `pokemon_agent/prompt/registry.json` 选择（带 meta.json 哈希）→ v2 启用须改 registry。
- Pokemon brain 走 OpenAI 兼容接口 → 不用原生记忆工具。

**剩余待核实**
- 是否有路径读取过往 ActMemory 的帧图（926）。
- `memory_records` 片段在新数据源下是否需要新版本（928）。
- ActMemory `text` 渲染后的体量分布：无在用数据，926 用合成与测试夹具中的 ActMemory 测量。

**风险**
- 检索 agent 由 Haiku 执行，原 selector 用 Pokemon 的 brain 模型；选择质量不同，需新评测衡量。
- 每键一次同步 `ingest` 的延迟（930 测量）。
- 每个评测样本建一个 memlab 实例（git init + SQLite）的耗时（930 测量）。
- 检索 agent 的范围约束靠 instructions 引导加适配器事后过滤；模型若把名额用在被过滤的文档上，实际返回篇数会少于上限。
- 往返解析依赖固定节格式；memlab 已不限制单元笔记的写入方（dream 的 `correct` 会改本批单元笔记正文），开启 dreaming 前须定解析失败时的兜底。
- 确定性读取要逐篇 `view` 并去行号；单篇超过 16,000 字符时要多次续读（930 测量调用次数与延迟）。

## P14 待裁决项（v4 新增）

memlab v3 删除了空间、`close_unit`、证据、检索的范围参数与逐轮记录，R7 又把笔记读写收为记忆工具形状的 `memory`、检索改为 `agent_retrieve`；以下是本版给出的对应做法，已于 2026-11-24 全部经用户确认：

| # | 条款 | 冲突 | 建议 |
|---|---|---|---|
| D1 | P9 | 评测每样本一个空间 ↔ memlab 一个实例一个宿主、无空间 | 每样本一个进程内 memlab 实例（独立临时 `data_root`，关闭知识检索），结束即删 |
| D2 | P6 | `select(scope, exclude, budget)` ↔ `agent_retrieve(task, instructions?, commit)` | 范围与篇数写进 instructions，适配器返回后按路径机械过滤并截断 |
| D3 | P6 | 逐轮选择日志 ↔ 单次 `reason` | 每次 `agent_retrieve` 一条 `READ_SELECTION`，不再有 `READ_EXPANSION` |
| D4 | P4 | 描述行必填（≤100 字） | `index.headline` → 目标文本 → `summary` 首句 |
| D5 | P6 | `agent_retrieve` 可能返回非单元笔记（dream 产物） | 单元笔记解析成对象，其他按原文渲染 |
| D6 | P12 | 926 已有 v3 产出未提交 | 按 v5 返工后再验收 |
| D7 | P6 | 笔记只能经 `memory` 读取，`view` 返回带行号、可能截断的官方格式 | 适配器 `read_note` 去行号、按 `view_range` 续读；`list_child_notes` 用目录 `view`〔待确认〕 |

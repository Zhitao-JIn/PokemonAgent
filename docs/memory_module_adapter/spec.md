# spec —— Pokemon_Agent 适配独立记忆模块

> 流程位置：intent → **spec** → plan → 落码
> 状态：v3（2026-11-23；v2 基础上按派发令 926 的复核意见修订 P6、P9、P10、P13）
> 依据：`docs/memory_module_adapter/intent.md`（即 memlab intent v3）、memlab `docs/spec.md` v2（下文以 M 条款号引用；memlab 仓库位于 `D:\Users\GummiGu\PycharmProjects\memlab`）。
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
| ActMemory | `harness/task/perceive/store_step_episode_memory.py` 经 `memorize` | transcript 事件 | M2.3 `ingest` |
| TaskMemory | `harness/task/task_done/`（`summarize_task.py`、`mechanical.py`、`fallback.py`） | 单元笔记 `units/…/task/<t>/note.md` | M4.3 `submit_unit_note` |
| EpisodeMemory | `harness/episode/episode_done/`（`summarize_episode.py`、`fallback.py`、`leave_chapter.py`） | 单元笔记 `units/…/episode/<e>/note.md` | 同上 |
| RunMemory | `harness/run/summarize_run/`、`store_run_memory/` | 单元笔记 `units/…/run/<r>/note.md` | 同上 |
| 机械字段（termination、步数、成败等） | 各 Memory 对象内 | 单元笔记的戳块 | 同上 |
| 静态知识 | `memory/knowledge_memory/` + Meilisearch，经 `MemoryToolPort.recall` | **不变**，仍经 `MemoryToolPort.recall` | — |
| 评测样本记忆空间 | `evals/common/shared_memory.py` 经 `/eval/spaces` | 模块空间 | M2.4 |

## P2 领域配置（Pokemon 侧持有）

```yaml
domain: pokemon
purpose: "在宝可梦游戏的多次尝试中，记住屏幕上读不到的目标、计划、验证过的规则与陷阱。"
levels: [campaign, run, episode, task]
event_kinds: [act]
stamp_keys: [termination, summary_source, steps_used, total_acts, steps, acts_used, episodes, succeeded]
index_depth: 2
dream_goals: []
```

- 各层只使用 `stamp_keys` 的子集：task 用 `termination, summary_source, steps_used, total_acts`；episode 用 `termination, summary_source, steps, acts_used`；run 用 `termination, summary_source, episodes, succeeded, acts_used`。
- 文件位置：`pokemon_agent/memory_adapter/domain.yaml`，由唯一装配点读入并传给模块。

## P3 事件转换（ActMemory → Event）

- 适配器函数 `act_to_event(act: ActMemory, campaign_id) -> Event` 与 `event_to_act(event) -> ActMemory`，放在 `pokemon_agent/memory_adapter/events.py`。
- **ActMemory 是原始事实**：已核对，`direct/brain_tool.py::reflect` 用两帧结构化观测机械组装，不调用模型。
- `scope = "campaign/<campaign_id>/run/<run_id>/episode/<episode_id>/task/<task_id>"`。
- `id = "act:<run_id>:<episode_id>:<step>"`。已核对：ActMemory 源码注明 `(episode_id, step)` 是"一步一条，唯一且语义稳定"的坐标；加 `run_id` 前缀以防 episode_id 跨 run 复用。
- `seq = step`。已核对：step 是"本局累计键数，跨 task 连续"，在叶单元内单调。
- `kind = "act"`。
- `text`：适配器渲染的紧凑可读文本——动作、地点（map_id、x、y）、朝向、场景、对话文本、选项、变化列表（`ObservationChange.text`）、before/after 的 RAM 关键差异。**不放** `screen` 全文与帧图。
- `payload`：ActMemory 的 `model_dump()`，**去掉 `before_frame` 与 `after_frame`**（两者是完整 PNG data URI；原图仍在 Pokemon 本地 trace 的 `WRITE_ACT_MEMORY` 条目里）。`event_to_act` 还原时两帧为 `None`。〔未核实：是否有路径读取过往 ActMemory 的帧图；926 核实并在汇报中给结论〕
- "agent 当时为什么这么选"若需要记录，由 Pokemon 扩充 ActMemory 字段，自然进入 `payload` 与 `text`，模块无需改动。

## P4 总结笔记渲染与解析

- 适配器函数对：`render_unit_note(memory) -> (stamp: dict, body: str)` 与 `parse_unit_note(text) -> Memory 对象`，三层各一对，放在 `pokemon_agent/memory_adapter/notes.py`。
- **必须往返无损**：`parse_unit_note(render_unit_note(m))` 与 `m` 去掉图片字段与 `pointers` 后逐字段相等，作为契约测试。原因：下列代码按字段读取这些对象——`brain/interface/domain/episode_summary.py`、`run_summary.py`、`brain/brain.py`、`prompt/records.py`、`prompt/tasks/fragments/memory_records/v7/render_helpers.py`、`memory_tree/v1/assemble.py`、`direct/trace/content.py`、`render.py`，以及 `harness/run/summarize_run/`、`episode_done/leave_chapter.py`。
- 正文结构（markdown，固定顺序，空节也写节标题以便解析）：
  - 一级标题 = `index.headline`；为空时用目标文本。
  - `## 目标`、`## 结论说明`（`reason`）、`## 总结`、`## 可复用模式`、`## 关键决策`、`## 失败点`、`## 质量`（分数与理由）、`## 适用场景`、`## 标签`、`## 检索键`（`index.keys`、`index.evidence`）、`## 正文`（`markdown` 字段）。列表字段一项一行。
  - 层级标识（run_id、episode_id 等）由作用域路径与戳块还原；无法由二者还原的字段（如 `episode_goal_id`、`task_goal_id`、`run_goal`）写在 `## 目标` 节的固定行里。
  - 首帧、末帧图片不进笔记。
- **证据引用**（M3.2）：task 笔记写所覆盖 act 的首尾区间；episode 笔记每个子 task 一条区间；run 笔记不引用事件。均写在 `## 总结` 节末尾。
- `pointers` 字段不再存储：子单元由作用域路径列举，解析时按此重建。
- run 的成功计数来自运行时状态（`summarize_run` 用 `state.episode_outputs`），不依赖读回的笔记。

## P5 写入路径

| 时机 | 现状调用 | 适配后 |
|---|---|---|
| 每一键之后 | `store_step_episode_memory` → `memorize(act)` | `memory_service.ingest([act_to_event(act)])`；task 工作集的本地并入（`merge_memory`）不变 |
| task 结束（LLM、机械、兜底三条分支） | `memorize(task)` | `memory_service.submit_unit_note(scope, stamp, body)` |
| episode 结束 | `memorize(episode)` | 同上；随后 `close_unit(episode scope)` |
| run 结束 | `store_run_memory` → `memorize(run)` | 同上；随后 `close_unit(run scope)` |

- 同一单元的重新总结直接再次 `submit_unit_note`。
- 模块不可达时：本地 trace 照常写；写入失败计入 trace 并在单元结束时重试一次，仍失败则该 run 标记"记忆缺口"，不中断游戏。
- 现有 `memorize` 对 (run_id, episode_id) 的 step 单调前置校验移到适配器，模块侧只做 id 幂等。
- `run_exists(run_id)` 改为 `list_events(run scope, limit=1)` 非空。

## P6 读取路径

| 现状节点 | 现状读取 | 适配后 | 模块接口 |
|---|---|---|---|
| `harness/task/perceive/retrieve_act_memories.py` | 当前 task 的全部 ActMemory | 当前 task 的全部事件 → `event_to_act` | M2.3 `list(task scope)` |
| `harness/episode/perceive/retrieve_task_memories.py`、`episode_done/leave_chapter.py` | 当前 episode 的 task 记忆全集 | 当前 episode 下 task 单元笔记 → `parse_unit_note` | M6 `notes.tree` + `notes.read` |
| `harness/run/perceive/read_plan_context.py::read_run_working_set` | 当前 run 的 episode 记忆全集 | 当前 run 下 episode 单元笔记 → `parse_unit_note` | 同上 |
| `read_plan_context.py::read_run_background` | `read_prior_siblings`，campaign 内除本 run 外 | `select(scope=campaign, exclude=[本 run])` | M6 `select` |
| `harness/episode/perceive/retrieve_episode_index.py` | `read_prior_siblings`，已核对：同 run 内除本 episode 外 | `select(scope=本 run, exclude=[本 episode])` | 同上 |
| `harness/task/perceive/retrieve_task_background.py` | `read_prior_siblings`，本 episode 内除本 task 外 | `select(scope=本 episode, exclude=[本 task])` | 同上 |
| `absorb_task.py`、`absorb_episode.py` | `read_child_memory` 补读子层记忆 | 读子单元笔记 → `parse_unit_note` | M6 `notes.read` |
| 知识检索 | `MemoryToolPort.recall` + 现有 Meilisearch | 不变 | — |

- `select` 的 `purpose` 沿用现有取值，`context` = 现有 `build_situation` 输出，`budget` = 现有 `loop.memory_expansion.<层>` 的 `max_rounds`、`max_expanded`。
- **读取版本**：run 内读笔记一律传 `commit="main"`。开启 dream（930 之后另议）时再定是否改为每个 run 开始 `pin`。
- **渲染**：`select` 返回 markdown 原文，适配器 `parse_unit_note` 成对象后，由提示词片段渲染；`memory_tree` 片段新增 v2，输入为"被选文档列表"（扁平，带 `round`），并在 `pokemon_agent/prompt/registry.json` 中把 `memory_tree` 切到 v2（v1 目录保留）。`memory_records` 片段输入仍是 Memory 对象，不需新版本〔928 以快照测试确认〕。
- **选择日志**：`SelectResult.rounds` 逐轮写入 Pokemon trace，沿用 `READ_SELECTION`、`READ_EXPANSION`，字段映射：`round→selection_round`、`catalog_size→catalog_count`、`selected→selected_ids`、`reason→selection_reason`；`selection_source` 新增取值 `"memory_module"`。`SELECT_EXPANSION_CALL` 不再产生。评测代码不读这两种记录。
- **过往 ActMemory**：默认不装入。

## P7 Agent 工具

- Pokemon 的 LLM 调用经 `brain/providers.py` 的 OpenAI 兼容实现，不走 Anthropic SDK，原生记忆工具（M8.2）不适用。
- 本文不给 Pokemon 的 brain 挂任何记忆工具；读取全部由 harness 驱动。
- 模块的 `select` 与 dreaming 用 Haiku，与 Pokemon 的 brain 模型无关。

## P8 Dreaming 的接入

- 930 之后另议；本文只预留调用点（run 结束后 `dream("correct", …)`，异步），默认关闭。

## P9 装配、Port 与评测服务

- **新增 `MemoryServicePort`**（`pokemon_agent/memory_adapter/port.py`），方法：`ingest`、`submit_unit_note`、`close_unit`、`list_events`、`notes_tree`、`notes_read`、`select`、`spaces_create`、`spaces_export`、`spaces_release`，签名对齐 M2.3、M2.4、M4.3、M6。实现：926 的 `FakeMemoryService`；930 的 memlab 进程内与 REST 两个。
- **`MemoryToolPort` 保留**，承担静态知识召回（`recall`）与 Meilisearch 路径，以及旧评测 `evals/memory_store_recall/` 的使用；927、928 不改它的定义与现有使用方。其动态记忆方法（`memorize`、`index`、`expand`、`run_exists`）在 927、928 之后不再被 harness 调用，在 929 才从协议与实现中移除。
- **三层 runtime 新增依赖字段 `memory_service: MemoryServicePort`**，与现有 `memory: MemoryToolPort` 并存；harness 的动态记忆读写全部改走 `memory_service`，知识召回仍走 `memory`。
- 唯一装配点 `pokemon_agent/build.py` 构造 `memory_service`；927 内为 `FakeMemoryService`（配置项选择），930 换真实实现。配置项 `memory_server_url`、`memory_space` 在 930 前保持现有含义（指向旧 MCP server，供知识召回）。
- **评测记忆空间**：`evals/common/shared_memory.py::eval_memory_space` 现为每个样本 `POST /eval/spaces` 建空间、结束 `DELETE`。927 改为同时为 `memory_service` 建模块空间（`spaces_create(domain_config, seed=None, knowledge_filter=exclude_topics)`），结束时 `spaces_release`；旧 MCP 空间保留给知识召回。`export_memory_dir` 改为 `spaces_export`；`ignore_initial_memory` 含义不变。
- `mcp_servers/memory_server.py` 不在 927、928 中改动；929 移除其动态记忆部分。

## P10 种子转换

- 已核对：仓库记忆根 `memory/` 只有 `knowledge_memory/`；`evals/agent_goal_run/dataset/` 下全部 11 个数据集版本的样本 `initial_memory` 均为 null，**当前没有任何在用的记忆种子目录**。
- 因此 926 只交付转换脚本 `scripts/convert_memory_seeds.py` 与基于合成旧格式种子的测试（夹具在测试内生成，写在 basetemp），**不在数据集目录下产出任何 `.memlab/` 目录**。
- 脚本功能：读入一个旧格式种子目录（`step_memory/`、`task_memory/`、`episode_memory/`、`run_memory/`），输出种子包（`events.jsonl` + `notes/units/…/note.md`）到指定新目录，旧目录不动；生成对账表。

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
- **926 PC1 适配器、Port、Fake 与种子转换脚本**：P2、P3、P4、P9 的 Port 与 Fake、P10。只新增文件。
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
- `select` 由 Haiku 执行，原 selector 用 Pokemon 的 brain 模型；选择质量不同，需新评测衡量。
- 每键一次同步 `ingest` 的延迟（930 测量）。
- 每个评测样本建一个模块空间的耗时（930 测量）。
- 往返解析依赖固定节格式；开启 dreaming 前须定 dream 是否允许改写单元笔记正文。

# plan —— Pokemon_Agent 适配记忆模块

> 流程位置：intent → spec → **plan** → 落码
> 状态：v5（2026-11-24；按适配 spec v6 修订 926–928 的判据与 930 的前置；spec P14 的 D1–D6 已确认，D7 撤销）
> 依据：`docs/memory_module_adapter/spec.md` v6（P 条款）、memlab `docs/spec.md` v3（R7 修订后，契约版本 3，M 条款）。
> 编号：926 = PC1、927 = PC2、928 = PC3、929 = PC4、930 = PC5。

---

## 一、与模块并行的方式

- **不等模块**：926–928 针对仓库内契约等价的 `FakeMemoryService` 开发与测试；930 换成 memlab 实现，跑同一套测试。
- **分支长期不合入主线**：合入须待评测重设计（PC0，另立任务）完成并经用户确认，另议。
- **验收基线**：每个检查点的基线是分支上一个已验收提交，不是 main；验收消息写明父提交。
- **定期并入 main**：用 merge（不 rebase），并入前后各跑一次全量。

## 二、工作位置

- worktree：`D:\Users\GummiGu\PycharmProjects\Pokemon_Agent\.worktrees\memory-module-adapter`，分支 `feat/memory-module-adapter`。
- 基线：设计文档提交主线后的最新 main（提交号派工时写入）。
- venv：主仓库项目根 venv；导入路径须指向 worktree。临时产物放 worktree 根下 `.pytest_tmp_memadapter/`。

## 三、检查点

### 926 PC1 适配器、Port、Fake 与种子转换脚本（P2、P3、P4、P9 的 Port 与 Fake、P10）

只新增文件，不改现有文件：
- `pokemon_agent/memory_adapter/__init__.py`
- `pokemon_agent/memory_adapter/domain.yaml`
- `pokemon_agent/memory_adapter/events.py`
- `pokemon_agent/memory_adapter/notes.py`
- `pokemon_agent/memory_adapter/note_escape.py`
- `pokemon_agent/memory_adapter/port.py`
- `pokemon_agent/memory_adapter/fake.py`
- `pokemon_agent/memory_adapter/fake_rules.py`
- `pokemon_agent/memory_adapter/seed.py`（`load_seed(port, dir)`）
- `pokemon_agent/memory_adapter/retrieve.py`（`agent_retrieve` 包装：生成 instructions、按 `scope` 过滤、截断）
- `scripts/convert_memory_seeds.py`
- `tests/memory_adapter/__init__.py`
- `tests/memory_adapter/test_events.py`
- `tests/memory_adapter/test_notes_roundtrip.py`
- `tests/memory_adapter/test_fake_contract.py`
- `tests/memory_adapter/test_retrieve_filter.py`
- `tests/memory_adapter/test_convert_seeds.py`

数据集种子目录：全部 11 个数据集版本的 `initial_memory` 均为 null，**不产出任何 `.memlab/` 目录，数量为 0**；转换脚本只用测试内生成的合成旧格式种子验证。

完成判据：
- 往返测试覆盖三层对象，各至少 5 个样本，取自现有测试夹具与合成数据。
- `FakeMemoryService` 的契约测试覆盖 M2.3、M4.3、M6 的签名与核心行为：事件幂等与列举顺序；`units_note` 按作用域整篇替换、描述必填与 100 字截断、戳块值单行；`agent_retrieve` 的 `{task, instructions, commit}` 入参与 `{commit, notes[{id, scope, title, description, text}], reason, usage, error}` 返回（Fake 按脚本选笔记，不调用模型）。
- 适配器 `agent_retrieve` 包装的机械过滤（按 `scope`：允许前缀、排除作用域、无 `scope` 的保留、篇数上限）有单独测试；`parse_unit_note` 能解析检索结果的 `text`（跳过描述行与戳块）。
- 转换脚本对合成种子的对账一致，产物能经 `load_seed` 装入一个新的 `FakeMemoryService`。
- 记录 ActMemory `text` 体量分布（最大、p95、中位数）。
- 核实"是否有路径读取过往 ActMemory 帧图"，结论与证据写进汇报。

### 927 PC2 写入路径与评测服务（P5、P9）

- 生产代码：
  - `pokemon_agent/build.py`
  - `pokemon_agent/harness/task/task_runtime.py`、`pokemon_agent/harness/episode/episode_runtime.py`、`pokemon_agent/harness/run/runtime.py`（新增 `memory_service` 字段，`memory` 保留）
  - `pokemon_agent/harness/task/perceive/store_step_episode_memory.py`
  - `pokemon_agent/harness/task/task_done/summarize_task.py`、`mechanical.py`、`fallback.py`
  - `pokemon_agent/harness/episode/episode_done/summarize_episode.py`、`fallback.py`、`leave_chapter.py`、`close_episode.py`
  - `pokemon_agent/harness/run/store_run_memory/__init__.py`
  - `pokemon_agent/harness/run/summarize_run/__init__.py`、`fallback.py`
  - `evals/common/shared_memory.py`、`evals/common/eval_services.py`、`evals/agent_goal_run/solver/run_process.py`
- 测试：
  - `tests/_harness_fixtures/brain.py`、`tests/_harness_fixtures/node_io.py`、`tests/_harness_fixtures/memory.py`
  - `tests/harness/task/test_store_step_memory_dialog.py`、`test_task_summary_fallback.py`、`test_task_entry_error_summary.py`
  - `tests/harness/episode/test_episode_memory_chapter.py`、`test_episode_error_summary.py`、`test_frozen_episode_plan.py`
  - `tests/harness/run/test_run_memory_write.py`
  - `tests/evals/test_eval_services.py`、`test_eval_service_wiring.py`、`test_shared_memory_integration.py`
- 不改：`pokemon_agent/direct/interface/ports.py`、`pokemon_agent/direct/interface/__init__.py`、`pokemon_agent/mcpclient/`、`evals/memory_store_recall/`、`pokemon_agent/mcp_servers/`。
- 完成判据：FakeLLM 一局端到端后，Fake 中事件数等于按键数、单元笔记数等于 task + episode + run 数、戳块与对象字段一致、每篇笔记有描述行；评测单样本为 `memory_service` 新建一个实例（927 内为新 Fake）、跑完、导出（复制数据目录）、关闭并删除；用户本机全量测试数字。

### 928 PC3 读取路径（P6）

- 生产代码：
  - `pokemon_agent/harness/memory_reads.py`
  - `pokemon_agent/harness/task/perceive/retrieve_act_memories.py`、`retrieve_task_background.py`
  - `pokemon_agent/harness/episode/perceive/retrieve_task_memories.py`、`retrieve_episode_index.py`、`absorb_task.py`
  - `pokemon_agent/harness/run/perceive/read_plan_context.py`、`absorb_episode.py`
  - 子层输出上抛所需的 task / episode 输出类型与传递点（派工前核实精确路径后补入）
  - `pokemon_agent/prompt/tasks/fragments/memory_tree/v2/assemble.py`、`meta.json`、`prompt.md`（新增；v1 不动）
  - `pokemon_agent/prompt/registry.json`（`memory_tree` 切到 v2）
  - `pokemon_agent/direct/trace/content.py`、`parse.py`、`render.py`（仅当 `selection_source` 新取值需要时）
- 测试：
  - `tests/harness/memory_reads/` 下全部测试文件
  - `tests/harness/layered_context/` 下全部测试文件
  - `tests/harness/episode/test_episode_index.py`、`tests/harness/run/test_run_scope_context.py`
  - `tests/prompt/test_d9_render_goldens.py`、`golden_cases.py`、`test_golden_baseline.py` 及其快照文件
  - `tests/prompt/test_registry.py`、`tests/prompt/test_registry_switch.py`（仅当 registry 改动需要时）
  - `tests/direct/trace/test_trace_render.py`
- 完成判据：FakeLLM 端到端通过；每次 `agent_retrieve` 在 trace 中有一条 `READ_SELECTION`（来源 `memory_module`，带过滤掉的 `id`、`usage`、`error`）；`retrieve_act_memories`、`retrieve_task_memories`、`read_run_working_set`、`absorb_*` 不再调用模块，改用子层输出，不再产生 `READ_EXPANSION`；harness 运行路径上对 `MemoryToolPort` 的 `index` / `expand` / `memorize` / `run_exists` 调用为零（替身断言）；`memory_records` 是否需要新版本的结论写进汇报；用户本机全量测试数字。

### 929 PC4 移除与封存

派工前按 spec P11 逐项核实后另报完整清单。前置：930 通过且用户确认合入方向。

### 930 PC5 接真实 memlab

派工前另报完整清单。前置：memlab 返工（intent v4 / spec v3，R7 提交 `25053f0`，契约版本 3）已完成，真实 Haiku 冒烟（检索 agent + `correct`）已通过。内容：进程内实现（`memlab.assemble`）与 REST 实现（`memlab serve`）两个 `MemoryServicePort`，跑 926 的同一套契约测试；测量每键 `ingest` 延迟与每样本建实例耗时。

## 四、执行顺序与派工

- 926 已在 v3 下开工（未提交产出在 `.claude/worktrees/memory-module-pc1-adapter-c1553a`），须按 spec v6 返工后再验收。
- 926–928 派给一个全新 Claude Code 会话，每个检查点做完停下汇报，由设计侧验收、在分支上提交后放行下一个（927、928 须待主 session 对其派发令生效）。
- 929、930 另行派工。

## 五、验收

- JUnit XML 的 `<testsuite>` 属性为唯一数字来源；926 为纯新增，可用沙箱口径；927、928 含生产代码改动，用用户本机全量。
- 每个检查点给出改动文件清单、`git status --porcelain` 摘要、changelog 条目文本（四段式，带编号）、父提交。

## 六、停止条件

- 立即停：超出允许清单；需要删除文件；需要修改 memlab 仓库；需要调用付费模型；需要执行被禁止的 Git 命令；与并行任务文件冲突。
- 记录后继续：已知超时与已知不稳定用例；spec 待核实项与代码不符（按代码事实处理，汇报中列为偏差）。

## 七、风险

- `FakeMemoryService` 与 memlab 行为不一致：以 M 条款写 Fake 的契约测试，930 用同一套测试检验真实实现。
- 读取切换后旧评测分数不可比：不设对等门槛，以新评测为准。

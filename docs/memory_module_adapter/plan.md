# plan —— Pokemon_Agent 适配记忆模块

> 流程位置：intent → spec → **plan** → 落码
> 状态：v15（2026-11-25 21:50；929 验收后补注：trace 链路名保留、派工须写明外部模型工具、AGENTS/CLAUDE 分支提交待裁决）
> v14 说明：（2026-11-25 21:30；929 追加放行（四）：tests/prompt/test_registry.py 一行断言）
> v13 说明：（2026-11-25 16:00；929 追加放行（三）：两个活动提示词单元的 meta.json 只同步 hash）
> v12 说明：（2026-11-25 15:35；929 第二次追加放行 10 个文件：选择器装配与夹具、retrieve 模型链路一并删除；写明配置键删除的兼容影响）
> v11 说明：（2026-11-25 15:20；929 执行方删除前停下报出清单外命中，追加放行 4 个文件并写明 grep 豁免）
> v10 说明：（2026-11-25 14:20；按 spec v11：memory_store_recall 只删动态部分；929 前先做 M1；记入与 924 的先后与串行共享文件）
> v9 说明：（2026-11-25；930 通过（`02a089d`）；用户定合入方向为"929 在分支上做完再整体合入"；929 按 spec v10 P12 写出清单）
> v8 说明：（2026-11-25；927 与 928 连续完成、合并验收为一个提交；两者实际改动 126 个文件，超出下文清单的部分已于 2026-11-25 由用户追认，见第三节"927–928 验收记录"）
> v7 说明：（2026-11-24；按 spec v8 把三层兜底路径的读取改造补入 928 清单；同日改为新执行方会话、新 worktree）
> v6 说明：（2026-11-24；按 spec v7：接入层归位到现有 tool 层、只经 MCP、评测每样本一个服务进程、三层背景读取同构、删除 run 存在性检查）
> 依据：`docs/memory_module_adapter/spec.md` v7（P 条款）、memlab `API.md`（契约版本 3）。
> 编号：926 = PC1、927 = PC2、928 = PC3、929 = PC4、930 = PC5。本线不走统筹，由设计侧直接派工、验收、提交。

---

## 一、方式

- 926–928 针对测试替身 `FakeMemlabMcpTool` 开发与测试；930 起真实 memlab MCP 服务跑同一套契约测试与端到端。
- 分支长期不合入主线；合入须待评测重设计（PC0，另立任务）完成并经用户确认。
- 每个检查点的验收基线是分支上一个已验收提交；定期以 merge 并入 main，前后各跑一次全量。

## 二、工作位置

- worktree：`D:\Users\GummiGu\PycharmProjects\Pokemon_Agent\.worktrees\memlab-adapter`，分支 `feat/memlab-adapter`，基线 `8306dc4`（含本 plan 与 spec v8）。926–928 由一个新的执行方会话在这里做，设计侧在该分支上提交。
- 弃用：`.worktrees/memory-module-adapter`（`feat/memory-module-adapter`，45348f0）与 `.claude/worktrees/memory-module-pc1-adapter-c1553a`（v3 下的未提交产出）。后者的文件可只读参考、搬用其中逻辑，不在其中工作；两者由用户事后清理。
- venv：主仓库 `.venv`，导入路径须指向上述 worktree。临时产物放 worktree 根下 `.pytest_tmp_memadapter/`。

## 三、检查点

### 926 PC1 接入层（spec P2、P3、P4、P9、P10）

修改（只改导出）：
- `pokemon_agent/direct/interface/ports.py`（新增 `MemlabToolPort`）
- `pokemon_agent/direct/interface/__init__.py`
- `pokemon_agent/schemas/harness/communication/__init__.py`
- `pokemon_agent/mcpclient/__init__.py`

新增：
- `pokemon_agent/schemas/harness/communication/FromHarnessToMemlabToolIngestReq.py`、`FromHarnessToMemlabToolIngestResp.py`
- `pokemon_agent/schemas/harness/communication/FromHarnessToMemlabToolUnitsNoteReq.py`、`FromHarnessToMemlabToolUnitsNoteResp.py`
- `pokemon_agent/schemas/harness/communication/FromHarnessToMemlabToolRetrieveReq.py`、`FromHarnessToMemlabToolRetrieveResp.py`
- `pokemon_agent/mcpclient/memlab_tool.py`（`MemlabMcpTool`，裸 MCP 调用）
- `pokemon_agent/mcpclient/memlab_local.py`（`MemlabTool`，端口实现与信封转换）
- `pokemon_agent/mcpclient/memlab_events.py`（`act_to_event`、`event_to_act`）
- `pokemon_agent/mcpclient/memlab_notes.py`（`render_unit_note`、`parse_unit_note`、戳块常量、笔记文本格式）
- `memlab_service.yaml`（仓库根，memlab 服务配置模板）
- `scripts/convert_memory_seeds.py`
- `tests/_harness_fixtures/memlab.py`（`FakeMemlabMcpTool`）
- `tests/mcpclient/memlab_tool/test_events.py`
- `tests/mcpclient/memlab_tool/test_notes_roundtrip.py`
- `tests/mcpclient/memlab_tool/test_fake_contract.py`
- `tests/mcpclient/memlab_tool/test_facade.py`
- `tests/scripts/test_convert_memory_seeds.py`

完成判据：
- 往返测试覆盖三层对象，各至少 5 个样本（现有测试夹具与合成数据），经 memlab 笔记文本格式往返。
- 替身契约测试覆盖 spec P10 列出的全部行为。
- 门面测试：`MemlabTool` 包替身，三个端口方法的信封进出正确；`retrieve` 对单元总结填出 Memory 对象，对无 `scope` 笔记 `memory=None`，解析失败写进 `error`。
- 转换脚本对合成种子对账一致，并能装入一个新的替身。
- ActMemory `text` 体量分布（最大、p95、中位数）；"是否有路径读取过往 ActMemory 帧图"的结论与证据。
- `import pokemon_agent.direct.interface` 后 `sys.modules` 里没有 `mcpclient.memlab_*`（抽象与实现分出口）。
- 全量测试失败名单与基线相比差集为空。

### 927 PC2 写入路径与评测服务（spec P5、P9 的 runtime 与装配、P11）

生产代码：
- `pokemon_agent/build.py`
- `pokemon_agent/settings/schema/deployment.py`、`config.json`（新增 `services.memlab_server_url`、`services.memlab_token_env`；`config_snapshots/` 是否需同步，派工前核实）
- `pokemon_agent/harness/task/task_runtime.py`、`episode/episode_runtime.py`、`run/runtime.py`（新增 `memlab` 字段）
- `pokemon_agent/harness/task/perceive/store_step_episode_memory.py`
- `pokemon_agent/harness/task/task_done/summarize_task.py`、`mechanical.py`、`fallback.py`
- `pokemon_agent/harness/episode/episode_done/summarize_episode.py`、`fallback.py`、`leave_chapter.py`
- `pokemon_agent/harness/run/store_run_memory/__init__.py`
- `pokemon_agent/harness/run/run_entry.py`（删除 run 存在性检查）
- `evals/common/memlab_instance.py`（新增）
- `evals/common/shared_memory.py`、`evals/common/eval_services.py`、`evals/agent_goal_run/solver/run_process.py`

测试：
- `tests/_harness_fixtures/brain.py`、`node_io.py`、`memory.py`
- `tests/harness/task/test_store_step_memory_dialog.py`、`test_task_summary_fallback.py`、`test_task_entry_error_summary.py`
- `tests/harness/episode/test_episode_memory_chapter.py`、`test_episode_error_summary.py`、`test_frozen_episode_plan.py`
- `tests/harness/run/test_run_memory_write.py`
- `tests/harness/run/test_run_id_guard.py`（检查已删除：授权一次 `git rm`）
- `tests/evals/test_eval_services.py`、`test_eval_service_wiring.py`、`test_shared_memory_integration.py`
- `tests/evals/test_memlab_instance.py`（新增；用替身可执行文件验证起停、探活、删目录）

不改：`MemoryToolPort` 的定义、`mcpclient/memory_*`、`evals/memory_store_recall/`、`mcp_servers/`、知识召回路径。
注意：`task_done/fallback.py`、`episode_done/fallback.py` 在 927 只改写入（提交改走 `memlab.units_note`）；其中从存储读取的部分（`read_task_acts` 等）保持原样，留给 928。

完成判据：FakeLLM 一局端到端后，替身中事件数等于按键数、单元总结数等于 task + episode + run 数、戳块与对象字段一致、每篇有描述；评测单样本经 `memlab_instance` 起停（替身可执行文件）、导出、删目录；全量测试差集为空。

### 928 PC3 读取路径（spec P6）

生产代码：
- `pokemon_agent/harness/memory_reads.py`（新增 `retrieve_background` 与层范围表）
- `pokemon_agent/harness/run/perceive/retrieve_run_background.py`（新增）、`read_plan_context.py`、`absorb_episode.py`、`__init__.py`
- `pokemon_agent/harness/episode/perceive/retrieve_episode_background.py`（由 `retrieve_episode_index.py` 改名：授权一次 `git mv`）、`retrieve_task_memories.py`、`absorb_task.py`、`__init__.py`
- `pokemon_agent/harness/episode/episode_done/leave_chapter.py`
- `pokemon_agent/harness/task/perceive/retrieve_act_memories.py`、`retrieve_task_background.py`
- 兜底路径（spec D12）：`pokemon_agent/harness/task/task_entry.py`、`task/task_done/fallback.py`、`episode/episode_done/fallback.py`、`run/summarize_run/fallback.py`
- 子层输出上抛涉及的 task / episode 输出类型与传递点（派工前核实精确路径后补入）
- `pokemon_agent/prompt/tasks/fragments/memory_tree/v2/assemble.py`、`meta.json`、`prompt.md`（新增；v1 不动）
- `pokemon_agent/prompt/registry.json`
- `pokemon_agent/direct/trace/content.py`、`parse.py`、`render.py`（仅当新字段需要时）

测试：
- `tests/harness/memory_reads/` 下全部
- `tests/harness/layered_context/` 下全部
- `tests/harness/episode/test_episode_index.py`、`tests/harness/run/test_run_scope_context.py`
- 兜底路径相关：`tests/harness/task/test_task_summary_fallback.py`、`test_task_entry_error_summary.py`，`tests/harness/episode/test_episode_scope_requests.py`、`test_episode_error_summary.py`，`tests/harness/run/test_run_memory_write.py`
- 其他引用 `retrieve_episode_index` 的测试（派工前 grep 补入）
- `tests/prompt/test_d9_render_goldens.py`、`golden_cases.py`、`test_golden_baseline.py` 及快照；`test_registry.py`、`test_registry_switch.py`（仅当需要时）
- `tests/direct/trace/test_trace_render.py`

完成判据：三层背景读取文件与函数同构，只差层范围表（以 AST 或结构测试核对）；每次检索一条 `READ_SELECTION`（来源 `memory_module`，带被过滤 id、usage、error）；不再产生 `READ_EXPANSION`；`retrieve_act_memories`、`retrieve_task_memories`、`read_run_working_set`、`leave_chapter`、`absorb_*` 以及三层兜底路径（`task_entry.py` 异常结算、三个 `fallback.py`）不再调用任何记忆端口；`AgentError` 异常结算时带出的 act 与异常前最后一次快照的工作集一致（测试断言）；harness 运行路径上对 `MemoryToolPort` 的 `index` / `expand` / `memorize` / `run_exists` 调用为零；`memory_records` 是否需要新版本的结论；全量测试差集为空。

### 927–928 验收记录（2026-11-25）

- 执行方连续完成 927 与 928，中间未停；两者改动同一批文件，无法拆分，合并为分支上的一个提交，正文含两条 changelog 条目。父提交 `50dd746`（926）。
- JUnit（用户本机全量，设计侧以 Python 解析 XML 复核）：926 基线 3227 / 0 / 0 / 77；927 全量 3231 / 0 / 0 / 77；928 全量 3238 / 0 / 0 / 77（tests / failures / errors / skipped）。
- 实际改动 126 个文件（117 修改、8 新增、1 重命名）。超出上文 927、928 清单的部分属于连带改动，已追认：
  - 背景类型改为 `RetrievedNote`：`schemas/harness/communication/FromHarnessToBrainTool{ChooseOnce,Decompose,Judge,PlanOnce,Summarize,SummarizeRun,SummarizeTask}Req.py`、`TraceMemoryReq.py`；`prompt/__init__.py`、`prompt/records.py`、`prompt/tasks/{decide_action,decompose,judge_success,run_plan,summarize,summarize_run,summarize_task}/params.py`、`prompt/tasks/fragments/{memory_tree,scope_material}/params.py`；`direct/judge_prompt_params.py`。
  - 子层输出携带总结与 act：`schemas/harness/domain/{task_io,episode_io}.py`；各层 `*_state.py`、`*_entry.py`、`act/dispatch*.py`、`act/settle_*_error.py`、`episode_done/error_summary.py`、`task_done/{__init__,close_task}.py`。
  - 写入辅助：新增 `harness/memory_writes.py`。
  - 探活：`mcpclient/client.py`（`require_ready`）。
  - 其他：`scripts/context_read_audit.py`；以及随之修改的测试（`tests/_harness_fixtures/{harness,prompt_text}.py`、`tests/harness/**`、`tests/prompt/test_{gateway,memory_tree_render}.py`、`tests/memory/test_memory_index_lines.py`、`tests/integration/test_brain_scope_consistency.py`、`tests/settings/test_build_real_config.py`、`tests/evals/agent_goal_run/*`），新增 `tests/harness/layered_context/test_memlab_background.py`、`tests/harness/run/test_memlab_write_integration.py`。
- 精确文件清单以分支提交的 `git show --stat` 为准。

### 929 PC4 移除与封存

前置已满足：930 通过（`02a089d`）；用户定合入方向为在本分支做完 929 后整体合入（合入仍待 PC0 评测重设计与用户确认）。设计侧先在 `02a089d` 打 tag `pre-memory-module`。

顺序（主 session 2026-11-25 裁决）：929 排在 926、927–928、930 全部验收记账之后；派工前设计侧先做 M1（`git merge --no-ff main` 进分支，不 rebase），使分支含 925b 的知识数据集与 924 的改动，再按合并后的代码复核本清单。
与 924 的先后：`tests/_harness_fixtures/prompt_text.py` 由 924 先改（主线）；929 只在 M1 把 924 并入分支之后再改它。924 未合入主线前不派 929。
同分支串行的共享文件（与 926–928 同一分支，不构成并行冲突，929 条目须逐文件说明改动）：`config.json`、`pokemon_agent/settings/schema/memory.py`、`pokemon_agent/settings/schema/models.py`、`pokemon_agent/prompt/registry.json`、`evals/registry.py`。

范围：spec v11 P12.1–P12.2 全部；P12.3 列出的不动。

授权：本检查点单独授权 `git rm`（只限下列"删除"清单内的路径）。

允许清单（2026-11-25 定；超出即停）：
- 删除：P12.1 列出的全部文件与目录，以及下列测试中**全部用例只测被删内容**的文件（其余改）。
- 修改：P12.2 涉及的源文件，即分支上命中旧路径符号的以下文件：
  - `config.json`
  - `evals/common/legacy_requests/decompose.py`
  - `evals/common/legacy_requests/judge.py`
  - `evals/common/legacy_requests/plan.py`
  - `evals/registry.py`
  - `pokemon_agent/brain/__init__.py`
  - `pokemon_agent/brain/brain.py`
  - `pokemon_agent/brain/interface/__init__.py`
  - `pokemon_agent/brain/interface/brain_port.py`
  - `pokemon_agent/brain/interface/domain/__init__.py`
  - `pokemon_agent/brain/interface/domain/memory_selection.py`
  - `pokemon_agent/direct/brain_tool.py`
  - `pokemon_agent/direct/interface/__init__.py`
  - `pokemon_agent/direct/interface/ports.py`
  - `pokemon_agent/direct/judge_prompt_params.py`
  - `pokemon_agent/direct/node_brain_factory.py`
  - `pokemon_agent/direct/trace/render.py`
  - `pokemon_agent/errors.py`
  - `pokemon_agent/harness/episode/episode_done/fallback.py`
  - `pokemon_agent/harness/episode/episode_done/leave_chapter.py`
  - `pokemon_agent/harness/episode/episode_runtime.py`
  - `pokemon_agent/harness/episode/episode_state.py`
  - `pokemon_agent/harness/episode/perceive/retrieve_knowledge_semantic_memory.py`
  - `pokemon_agent/harness/memory_reads.py`
  - `pokemon_agent/harness/run/perceive/retrieve_run_knowledge.py`
  - `pokemon_agent/harness/run/run_state.py`
  - `pokemon_agent/harness/run/runtime.py`
  - `pokemon_agent/harness/run/summarize_run/__init__.py`
  - `pokemon_agent/harness/run/summarize_run/fallback.py`
  - `pokemon_agent/harness/task/perceive/retrieve_task_knowledge.py`
  - `pokemon_agent/harness/task/task_done/fallback.py`
  - `pokemon_agent/harness/task/task_done/mechanical.py`
  - `pokemon_agent/harness/task/task_runtime.py`
  - `pokemon_agent/harness/task/task_state.py`
  - `pokemon_agent/mcp_servers/eval_memory.py`
  - `pokemon_agent/mcp_servers/eval_spaces.py`
  - `pokemon_agent/mcp_servers/memory_server.py`
  - `pokemon_agent/mcp_servers/space_port.py`
  - `pokemon_agent/mcpclient/memlab_notes.py`
  - `pokemon_agent/mcpclient/memory_local.py`
  - `pokemon_agent/mcpclient/memory_tool.py`
  - `pokemon_agent/memory/__init__.py`
  - `pokemon_agent/memory/embedding_provider.py`
  - `pokemon_agent/memory/fastembed_reranker.py`
  - `pokemon_agent/memory/fastembed_text.py`
  - `pokemon_agent/memory/index_metadata.py`
  - `pokemon_agent/memory/ports.py`
  - `pokemon_agent/memory/recall.py`
  - `pokemon_agent/memory/reranker_provider.py`
  - `pokemon_agent/memory/retrieval.py`
  - `pokemon_agent/memory/store.py`
  - `pokemon_agent/prompt/__init__.py`
  - `pokemon_agent/prompt/records.py`
  - `pokemon_agent/prompt/registry.json`
  - `pokemon_agent/prompt/tasks/fragments/memory_tree/v1/assemble.py`
  - `pokemon_agent/prompt/tasks/fragments/memory_tree/v2/assemble.py`
  - `pokemon_agent/prompt/tasks/run_plan/v13/assemble.py`
  - `pokemon_agent/prompt/tasks/select_expansion/params.py`
  - `pokemon_agent/prompt/tasks/select_expansion/v2/assemble.py`
  - `pokemon_agent/prompt/tasks/select_expansion/v2/meta.json`
  - `pokemon_agent/schemas/harness/__init__.py`
  - `pokemon_agent/schemas/harness/communication/FromHarnessToBrainToolChooseOnceReq.py`
  - `pokemon_agent/schemas/harness/communication/FromHarnessToBrainToolDecomposeReq.py`
  - `pokemon_agent/schemas/harness/communication/FromHarnessToBrainToolJudgeReq.py`
  - `pokemon_agent/schemas/harness/communication/FromHarnessToBrainToolPlanOnceReq.py`
  - `pokemon_agent/schemas/harness/communication/FromHarnessToBrainToolSelectExpansionReq.py`
  - `pokemon_agent/schemas/harness/communication/FromHarnessToBrainToolSelectExpansionResp.py`
  - `pokemon_agent/schemas/harness/communication/FromHarnessToBrainToolSummarizeReq.py`
  - `pokemon_agent/schemas/harness/communication/FromHarnessToBrainToolSummarizeRunReq.py`
  - `pokemon_agent/schemas/harness/communication/FromHarnessToBrainToolSummarizeTaskReq.py`
  - `pokemon_agent/schemas/harness/communication/FromHarnessToMemoryToolExpandReq.py`
  - `pokemon_agent/schemas/harness/communication/FromHarnessToMemoryToolExpandResp.py`
  - `pokemon_agent/schemas/harness/communication/FromHarnessToMemoryToolIndexReq.py`
  - `pokemon_agent/schemas/harness/communication/FromHarnessToMemoryToolIndexResp.py`
  - `pokemon_agent/schemas/harness/communication/FromHarnessToMemoryToolMemorizeReq.py`
  - `pokemon_agent/schemas/harness/communication/FromHarnessToMemoryToolMemorizeResp.py`
  - `pokemon_agent/schemas/harness/communication/FromHarnessToMemoryToolRunExistsReq.py`
  - `pokemon_agent/schemas/harness/communication/FromHarnessToMemoryToolRunExistsResp.py`
  - `pokemon_agent/schemas/harness/communication/TraceMemoryReq.py`
  - `pokemon_agent/schemas/harness/domain/trace_kind.py`
  - `pokemon_agent/schemas/memory/__init__.py`
  - `pokemon_agent/schemas/memory/datastore/episode_memory.py`
  - `pokemon_agent/schemas/memory/datastore/index_row.py`
  - `pokemon_agent/schemas/memory/datastore/knowledge.py`
  - `pokemon_agent/schemas/memory/datastore/memory_tree.py`
  - `pokemon_agent/schemas/memory/datastore/run_memory.py`
  - `pokemon_agent/schemas/memory/datastore/task_memory.py`
  - `pokemon_agent/settings/schema/memory.py`
  - `pokemon_agent/settings/schema/models.py`
  - `pokemon_agent/trace/interface/trace_port.py`
  - `pokemon_agent/trace/store.py`
  - `scripts/context_read_audit.py`
  - `scripts/convert_memory_seeds.py`
  - `scripts/smoke_chain_fixed.py`
- 新增：`evals/common/legacy_requests/memory_tree.py`。
- 追加放行（2026-11-25 15:20，执行方删除前核对发现）：
  - `tests/harness/task/test_store_step_memory_dialog.py`（修改）：现经旧替身 `_Memory.memorize()` 收集写入载荷；改为从 memlab 写入结果（`FakeMemlabMcpTool` 收到的事件经 `memlab_events` 还原）断言，RAM、帧、脚本结果三项原有行为断言保留。
  - `pokemon_agent/harness/task/task_done/summarize_task.py`、`pokemon_agent/harness/episode/episode_done/summarize_episode.py`、`pokemon_agent/mcp_servers/__init__.py`（只改 docstring 文字，按现行 memlab 写入与知识召回描述，不改代码）。
- 追加放行（二）（2026-11-25 15:31 主 session 裁定接受；执行方删完 P12.1 的 33 个文件后因 `build.py` 停下，设计侧对 `479ce6a` 全量补查后一次报齐）：
  - A 选择器装配与夹具（只删 `selector`）：`pokemon_agent/build.py`（第 173、187、200 行 `selector=run_brain.selector`）、`tests/_harness_fixtures/harness.py`（`selector=SelectorDouble()` 三处及 import）、`tests/prompt/test_wiring.py`（`tool.selector` 断言）、`tests/settings/test_build_real_config.py`（装配字段列表的 `"selector"`，及对 `models.retrieve` 的断言）。
  - B `retrieve` 模型链路（只服务选择器；用户 15:27："我怕另起一项后忘记了，你可以现在就删。"）：`pokemon_agent/brain/interface/llm_config.py`（`BrainLlmConfig.retrieve`）、`pokemon_agent/brain/build_llm_providers.py`（`build_retrieve_provider`）、`evals/common/node_rerender.py`（对它的录制与 patch）、`tests/settings/test_models_schema.py`（样例中的 `retrieve` 段）、`tests/settings/test_progressive_retrieve_config.py`（只删 `test_retrieve_link_is_configured_independently_of_plan`）、`tests/settings/test_required_settings.py`（缺 `models.retrieve` 报错的用例）。随 B 改的清单内文件：`config.json`（`models.retrieve` 及两处 profile 中的 `retrieve` 段）、`settings/schema/models.py`、`brain/brain.py`（`retrieve_llm` 与展开方法）、`direct/brain_tool.py`、`direct/node_brain_factory.py`（链路名去掉 `"retrieve"`）。
  - 不动：`loop.memory_expansion`（新三层背景读取仍以 `max_expanded` 作每层笔记上限）。
  - 已核实不相干：`pokemon_agent/harness/memory_reads.py:476` 的 `memlab.retrieve(...)` 与 `tests/mcpclient/memlab_tool/test_facade.py:47` 的 `tool.retrieve(...)` 是 `MemlabToolPort.retrieve`（memlab 新路径的检索操作），与 `models.retrieve` 模型链路无关，保留。
  - 兼容影响：`config.json` 删除 `models.retrieve`、`settings/schema/models.py` 删除 `run.select_expansion` 档位后，配置段为 `extra="forbid"`，用户本地覆盖配置若仍含这两项会在加载时报错；合入后由用户侧同步删除。929 条目与契约触点须写明。
- 追加放行（三）（2026-11-25 15:55 主 session 裁定接受；理由同 902 先例）：提示词模块对活动版本做哈希校验（`prompt/registry.py` 的 `load_unit` 比对 `meta.json` 的 `hash` 与 `prompt/meta.py::version_hash`：依次对 `assemble.py`、`prompt.md` 字节做 CRLF→LF 归一后的 SHA-256）。清单内两个组装文件删去旧 `MemoryTreeNode` 背景的死分支后须同步：
  - `pokemon_agent/prompt/tasks/fragments/memory_tree/v2/meta.json`：只改 `hash`，`8ccf0f7c68fe11a1cff23acdf561ebd111896d53a3520ba6716a00c742004087` → `f787153a387dc9a918edeb3536feef4a541e2d14610d804a1cb81d579171112a`
  - `pokemon_agent/prompt/tasks/run_plan/v13/meta.json`：只改 `hash`，`255532a6a028c87d03fd8478e618ee87fa4501477f1dbf6be11aabb1c79c5e53` → `b4e855ffa463416872940e9e7181346c1f6870cf8096de37d9103144aae3fc69`
  - 新值为设计侧按 2026-11-25 16:00 worktree 中的源码用 `version_hash` 算法计算。执行方须在 `assemble.py` 最终改完后用 `version_hash` 重新计算并写入；若与上值不同，以重新计算为准，并在汇报中写明差异原因。
  - 不升版本号、不改 registry、不改 `prompt.md`。`tests/prompt/golden` 下 `.prompt.txt` 任何变化即停并报。
  - 执行方已核对全部活动单元，只此两项失配；929 条目须写明这一结论与检查方式（对 registry 每个活动单元比对 `meta.json` 的 `hash` 与 `version_hash`）。
- 追加放行（四）（2026-11-25 21:26 主 session 裁定接受）：`tests/prompt/test_registry.py` 第 70 行 `assert len(versions) == 31` 改为 `30`，只改这一行。理由：`registry.json` 删除 `select_expansion` 后活动单元由 31 变 30。`tests/_doubles/memory.py` 整文件删除属测试清单内，不另批。
- 929 验收须写明：最终全量 JUnit 与执行环境（代理变量、`DEEPSEEK_API_KEY`、`MEILI_MASTER_KEY`、导入路径）；整文件删除的 31 个测试逐个列出原用例数（合计 141）；符号残留只允许 trace 种类常量与渲染解析、`legacy_requests/` 冻结副本及两项豁免；配置不兼容（`models.retrieve`、`run.select_expansion`、`memory` 节五个键）；帧断言三项还原来源与哈希检查方式。预期 3243 − 141 − 56 = 3046，即 3046/0/0/81。
- 929 验收后补注（2026-11-25 21:50）：
  - `tests/_harness_fixtures/node_io.py:833` 的 `MODEL_CALL_LINKS` 保留 `"select_expansion"`：与 `direct/trace/render.py` 的 `_CALL_LINK` 同源，按"trace 种类保留"处理，历史 trace 中的该链路名仍须可解析、可渲染（主 session 21:43 认可）。
  - 派工约定：此后本线每条派工消息写明执行方能否使用外部模型工具或子 agent（以及允许哪些）；不写即不允许。929 期间接手执行方使用了两个子 agent（deepseek-v4-pro、glm-5.4），已如实记账。
  - **待裁决**：分支提交 `9a19f4e`（父 `c48d8f6`，只改 `AGENTS.md`、`CLAUDE.md`，跟进 929 的架构描述）不在 929 允许清单内，且在验收提交之后、未先报。已补【追加放行申请】929（五），主 session 裁决前不视为放行，929 验收仍以 `c48d8f6` 为准。
- 测试（删除或修改）：
  - `tests/_doubles/memory.py`
  - `tests/_doubles/memory_server.py`
  - `tests/_harness_fixtures/memory.py`
  - `tests/_harness_fixtures/node_io.py`
  - `tests/_harness_fixtures/prompt_text.py`
  - `tests/brain/plan/test_plan_image_channels.py`
  - `tests/brain/select_expansion/test_fixed_selector.py`
  - `tests/brain/select_expansion/test_progressive_brain.py`
  - `tests/brain/summarize/test_summarize_run.py`
  - `tests/direct/prompts/test_decide_action_prompt.py`
  - `tests/direct/test_call_warnings.py`
  - `tests/direct/test_episode_judge_images.py`
  - `tests/direct/test_node_thinking.py`
  - `tests/direct/test_scope_image_channels.py`
  - `tests/direct/test_step_observation_summary.py`
  - `tests/direct/trace/test_run_summary_trace.py`
  - `tests/direct/trace/test_trace_render.py`
  - `tests/evals/memory_store_recall/test_run_memory_mcp.py`
  - `tests/evals/test_brain_call_dataset.py`
  - `tests/evals/test_evals_tasks.py`
  - `tests/evals/test_shared_memory_integration.py`
  - `tests/evals/world_script_execute/test_evals_datasets.py`
  - `tests/harness/episode/test_episode_error_summary.py`
  - `tests/harness/episode/test_episode_index.py`
  - `tests/harness/episode/test_episode_memory_chapter.py`
  - `tests/harness/episode/test_episode_scope_requests.py`
  - `tests/harness/episode/test_episode_scope_stamp.py`
  - `tests/harness/episode/test_frozen_episode_plan.py`
  - `tests/harness/layered_context/test_carried_equals_stored.py`
  - `tests/harness/layered_context/test_context_read_audit.py`
  - `tests/harness/layered_context/test_episode_absorb.py`
  - `tests/harness/layered_context/test_episode_once.py`
  - `tests/harness/layered_context/test_memlab_background.py`
  - `tests/harness/layered_context/test_output_memory_carry.py`
  - `tests/harness/layered_context/test_run_absorb.py`
  - `tests/harness/layered_context/test_run_once.py`
  - `tests/harness/layered_context/test_task_once.py`
  - `tests/harness/layered_context/test_working_set.py`
  - `tests/harness/memory_reads/test_background.py`
  - `tests/harness/memory_reads/test_golden_reads.py`
  - `tests/harness/memory_reads/test_progressive.py`
  - `tests/harness/memory_reads/test_progressive_smoke_unit.py`
  - `tests/harness/memory_reads/test_read_prior_siblings.py`
  - `tests/harness/memory_reads/test_run_scoped_reads.py`
  - `tests/harness/memory_reads/test_working_set.py`
  - `tests/harness/run/test_frozen_run_plan.py`
  - `tests/harness/run/test_frozen_tasks_entry.py`
  - `tests/harness/run/test_plan_reads_memory.py`
  - `tests/harness/run/test_run_goal_split.py`
  - `tests/harness/run/test_run_graph_termination.py`
  - `tests/harness/run/test_run_id_guard.py`
  - `tests/harness/run/test_run_memory_write.py`
  - `tests/harness/run/test_run_scope_context.py`
  - `tests/harness/run/test_run_scope_requests.py`
  - `tests/harness/task/test_task_entry_error_summary.py`
  - `tests/harness/task/test_task_mechanical_summary.py`
  - `tests/harness/task/test_task_summary_fallback.py`
  - `tests/integration/test_brain_scope_consistency.py`
  - `tests/mcp_servers/test_eval_spaces.py`
  - `tests/mcp_servers/test_mcp_health.py`
  - `tests/mcp_servers/test_mcp_memory_e2e.py`
  - `tests/mcpclient/memlab_tool/test_facade.py`
  - `tests/mcpclient/memlab_tool/test_notes_roundtrip.py`
  - `tests/mcpclient/memory_tool/test_memory_mcp_only.py`
  - `tests/memory/capability/test_capability_default_root.py`
  - `tests/memory/capability/test_capability_index_expand.py`
  - `tests/memory/capability/test_capability_memorize.py`
  - `tests/memory/capability/test_capability_recall.py`
  - `tests/memory/providers/test_provider_contracts.py`
  - `tests/memory/retrieval/test_retrieval_bm25.py`
  - `tests/memory/retrieval/test_retrieval_embedding.py`
  - `tests/memory/retrieval/test_retrieval_hybrid.py`
  - `tests/memory/retrieval/test_retrieval_rrf.py`
  - `tests/memory/retrieval/test_retrieval_tokenize.py`
  - `tests/memory/store/test_store_construction.py`
  - `tests/memory/store/test_store_filter.py`
  - `tests/memory/store/test_store_index_recovery.py`
  - `tests/memory/store/test_store_records.py`
  - `tests/memory/store/test_store_refresh_changed.py`
  - `tests/memory/store/test_store_search.py`
  - `tests/memory/store/test_store_sidecar.py`
  - `tests/memory/test_index_stamp.py`
  - `tests/memory/test_layer_summary_source.py`
  - `tests/memory/test_memory_index_lines.py`
  - `tests/memory/test_memory_parse_errors.py`
  - `tests/memory/test_memory_required_fields.py`
  - `tests/memory/test_memory_tree_schema.py`
  - `tests/memory/test_pc_knowledge_recall.py`
  - `tests/memory/test_recall_limit.py`
  - `tests/memory/test_run_exists.py`
  - `tests/memory/test_run_memory_family.py`
  - `tests/memory/test_run_scoped_identity.py`
  - `tests/memory/test_task_summary_source.py`
  - `tests/prompt/judge_layout_examples.py`
  - `tests/prompt/layout_examples.py`
  - `tests/prompt/test_gateway.py`
  - `tests/prompt/test_gateway_run_scope.py`
  - `tests/prompt/test_gateway_task_index.py`
  - `tests/prompt/test_memory_tree_render.py`

完成判据：
- 默认全量 0 failures / 0 errors；用例数下降须在汇报里按被删文件逐一说明。
- `tests/prompt/golden/` 下 `.prompt.txt` 逐字节不变（`git diff --stat -- tests/prompt/golden` 为空）。
- 全仓库（不含 `docs/`、`changelog/`、`evals/**/dataset/`、`AGENTS.md`、`CLAUDE.md`）对下列符号零命中：`memorize`、`run_exists`、`select_expansion`（trace 种类常量与其渲染、解析除外）、`MemoryTreeNode`、`TreeNodeRecord`、`MemoryIndexRow`、`LocalMemoryStore`、`MemoryStorePort`、`MemoryCapability` 中的动态方法、`pointers`、`RunIdConflict`；`evals/registry.py` 中不再有 `memory_store_recall` 条目。`evals/common/legacy_requests/` 内的冻结副本除外。豁免（不改、命中不计）：`pokemon_agent/direct/trace/content.py` 中描述历史 trace 内容的 docstring；`tests/prompt/golden/**/*.req.json` 中的 `pointers`（spec P12.3）。
- 知识召回不受影响：`tests/evals/memory_store_recall/test_knowledge_{recall,sweep}.py` 与 `tests/scripts/test_check_knowledge_atoms.py` 不改且通过；`evals/memory_store_recall/dataset/` 无改动。
- 导入检查：`import pokemon_agent.memory` 后 `sys.modules` 中不出现 `fastembed`。

### 930 PC5 实测

前置：memlab 当前版本可用（`b1b50c1`，契约版本 3，可执行文件 `D:\Users\GummiGu\PycharmProjects\memlab\.venv\Scripts\memlab.exe`）。起真实 memlab MCP 服务，跑 926 的契约测试与一局端到端；测每键 `ingest` 延迟、每样本起服务耗时、检索耗时与花费。

允许清单（2026-11-25 定）：
- 修改：`pokemon_agent/mcpclient/memlab_tool.py`（只新增裸操作 `events_list`，不进端口）、`tests/_harness_fixtures/memlab.py`（替身同步新增 `events_list`）、`tests/mcpclient/memlab_tool/test_fake_contract.py`（改为经公开操作断言，经 fixture 对替身与真实服务各跑一遍）
- 新增：`tests/mcpclient/memlab_tool/conftest.py`（`remote` fixture：替身，或在环境变量 `MEMLAB_LIVE=1` 时经 `memlab_instance` 起真实服务；未设时真实参数跳过）、`tests/integration/test_memlab_live.py`（`MEMLAB_LIVE=1` 时：一局 FakeLLM 端到端接真实 memlab，检索走 Haiku）、`scripts/memlab_bench.py`（测量脚本，结果写到 `.pytest_tmp_memadapter/930_bench.json`）
- 不改 memlab 仓库；不改端口与信封。

花费上限：真实模型（`claude-haiku-5-5`）累计 5 元；memlab 实例配置 `llm.spend_limit_usd` 设为 0.5。

完成判据：
- 契约测试在替身与真实服务上都通过；检索类断言在真实服务上只验证形状（`notes[].text` 与提交内容逐字一致、单元总结带 `scope`、`id` 不透明），不验证选择结果。
- 一局 FakeLLM 端到端接真实 memlab 通过：事件数等于按键数、单元总结数等于 task + episode + run 数、三层背景各一条 `READ_SELECTION`。
- 测量：每键 `ingest` 延迟（顺序 200 次，中位数、p95、最大）；每样本起服务耗时（10 次，中位数、p95）；检索延迟与花费（5 次，取自 memlab 账本 `llm.jsonl`）。
- 默认全量（不设 `MEMLAB_LIVE`）失败名单与 928 相比差集为空。

## 四、派工顺序

926 派给一个新的执行方会话（首次派工附执行方规则全文）；927、928 由同一会话接着做。每个检查点做完停下汇报，设计侧验收、在分支上提交后放行下一个。

## 五、验收

- JUnit XML 的 `<testsuite>` 属性为唯一数字来源；各检查点都附用户本机全量数字。
- 每个检查点给出改动文件清单、`git status --porcelain` 摘要、changelog 条目文本（四段式，带编号）。

## 六、停止条件

- 立即停：超出允许清单；需要删除文件（派工中单独授权的 `git rm` / `git mv` 除外）；需要修改 memlab 仓库；需要调用付费模型；需要执行未授权的 Git 命令。
- 记录后继续：已知超时与不稳定用例；spec 待核实项与代码不符（按代码事实处理，汇报列为偏差）。

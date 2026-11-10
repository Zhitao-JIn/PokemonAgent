# P-2 清理（L5）spec

依据：`docs/p2_cleanup/intent.md`（2026-11-09 已定）。执行方检查点 CP1–CP3；CP4 由设计侧执行。

## 0. 通则

- **D0 判据**：一段代码属于清理对象，当且仅当它满足其一：(a) 只服务非激活 prompt 版本；(b) 读取或容忍旧格式数据（字段缺失回退、额外键容忍、新旧判别、旧名映射、解析失败跳过）；(c) 全仓零调用（类型标注、构造、调用、注册均算调用；只在 import 行、`__all__`、docstring 出现不算）。**全仓 = `pokemon_agent/`、`scripts/`、`evals/`、`experiment/`、`tests/` 的全部 Python；`docs/` 不计。**（2026-11-10 更正：原只写 `pokemon_agent/`，漏掉了 scripts / evals / experiment 的调用方，导致 886 中 `evolve`、`first_sentence` 的判定需返工。）
- **D1 不留墓碑**：删除即删除，不留"已删除"占位函数、占位字段、注释说明；删除理由只进 changelog。
- **D2 空章例外**：`harness/episode/episode_done/leave_chapter.py::store_empty_chapter` 及 task / run 层同类空章写入所依赖的字段默认值保留；每保留一个默认值，执行方在汇报里写明是哪个空章写入点需要它。
- **D3 激活版本不动**：`registry.json` 的激活选择与激活版本目录内容不改（CP3 删除 `verify` 单元除外）。

## 1. CP1 —— 旧 prompt 版本

- **D4**：删除下列 34 个版本目录（整目录）：`decide_action/v12–v18`、`decompose/v11–v16`、`judge_success/v11–v15`、`summarize/v8–v9`、`summarize_task/v9–v11`、`summarize_run/v7`、`run_plan/v10`、`select_expansion/v1`、`fragments/memory_records/v5–v6`、`fragments/prompt_layout/v2–v4`、`fragments/script_signature/v1–v2`、`fragments/task_frame/v1`。版本目录之间无交叉 import（已核）。
- **D5 测试**：只为非激活版本存在的测试函数、参数化项、样例数据删除；同一测试同时覆盖激活版本的，只删旧版本那部分。已知涉及：`tests/prompt/test_decision_layers_menu_under_dialog.py`、`test_memory_tree_render.py`、`test_prompt_layout.py`、`test_scope_shared_prefix.py`、`test_summarize_task_outcome_rule.py`、`test_task_frame_menu_under_dialog.py`、`distillation_examples.py`、`tests/scripts/test_token_usage_by_provider.py`；遍历全部版本目录的测试（golden / baseline / meta hash 类）随目录减少自然收缩，若写死了旧版本名则一并删去。
- **D6 旧字段**：D4 之后，`pokemon_agent/prompt/records.py`、`prompt/observation.py`、`prompt/actions.py` 与各任务 `params.py` 中，凡在剩余 prompt 代码（激活版本的 `assemble.py` / `render_helpers.py` 与共享模块）中零读取的字段，连同 `direct/` 里为它们赋值的转换代码一起删除。已知：`ActRecord.Observation.status`、`ActRecord.result`、`ActRecord.dialog`。其余由执行方按 D0(a) 逐字段核对后列出；被激活版本读取的字段保留。`terrain_visible` 仍被激活版本 `decide_action/v19`、`fragments/memory_records/v7` 读取，不属于 D6，随 D10 删除（2026-11-09 更正）。
- **D7 不在 CP1**：`records.py` 等处为旧数据存在的 `default` / `model_fields_set` 判别留给 CP2；`verify` 单元留给 CP3。
- **D8 历史记录类数据不动**：`evals/agent_goal_run/prompt_matrix.json`（历史实验记录）、节点集冻结样本里记录的旧版本名（`NodeCase` 存冻结文本，不按版本重渲染）不改。

## 2. CP2 —— 读旧数据的兼容逻辑

- **D9 额外键容忍**：删除 `extra="allow"`：`schemas/memory/datastore/act_memory.py` 的 `ActMemory.Observation.Facts`、`trace/datastore/event.py::_Event`（及其文档中"读端要能看出旧格式"的说法）。按项目默认（忽略或拒绝）由执行方查 `model_config` 惯例统一，汇报写明。
- **D10 新旧判别**：删除 `serialize_incremental`（`world/interface/domain/frame_observation.py`、`world/interface/domain/facts.py`、`schemas/memory/datastore/act_memory.py`，及 `prompt/records.py` 若有）与所有靠 `model_fields_set` 区分新旧数据的分支（含激活版本 prompt 片段里的此类判别，如 `task_frame/v2` 的 `observation_flags` 判别、`memory_records/v7` 的 `neighbor_cells` / `option_grid` 判别——这些属于 D3 的例外，按"字段恒存在"改写，同步重算该版本 `meta.json` hash）；删除 `terrain_visible` 字段本身（world 与 memory 两侧）及其读取。
- **D11 旧名与旧种类**：删除 `direct/trace/__init__.py::_LEGACY_KIND_ALIASES` 及其分支；删除不再产出的 `TraceKind.SENSE_CALL` 及其渲染、解析、链路名映射；删除 `direct/trace/render.py` 中"旧账 / 旧观测 / mock 旧路径可能缺键"的分支。
- **D12 解析失败报错**：`trace/store.py::_scan_events` 遇到无法解析的 `*.json` 不再跳过，抛出带文件路径的具名异常（trace 模块自有错误类型，若无则新增于 trace 包内）；`.tmp` 文件仍不扫描。`memory/recall.py::MemoryCapability.index` 遇到无法解析的记录不再计数跳过，抛出带 kind 与 uuid 的具名异常；删除 `unparsable_counts` 与 `_note_unparsable`。
- **D13 必填字段**：`ActMemory`、`TaskMemory`、`EpisodeMemory`、`RunMemory` 的身份与来源章字段（`run_id`、`episode_id`、`task_id`、`task_goal_id`、`episode_goal_id`、`goal`、`run_goal`、`termination`、`scene` 等）去掉默认值改必填；正文字段的默认值按 D2 判定去留。生产写入点若因此缺字段，补齐写入点，不加回默认值。
- **D14 不在 CP2**：观测双轨（`before/after` 与 `observations`）与 `memory/changes.py::_snapshot` 的双输入形状不是旧数据兼容，不动。

## 3. CP3 —— 死代码

- **D15 verify 链**：删除 `Brain.verify`、`_parse_verify`、`VerifyVerdict`（brain domain 及导出）、`direct/brain_tool.py::Verifier` 与 `_verify_images`、`BrainTool.verifier`、`FromHarnessToBrainToolVerifyReq/Resp`、`direct/interface/ports.py` 中对应端口方法、prompt `tasks/verify/` 整个单元与 `registry.json` 的 `verify` 条目、`TraceKind.VERIFY_CALL` / `VERIFY_VERDICT` 及渲染与解析、`harness/budget_nodes.py` 的映射、`settings/schema/models.py::ThinkingNode` 的 `episode.verify` / `task.verify`、`brain/errors.py` 中 `source="verify"` 默认值、`brain/providers.py::_executor_role` 的 `"verify"`、`scripts/token_usage_by_provider.py` 的 verify 行、`tests/prompt/test_gateway_verify.py`。
- **D16 平行渲染**：删除 `PromptGateway.render_history`、各激活版本 `assemble.py` 中的 `history()` / `goals()` 与只被它们使用的辅助函数（如 `judge_success/v16::memory_blocks`），`registry.py` 中对 `history` / `goals` 的加载与校验，`direct/brain_tool.py` 中所有 `render_history` 调用；`Brain` 各方法删除只收不用的参数（`goal`、`history`、`goal_stack`、`max_push`、`context`、`success`、`steps`、`max_steps`、`situation`、`knowledge` 等以 AST 核出的未用参数为准），`BrainPort` 与测试替身同步。原先依赖 `history` 的非空断言移到 `direct/brain_tool.py` 调用前。改动激活版本 `assemble.py` 的同步重算 `meta.json` hash（D3 例外）。
- **D17 旧 memory 接口**：删除 `schemas/harness/communication/` 下 16 个零引用信封（`FromHarnessToMemoryTool{QueryActMemories,QueryRecentActMemories,QueryTaskMemories,QueryEpisodeSummaries,QueryKnowledge,StoreActMemory,StoreTaskMemory,StoreEpisodeSummary,StoreKnowledge}{Req,Resp}` 中实际存在的文件）及出口里的 re-export；删除 `memory/recall.py::_memorize_knowledge` 与 `memorize` 对 `kind="knowledge"` 的接受（`_KIND_DIRS` 的 `knowledge` 仅保留给 recall 读取），memory server 文档同步；删除 `MemoryStorePort.delete_many` 与 `LocalMemoryStore.delete_many`。
- **D18 world 死口**（2026-11-10 更正）：删除 `FromHarnessToGameToolEvolveReq`、`FromHarnessToGameToolResetReq`、`direct/interface/ports.py` 的 `evolve`、`mcpclient/world_tool.py::evolve`。**`world/pyboy_world.py::evolve` 保留**：scripts、evals oracle、experiment 直接对 `PyBoyWorld` 调用它做空转推进，全仓并非零调用。
- **D19 桩与空包**：删除 `schemas/harness/domain/goal_entry.py`、`task_entry.py`、`brain/interface/domain/task.py`、`schemas/memory/datastore/index_text.py`（2026-11-10 更正：`first_sentence` 仅被 `evals/common/legacy_requests/task_memory.py` 使用，先把实现原样内联到该 legacy 文件再删模块）、空目录 `pokemon_agent/agent_reviewer/`、`pokemon_agent/review_backend/`。
- **D20 trace 墓碑**：删除 `direct/trace/render.py::plan_failed`、`human_note_injected`；`FromHarnessToTraceToolAppendReq` 中文档标为"已废 / 墓碑"的字段（如 `count`）；`TraceKind.BUDGET_CLAMPED` 及其渲染登记（零产出方）。
- **D21 配置**：删除 `retry.perception_max_retries`（schema 与 `config.json`）；`debug.vision_dump_dir` 改名 `debug.image_dump_dir`（schema、`config.json`、`BrainLlmConfig`、`build_llm_providers`、`providers.py` 构造参数与属性名，文档去掉"视觉感知"前提，保留"把实际发给模型的图落盘"的语义）。
- **D22 其它零调用**：执行方以 D0(c) 对全仓 Python（范围见 D0；reviewer 相关包除外）做一次零调用扫描，扫描结果与处置（删除 / 保留理由）列入汇报；本 spec 未点名的项只列不删，由设计侧裁决后再派。

## 4. CP4 —— 旧运行产物（设计侧）

- **D23**：在 CP3 合入后，由设计侧列出 `memory/`（保留 `knowledge_memory/`）、`tracelog/`、`checkpoints/`、`eval_results/` 下的条目与体积，用户逐目录确认后删除；被 git 跟踪的文件走提交，未跟踪的直接删除。

## 5. 验收（各 CP 通用）

- 全量 pytest：失败名单与基线差集为空（已知：`tests/direct/trace/test_model_identity.py` 两例缺 `DEEPSEEK_API_KEY`）。
- ruff check 与 format --check 对改动文件通过。
- CP1：`registry.json` 每个单元目录下只剩激活版本（`verify` 至 CP3）。
- CP2：`grep -rn "extra=\"allow\"\|serialize_incremental\|model_fields_set\|_LEGACY_KIND_ALIASES\|SENSE_CALL\|terrain_visible\|unparsable" pokemon_agent` 为空，或每处命中写明不属于 D0(b) 的理由。
- CP3：`grep -rn "verify\b\|Verifier\|VerifyVerdict\|render_history\|evolve\|perception_max_retries\|vision_dump_dir\|BUDGET_CLAMPED" pokemon_agent evals tests scripts config.json` 只剩与本 spec 无关的命中，并逐条说明。

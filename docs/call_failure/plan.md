# 模型调用失败语义与降级留痕（plan）

依据：`intent.md`、`spec.md`。分支 `feat/call-failure`，worktree `.worktrees/call-failure`，基线 main `6026bc9`（含 879、883）。
编号：CP1 = 880，CP2 = 881，CP3 = 882（派发令 2026-11-09）。三个检查点严格串行。

## CP1（880）—— provider 总时限与实际时限回报（spec §1）

**允许修改**
- `pokemon_agent/brain/providers.py`
- `pokemon_agent/brain/schemas/completion.py`
- `pokemon_agent/brain/schemas/vision.py`
- `tests/_doubles/llm.py`
- `tests/brain/providers/` 下既有测试文件（仅为适配新读取方式与新必填字段）
- `tests/brain/schemas/test_envelopes.py`
- `tests/brain/select_expansion/test_progressive_brain.py`
- `tests/brain/choose/test_choose_script_calls.py`
- `tests/brain/factory/test_build_llm_providers.py`
- `tests/budget/test_deadline.py`
- `tests/harness/memory_reads/test_progressive_smoke_unit.py`
- `tests/scripts/test_probe_models.py`
- `evals/common/node_rerender.py`、`scripts/probe_models.py`（仅补新必填字段）

**允许新增**
- `tests/brain/providers/test_provider_total_timeout.py`：慢吐响应在总时限处抛 `ToolTimeout` 且连接被关闭；正常响应拼接完整；非 JSON 响应抛 `ToolTimeout`；`complete` / `describe` 回报 `timeout_s`，`describe` 回报 `reasoning_content`。

**验收**
- `grep -rn "_POST_POOL\|ThreadPoolExecutor" pokemon_agent` 为空。
- `tests/brain`、`tests/budget` 目录 + ruff 通过。

## CP2（881）—— brain 截断与解析（spec §2）

**允许修改**
- `pokemon_agent/brain/brain.py`
- `pokemon_agent/brain/errors.py`
- `pokemon_agent/brain/__init__.py`
- `pokemon_agent/brain/interface/domain/model_call.py`（仅 docstring）
- `pokemon_agent/schemas/harness/communication/ModelCall.py`（仅 docstring）
- `pokemon_agent/schemas/harness/domain/trace_kind.py`（仅删除注释中的 `OutputTruncated` 提及）
- `pokemon_agent/direct/brain_tool.py`（仅 `_PARSE_ERROR_KINDS` 与 `_parse_summary` 调用处实参）
- `evals/brain_choose/solver.py`、`evals/choose_node/__main__.py`（仅错误名集合）
- `tests/brain/errors/test_brain_errors.py`
- `tests/brain/choose/test_choose_failures.py`
- `tests/brain/json_utils/test_load_json.py`
- `tests/brain/summarize/test_summarize_run.py`
- `tests/brain/judge_verify/`、`tests/brain/plan/` 下既有文件（仅适配 `_ask` 与新调用账键）
- `tests/_harness_fixtures/node_io.py`（仅 docstring 中的 `OutputTruncated` 提及）

**允许新增**
- `tests/brain/summarize/test_summary_strict_parse.py`：合规输出解析成功；缺字段、类型错、外层包装、非 JSON 各自失败且 `error` 写明原因；协议外字段被忽略并出现 `warn_summary_extra_fields`。
- `tests/brain/choose/test_truncation_is_not_failure.py`：截断但可解析的输出返回结果且调用账带 `warn_output_truncated`；截断且不可解析时为 `ParseFailure`；带图分支同样搬运 `truncated` 与 `reasoning_content`；非多模态收到图时带 `warn_images_not_sent`；JSON 外多余内容带 `warn_json_extra_ignored`。

**验收**
- `grep -rn "OutputTruncated" pokemon_agent evals tests` 为空。
- `tests/brain`、`tests/direct` 目录 + ruff 通过。

## CP3（882）—— warning 账（spec §3）

**允许修改**
- `pokemon_agent/schemas/harness/domain/trace_kind.py`
- `pokemon_agent/schemas/harness/communication/FromHarnessToTraceToolAppendReq.py`
- `pokemon_agent/direct/trace/content.py`、`parse.py`、`render.py`、`__init__.py`
- `pokemon_agent/direct/brain_tool.py`
- `pokemon_agent/harness/task/plan_task/__init__.py`
- `pokemon_agent/harness/task/act/act.py`
- `tests/direct/test_scope_image_cap.py`
- `tests/direct/trace/` 下既有文件（仅适配新增账与新键）
- `tests/_harness_fixtures/node_io.py`、`tests/harness/ledger/test_node_io.py`（仅登记新 kind）

**允许新增**
- `tests/direct/trace/test_warning_render.py`：调用账上每个 `warn_*` 键各补一条 warning、按键名排序、粗类为 error；`warning_code` 直接记账的渲染。
- `tests/direct/test_call_warnings.py`：`images_capped`、`thinking_forced_off`、`request_timeout_clamped`、`interact_times_clamped` 四个键在对应条件下写入。
- `tests/harness/task/test_task_warnings.py`：多段动作截首键与脚本内未稳定观测各追加一条 warning，动作与状态更新不变。

**验收**
- `tests/direct`、`tests/harness` 目录 + ruff 通过；本检查点末跑全量 pytest。

## 并发边界
- 不改任何 prompt 版本目录、`registry.json`、`config.json`、`settings/`。
- 不改 NodeCase 契约（`NodeModelOutput.attempts` 由 883 新增）与 `evals/common/node_retry.py` 的重试语义；881 删 `OutputTruncated` 后 `tests/evals/test_node_retry.py` 必须仍通过。
- 不动 verify 链的删除（L5）、`ModelCall` 字段形状（L7）、`render_history`（L5）、reviewer 相关文件。

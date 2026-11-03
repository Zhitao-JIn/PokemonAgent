# 中期样本补齐验证（2026-11-03）

实现版本：`v20261103_mid_composition`。真实模型冒烟尚未运行，交接见 smoke_handoff_20261103.md。

- 13 个冻结起点独立重建后逐字节一致；source/state SHA-256 和准备步骤保存在 revision.json。
- 真实模拟器、无模型 oracle 13/13 通过正式机械规则；PC 两条在最终模块拆分后再次实跑通过。
- 完整 oracle 记录及压缩文件哈希保存在数据集 oracle_evidence，当前规则离线重评分全部通过。
- 相关 547 项测试通过，0 失败、0 错误、0 跳过。JUnit：`.tmp/mid_validation_ready.xml`。
- 修改文件 ruff check 与 ruff format 通过；新增模块不超过 300 行、函数不超过 50 行。
- world 与 trace 自持检查均通过；评测专用 evaluation 已从两份模型工具报告和 judge RAM 文字投影中去除。
- 专用冒烟配置通过实际入口 --help 与离线 loader/规则接线检查；没有启动真实模型冒烟。

## 全量测试的实际限制

全量 `pytest tests` 的记录为 3221 项、37 失败、0 错误、77 跳过（约 207 秒）；日志和 JUnit 为
`.tmp/mid_full_20261103_b.txt`、`.tmp/mid_full_20261103_b.xml`。
其中 3 个最近 RAM 观察测试因本次必填字段缺原料而失败，已经显式补齐并纳入上述定向通过结果。
剩余 34 项涉及工作区已有预算改动、旧 prompt/schema/runner 断言，未在本次中期任务中修复。
没有在修复原料后再重跑整个全量，不能把定向通过写成全量通过。

以下保留剩余失败的精确用例，供后续独立处理；不要在冒烟中改这些断言或放宽 scorer：

- `tests.brain.schemas.test_envelopes::test_the_field_set_is_exactly_the_declared_shape[llm-resp]`
- `tests.budget.test_advisory_budget::test_actual_model_prompts_receive_advice_configured_limits_and_remaining`
- `tests.budget.test_budget_settlement::test_slow_decomposition_leaves_time_for_mechanical_run_end`
- `tests.budget.test_budget_settlement::test_remaining_time_snapshot_only_tightens_a_restored_deadline`
- `tests.budget.test_deadline::test_deadline_uses_one_clock_and_preserves_the_reserve`
- `tests.budget.test_deadline::test_insufficient_remaining_time_never_calls_the_brain_provider`
- `tests.budget.test_deadline::test_retries_share_remaining_time_and_keep_completed_failure_calls[38-1]`
- `tests.budget.test_deadline::test_retries_share_remaining_time_and_keep_completed_failure_calls[10-2]`
- `tests.budget.test_deadline::test_provider_override_caps_socket_and_total_wait_without_an_extra_fifteen_seconds[False]`
- `tests.budget.test_deadline::test_provider_override_caps_socket_and_total_wait_without_an_extra_fifteen_seconds[True]`
- `tests.budget.test_deadline::test_a_transport_timeout_can_exhaust_the_run_before_retrying`
- `tests.direct.prompts.test_decide_action_prompt::test_shop_prompt_lists_only_shop_scripts_and_requests_an_args_object`
- `tests.direct.prompts.test_decide_action_prompt::test_battle_navigation_prompt_exposes_directions_scripts_and_cursor`
- `tests.direct.prompts.test_decide_action_prompt::test_walk_prompt_prioritizes_navigation_scripts_for_long_or_blocked_routes`
- `tests.direct.prompts.test_decide_action_script_entries::test_decide_prompt_lists_script_entries`
- `tests.evals.agent_goal_run.test_budget_derivation::test_tier_configs_include_base_time`
- `tests.evals.agent_goal_run.test_budget_derivation::test_baseline_context_records_sample_budgets`
- `tests.evals.agent_goal_run.test_budget_wiring::test_task_writes_exact_overlay_bytes_and_matching_context`
- `tests.evals.agent_goal_run.test_efficiency_scorer_wiring::test_run_eval_starts_one_dataset_eval_and_keeps_solver_parallelism`
- `tests.evals.agent_goal_run.test_evals_agent_transcript::test_solver_returns_time_bundle_for_in_memory_scoring[enabled]`
- `tests.evals.agent_goal_run.test_evals_agent_transcript::test_solver_returns_time_bundle_for_in_memory_scoring[disabled]`
- `tests.evals.agent_goal_run.test_evals_agent_transcript::test_solver_returns_time_bundle_for_in_memory_scoring[invalid]`
- `tests.evals.agent_goal_run.test_evals_agent_transcript::test_solver_returns_time_bundle_for_in_memory_scoring[timeout]`
- `tests.evals.test_result_grader_config::test_e2e_defaults_to_mechanical_scoring_and_only_explicit_models_enable_grading[None]`
- `tests.evals.test_result_grader_config::test_e2e_defaults_to_mechanical_scoring_and_only_explicit_models_enable_grading[none]`
- `tests.evals.test_result_grader_config::test_e2e_defaults_to_mechanical_scoring_and_only_explicit_models_enable_grading[NoNe]`
- `tests.evals.test_result_grader_config::test_e2e_defaults_to_mechanical_scoring_and_only_explicit_models_enable_grading[openai-api/vendor/other-grader]`
- `tests.evals.test_result_grader_config::test_e2e_defaults_to_mechanical_scoring_and_only_explicit_models_enable_grading[other-grader]`
- `tests.harness.task.test_task_scope::test_judgement_carries_knowledge_for_the_task_layer`
- `tests.prompt.test_decision_native::test_frozen_action_space_ignores_retired_display_keys`
- `tests.settings.test_loader::test_default_alone_is_a_complete_valid_configuration`
- `tests.settings.test_loader::test_the_digest_follows_the_effective_values_only`
- `tests.settings.test_loader::test_invalid_configuration_is_rejected_before_assembly[overlay5]`
- `tests.settings.test_paths::test_snapshot_records_sources_digest_and_effective_values`

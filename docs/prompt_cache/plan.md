# Prompt 缓存：judge 与 summarize 同层共享前缀 —— plan

分支 `feat/prompt-cache`，worktree `.worktrees/prompt-cache`，基于 main（含本 plan 的提交）。严格串行。
执行方不提交、不改 `CHANGELOG.md` / 台账 / docs；每个检查点汇报里给 CHANGELOG 条目文本。

## CP1（868）评测端按链路设 thinking
- 允许：`evals/common/overlay.py`、`evals/runconfig.py`、`evals/agent_goal_run/task_setup.py`、`evals/dataset/brain_choose/build/collect.py`（仅当新必填项让它失败时）、`config.json`（仅 `eval.profiles.*` 增加 `model_thinking`）、对应测试 `tests/evals/agent_goal_run/test_budget_wiring.py` 及新增 `tests/evals/test_model_thinking_overlay.py`。
- 四个 profile 全部补 `model_thinking`：short/mid/long 沿用当前继承效果（text/judge/summary 关、plan 开）；mid_composition 取基线值（text 关、judge 开、summary 开、plan 开）。
- 验收：overlay 生成的 `models.<链路>.thinking` 与 profile 一致；缺项抛错。

## CP2（869）prompt 模块：布局 v5、共享片段、四个新版本
- 新增：`prompt_layout/v5`、`fragments/scope_rules/v1`、`fragments/scope_material/v1`、`judge_success/v16`、`summarize_task/v12`、`summarize/v10`、`summarize_run/v8`；改：`judge_success/params.py`（JudgeParams 加必填 `layer`）、三个 summarize 的 `params.py`、`registry.json`、片段所在包的 `__init__.py`（如需登记）。
- 测试：新增 `tests/prompt/test_scope_shared_prefix.py`（C6 第一条：三层各构造一份素材，judge 与 summarize 前缀到历史末逐字节相同；ROLE 在历史之后；decompose/run_plan/decide_action 用 v4 与 v5 渲染逐字节相同）；更新 `tests/prompt/test_d9_render_goldens.py`、`golden_cases.py`、`test_judge_layout.py`、`test_distillation_layout.py`、`test_summarize_task_outcome_rule.py`、`test_prompt_layout.py`、`distillation_examples.py` 中受影响的断言与快照——只改受新版本影响的部分，不放宽断言强度。
- 运行：`tests/prompt` 全目录 + ruff。

## CP3（870）请求与 harness 接线
- 改：`schemas/harness/communication/FromHarnessToBrainToolJudgeReq.py`（加必填 `layer`）、三层 `review_and_judge` 节点（固定填 layer）、`direct/judge_prompt_params.py`（转入 params）、`tests/prompt/test_judge_layout.py` 的信封断言（反转并说明）、`schemas/harness/communication/FromHarnessToBrainToolSummarize{Task,,Run}Req.py`、`direct/brain_tool.py`（三个 summarizer 把新字段转成 params）、`harness/task/task_done/summarize_task.py`、`harness/episode/episode_done/summarize_episode.py`、`harness/run/summarize_run/__init__.py`、`tests/_harness_fixtures/node_io.py`（登记契约）。
- 受影响测试（仅适配构造请求的字段，不改断言强度）：`tests/harness/task/test_task_summary_fallback.py`、`tests/harness/run/test_run_memory_write.py`、`tests/harness/run/test_run_scope_requests.py`、`tests/harness/episode/test_episode_scope_requests.py`、`tests/harness/task/test_task_scope*.py`、`tests/direct/test_step_observation_summary.py`、`tests/direct/test_scope_image_channels.py`、`tests/brain/summarize/test_summarize_run.py`、`tests/integration/test_brain_scope_consistency.py`、`tests/harness/layered_context/test_output_memory_carry.py`；`evals/common/legacy_requests/summarize*.py` 与 `evals/brain_summary/*` 若因新必填字段失败，按铁律 7 不补回退，相关测试若读旧数据则沿用 "D33:" 跳过前缀并在汇报列出。
- run 层素材改 `plan_ctx.working_set`；与 `read_working_set` 不等价时停下。
- 新增集成断言（可放 `test_scope_shared_prefix.py` 或 `tests/integration/`）：经 BrainTool + 假 brain 跑一个 task 结束，最后一次 judge·L2 与 summarize_task 的 prompt 前缀到历史末相同。
- 运行：tests/harness、tests/direct、tests/brain、tests/integration、tests/evals + ruff；合入前全量。

## CP4（871）全 DeepSeek 基线
- 前置（设计侧核对后放行）：DeepSeek 余额足够（估算 short 2 轮 + mid_composition 2 轮约 15–20 元非高峰、30–40 元高峰）；存档/ROM 哈希；知识根含 metadata.source 为 pc_menu.md 的知识文件（文件名是 UUID，现为 dbf19ba5…md）；记忆根在 D 盘项目根临时目录；`.venv` 绝对解释器。
- 跑：short v20261102_short_frozen_v4 ×2、mid_composition ×2（times=2），模型 deepseek-flash 四链路，thinking 按 CP1 基线值。尽量放在非高峰（北京时间 9–12、14–18 点以外）。
- 每满 20 元停下请用户确认。
- 报告：每节点 input/cached/output、每次未命中输入、命中率；通过率；`scripts/prompt_block_usage.py` 的共同前缀断点（judge·L2→summarize_task 是否在历史末之后才分叉）；与 11-03 基线对照（注明模型配置不同）。
- 不改代码，唯一例外（2026-11-06 追加放行）：`tests/evals/test_model_thinking_overlay.py::test_short_profiles_keep_root_inheritance_and_mid_composition_turns_judge_on` 的断言改为 CP1 基线值（short 的 judge / summary thinking 为 true），仅此一处，因 config.json 基线值已按 C7 改动。
- 872 合格后恢复：先用占位 `DEEPSEEK_API_KEY` 复跑 `tests/direct/trace/test_model_identity.py` 两例确认只是环境缺变量；mid e1 从头重跑（872 前的 mid_e1 保留作“修复前”对照），再 mid e2、short e1、short e2；每个 epoch 结束出报告但不阻塞；实际花费上限 ¥80（cost_guard 估算单位 ¥240）。

## CP5（872）异常出口的 summarize 沿用该层 judge 时的 knowledge / background
- 原因：见 spec C5 "异常出口同源"。871 mid_e1 已作为"修复前"对照保留，872 合格后 871 从 mid e1 起全部重跑。
- 先核对再改：用 mid_e1 trace 把 task 12 例、episode 6 例分叉逐例归类（异常出口 / 其他），episode 的 6 例若不是异常出口，停下汇报，不自行扩大改动。
- 改：`pokemon_agent/harness/task/task_entry.py`（`_settle_task_error` 的 error_state 带上图失败前的 task_ctx.knowledge / knowledge_loaded / background / background_loaded）、`pokemon_agent/harness/episode/episode_done/error_summary.py`（`_error_state` 保留 ep_ctx 的 knowledge / background，只换 working_set）。
- 新增/改测试：`tests/harness/task/test_task_entry_error_summary.py`（新增：图中途抛错后，异常摘要请求的 `knowledge`、`task_background` 与抛错前最后一次 judge 请求逐字相同；该层无 judge 发出时不要求）、`tests/harness/episode/test_episode_error_summary.py`（修改：同口径）。
- 追加放行（2026-11-06，执行方核对发现）：`pokemon_agent/harness/episode/episode_entry.py`——`run_episode` 在 `graph.invoke` 抛错后传给异常结算的是调用前的初始 state，必须捕获图失败前的最新 state（task 层同理用 `stream_mode="values"` 局部保存，限在 `task_entry.run_task`）。12 个 task、6 个 episode 分叉经 trace 逐例核对全部来自异常出口。
- 若需经 `task_runtime.py` / `task_state.py` / `episode_runtime.py` / `episode_state.py` 传递上下文，验收消息带完整追加清单。
- 不新增检索调用、不改 prompt 模板与信封契约、不调用真实模型（花费 0）。
- 运行：tests/harness/task、tests/harness/episode、tests/harness/run + ruff；合入前全量。
- CP4 的变化：871 暂停，872 合格后从"重跑 mid e1"起继续，其余不变。


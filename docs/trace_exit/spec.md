# trace 退出控制路径（L3）spec

依据 `intent.md`。P-2：不留兼容分支，新增必填字段不给默认值，禁止为过类型塞占位值。"零调用者"一律按全仓判定（`pokemon_agent/`、`scripts/`、`evals/`、`experiment/`、`tests/`）。

## 一、按键计数（CP1）
**D1** `TaskRuntime` 增加账字段 `presses: int = 0`（与 `frame_before` 同类，注释说明：本 task 已落的按键数，harness 自有计数，不读 trace）。
**D2** `task_entry.begin_task` 把 `deps.presses` 置 0（每个 task 开局清零）。
**D3** `harness/task/act/act.py`：每次真正执行了 `game.execute` 之后、写 `ACT_CALL` 的同一位置（按键与脚本两条路径各一次），`deps.presses += 1`。脚本一条动作算 1，与当前 trace 里 `act_call` 条数口径一致（一次执行一条 `act_call`）。
**D4** `settle_task_error`：删掉 `read_events` 与 `TraceKind.ACT_CALL` 计数；`presses = deps.task.presses`；`meta.step = presses + 1`、`steps_used = presses` 语义不变。
**D5** `task_entry._settle_task_error` 不动（用 `read_task_acts` 读记忆，不读 trace）。
**D6** 测试：为 D1–D4 新增/调整测试——(a) act 一次后 `presses==1`；(b) `begin_task` 清零；(c) task 中途抛 `AgentError` 时 `settle_task_error` 返回的 `steps_used` 等于已执行按键数，且 `deps.trace` 的 fake 对象不提供 `read_events`（调用即失败）。

## 二、run 层 judge 的 RAM（CP1）
**D7** `harness/run/review_and_judge/review_and_judge.py`：删除 `recent_ram_observations(...)` 与 `read_events` 调用；`FromHarnessToBrainToolJudgeReq` 增加必填字段 `ram`（类型与 `RunState.ram` 一致；episode/task 层无 RAM 证据，传 `None`，故类型含 `None`，其余层不得省略该字段），run 层传 `state.ram`。
**D8** 删除：`harness/run/review_and_judge/recent_ram_observations.py`；`schemas/harness/domain/ram_observation.py::RamObservation`；`prompt/ram_observation.py::RamObservationRecord`；`FromHarnessToBrainToolJudgeReq.ram_observations`；`direct/judge_prompt_params.py` 与 `prompt/__init__.py` 中对应的转换与导出；两个 episode/task `review_and_judge/__init__.py` 里的 `ram_observations=[]`；`evals/common/node_scan_audit.py` 与 `tests/prompt/judge_layout_examples.py` 等处引用（逐个列出）。
**D9** `prompt/tasks/judge_success`：新增 `v17`（由 v16 复制），`JudgeParams` 的 `ram_observations` 换成 `ram`；`assemble.py` 的 RAM 子块只输出"当前 RAM 读数"：标题文案改为"### 当前 RAM 读数"，内容只含 RAM JSON 本身，**不含** uuid / time / seq / source / step / trace 字样；`ram is None` 时不产生该子块。`prompt.md` 中提及"最近 RAM 观测 / 按时间先后"的措辞同步改成"当前读数"（这是本线唯一允许的措辞改动）。`registry.json` 切到 `v17`，删除 `v16` 目录（P-2），重算 `v17/meta.json` 的 hash（用 `pokemon_agent.prompt.meta.version_hash`）。
**D10** 评估数据集 schema 文件 `evals/dataset/brain_calls/**/judge.request.schema.json` 是冻结数据，**不改**；若有测试因其含 `ram_observations` 失败，停下汇报。
**D11** 测试：删 `tests/harness/run/test_recent_ram_observations.py`；改写 `tests/direct/test_judge_ram_observations.py`、`tests/prompt/test_judge_layout.py`、`tests/prompt/test_gateway.py` 为新契约（run 层带 ram 时 prompt 含当前读数且不含 uuid/seq；`ram=None` 无子块）。

## 三、RunResult 派生字段（CP2）
**D12** `schemas/harness/domain/run_io.py`：删 `LinkUse`、`UsageSummary`、`EpisodeBound`、`LineCounts`，删 `RunResult.usage/counts/started_at/ended_at/episode_bounds`；改写模块 docstring（不再提"eval 只消费返回值 / usage 聚合"）；`schemas/harness/domain/__init__.py` 导出同步。
**D13** `harness/run/run_result.py`：删除聚合代码（`line_events`、`aggregate`），`build` 只用已有的内存状态构造剩余字段；若文件只剩一个薄函数，并入 `run_entry.py` 并删文件。
**D14** `run_entry.close`：删 `deps.trace.read_events(...)` 与 `raw_events`。
**D15** 执行方先全仓 grep 确认五个字段无读者（`evals/agent_goal_run/solver/**` 的 `run_result.json` 写出、`experiment/`、`scripts/`）。若发现真实读者，停下汇报，不替它造占位值。
**D16** 测试：`tests/harness/run/test_run_result.py` 删只测聚合的用例，保留构造与序列化；其余引用处机械适配。

## 四、护栏（CP2）
**D17** 新增 `tests/harness/test_no_trace_read.py`：AST/文本扫描 `pokemon_agent/harness/` 全部 `.py`，除白名单外不得出现 `.read_events(`。白名单：`harness/reviewing.py`（Companion 线负责删）与 `harness/run/harness.py` 的 `Harness.read_events` 委托。白名单必须在测试里写成常量并注明理由。
**D18** `docs/audit/fix_lines.md` 的 L3 行由设计侧在验收后更新，执行方不改。

## 五、通则（验收）
- 全量按目录跑 pytest，已知基线失败不算回归（`tests/direct/trace/test_model_identity.py` 2、`tests/prompt/test_wiring.py` 2、`tests/mcpclient` shop_quit 2、`tests/reviewer/test_ai_seat` 缺 pydantic_ai、`test_node_io` 顺序抖动）。
- `rg "read_events" pokemon_agent/harness` 仅剩 D17 白名单。
- `rg "ram_observations|RamObservation|recent_ram" pokemon_agent scripts evals/common evals/agent_goal_run experiment tests` 为空。
- 不得出现占位值（`""`、`0`、`[]`）来满足被删或新增的必填字段。
- 每个改动的测试文件在偏差说明里列出并标对应 D 号。

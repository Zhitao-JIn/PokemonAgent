# plan —— Pokemon_Agent 侧 reviewer 解耦：检查点、允许清单与验证

> 流程位置：intent.md → spec.md → **plan.md** → 落码
> 状态：已确认（2026-11-16）
> 依据：`docs/reviewer_decouple/intent.md`（已确认）、`docs/reviewer_decouple/spec.md`
> 清单取自 2026-11-16 对 main（代码基线 = `f234032` 之后只多了 changelog 提交）的 grep；执行方动手前须做"前置核对"，发现清单外文件时停下汇报，由设计 session 追加放行（发一份新的完整清单）。

---

## 一、概览

| 序 | 号 | 检查点 | 分支 · worktree（拟） | 性质 |
|---|---|---|---|---|
| 1 | 905 | P1 移出 | `feat/reviewer-decouple-905` · `.worktrees/reviewer-decouple-905` | 纯删除，用例数下降 |
| 2 | 906 | P2 删审 | `feat/reviewer-decouple-906` · `.worktrees/reviewer-decouple-906` | 改渲染、状态结构、trace 字段 |
| 3 | 907 | P3 阻塞改非阻塞 | `feat/reviewer-decouple-907` · `.worktrees/reviewer-decouple-907` | 删阻塞链，新增 note 读口 |

- **串行：** 每个检查点验收 → 主 session 放行合入 → 设计 session 合并 → 下一个检查点从新的 main 开 worktree 并派工。
- **号：** 主 session 已于 2026-11-16 取号确认：P1 = 905，P2 = 906，P3 = 907；下一个号 908。判定：905 可立即派，906 排在 905 合入之后，907 排在 906 合入之后。主 session 裁决放行 905 整体移出 `pokemon_agent/reviewer/` 及其测试与夹具，范围以本 plan 第二节为准；906、907 涉及的 `reviewer_link/`、`direct/reviewer_tool.py`、`schemas/reviewer/` 以各自 plan 节为准。
- **存档 tag（设计 session 在各检查点派工前打）：** `before-reviewer-decouple-905-<日期>`，906、907 同理；执行方不做任何 git 写操作。
- **基线：** 代码基线 main，JUnit 3340 / 2 / 0 / 77（失败 2 个为既有的 `tests/direct/trace/test_model_identity.py` 两个参数化用例）。P1 开始时执行方在 worktree 内先跑一次全量取得"同口径基线"；P2、P3 的基线取上一检查点合入后设计 session 给出的数字。
- **环境：** 项目根 venv（`D:/Users/GummiGu/PycharmProjects/Pokemon_Agent/.venv`），开工先确认 `pokemon_agent` 的导入路径指向 worktree；Git Bash 命令；临时产物放 worktree 根下的 `.pytest_tmp_<号>/`；不调用真实模型。
- **覆盖执行方规则第 3 条（不删除文件）：** 各检查点"删除"小节逐项列出的路径，含其下的 `__pycache__` 与空目录，视为已授权删除；其余一律不删。

## 二、P1（905）移出

**范围（全部做完才汇报）：** spec RD1.1–RD1.9。

**前置核对（先做，贴证据，再动手）：**
1. `git status --porcelain` 干净；`git rev-parse HEAD` 记入汇报。
2. 在 worktree 内跑一次全量，记 JUnit 数字（口径基线）。
3. `grep -rn "_doubles.reviewer_link\|reviewer_link" tests` 排除 `tests/reviewer/` 后，确认没有留存测试引用 `tests/_doubles/reviewer_link.py`。
4. `grep` 确认包外对 `pokemon_agent.reviewer` 的 import 只有：`tests/harness/review/test_review_context.py`、`test_task_review.py`、`tests/_doubles/reviewer_link.py` 与已列入删除的目录。多出来的 → 停。
5. `uv lock` 的可行性：先 `uv lock --check`（或等价）确认当前锁文件一致；改完后只允许 `reviewer` extra 及其独占依赖消失。

**允许清单**

删除：
- `pokemon_agent/reviewer/`（整个目录）
- `tests/reviewer/`、`tests/agent_reviewer/`、`tests/review_backend/`（整个目录，若存在）
- `tests/harness/review/test_review_context.py`
- `tests/harness/review/test_task_review.py`
- `tests/_doubles/reviewer_link.py`

修改：
- `pyproject.toml`、`uv.lock`
- `.github/workflows/ci.yml`
- `scripts/check_trace_self_contained.py`
- `pokemon_agent/settings/schema/review.py`、`config.json`

超出即停。`changelog/`、`docs/` 永不写。

**验证：** 全量 JUnit（只读 `<testsuite>` 属性）；数字差异 = 被删用例，执行方列出被删用例总数的来源（按被删文件统计）；`scripts/check_trace_self_contained.py` 通过；`python -c "import pokemon_agent"` 通过；残留检索 `pokemon_agent.reviewer`（`.coordination/`、`docs/` 除外）为零。

**停止条件**
- 立即停：清单外文件需要改动；留存测试仍引用将删的替身；`uv.lock` 需要改动其他包版本；全量出现基线之外的新失败；需要执行 git 写操作；出现模型请求。
- 记录后继续：既有的 2 个失败（`test_model_identity`）；`.pyc`/空目录删除的告警。

## 三、P2（906）删审

**范围：** spec RD2.1–RD2.10。

**前置核对：**
1. 基线 HEAD 与 P1 合入后的全量数字（由派工消息给出）核对一致。
2. 对 spec 第三节的每个符号（`AuditVerdict`、`overturned`、`FromHarnessToReviewerAudit*`、`JudgeFeedback`、`last_judge`、`human_note`、`review.layers`）给出"符号 → 文件"清单，与下面的允许清单比对，差异汇报并停。
3. 读 `prompt/registry.json` 与各单元目录，写明"升版本"在本仓库的实际做法（改目录名、`meta.json`、`registry.json` 的 `active`、hash），按它执行；做法不明确 → 停。

**允许清单**

源码（`pokemon_agent/`）：
- `harness/judging.py`、`harness/reviewing.py`、`harness/null_reviewer.py`、`harness/interface/reviewer.py`
- `harness/run/review_and_judge/review_and_judge.py`、`harness/episode/review_and_judge/__init__.py`、`harness/task/review_and_judge/__init__.py`
- `harness/task/plan_task/__init__.py`、`harness/task/task_runtime.py`、`harness/task/task_state.py`
- `harness/run/plan_run/plan_run.py`、`harness/episode/plan_episode/plan_episode.py`、`harness/run/run_state.py`、`harness/episode/episode_state.py`
- `schemas/harness/__init__.py`、`schemas/harness/domain/__init__.py`
- `schemas/harness/domain/`：`audit_verdict.py`（删除）、`judge_feedback.py`、`plan_entry.py`、`entry_status.py`、`review_mark.py`、`trace_event.py`
- `schemas/harness/communication/`：`FromHarnessToReviewerAuditReq.py`、`FromHarnessToReviewerAuditResp.py`（删除）、`FromHarnessToBrainToolPlanOnceReq.py`、`FromHarnessToBrainToolDecomposeReq.py`、`FromHarnessToBrainToolChooseOnceReq.py`、`TraceDecisionReq.py`
- `schemas/reviewer/interaction.py`、`schemas/reviewer/communication/FromReviewerToHarnessAnswerMsg.py`
- `reviewer_link/protocol.py`、`reviewer_link/remote_reviewer.py`
- `trace/interface/event.py`
- `direct/trace/content.py`、`direct/trace/render.py`
- `settings/schema/review.py`、`config.json`
- `prompt/records.py`、`prompt/registry.json`
- `prompt/tasks/fragments/goal_table/`、`fragments/task_table/`、`fragments/last_judge/`、`harness_text/`、`decide_action/`、`decompose/`、`run_plan/`（升版本所需的目录改名、新版本文件、`params.py`）

evals：
- `evals/common/legacy_requests/judge_feedback.py`、`plan.py`、`task_entry.py`、`decompose.py`
- `evals/common/capture_review.py`
- `evals/dataset/brain_annotations/evidence.py`、`evals/dataset/brain_annotations/planning_notes.py`、`evals/dataset/brain_calls/rubrics.py`

tests：
- `tests/harness/review/`：`test_review_context_points.py`、`test_review_points.py`、`test_review_round_points.py`、`test_review_rounds.py`、`test_reviewer_by.py`
- `tests/_harness_fixtures/node_io.py`、`tests/_harness_fixtures/harness.py`、`tests/_doubles/reviewer.py`
- `tests/harness/ledger/test_node_io.py`、`tests/harness/episode/test_episode_scope_requests.py`、`tests/harness/episode/test_episode_error_summary.py`、`tests/harness/task/test_task_entry_error_summary.py`、`tests/harness/run/test_plan_reads_memory.py`
- `tests/brain/summarize/test_summarize_run.py`、`tests/direct/trace/test_trace_render.py`、`tests/settings/test_loader.py`、`tests/test_evals_capture.py`、`tests/evals/test_brain_capture.py`
- `tests/prompt/distillation_examples.py`、`tests/prompt/layout_examples.py`、`tests/prompt/test_prompt_layout.py`、`tests/prompt/test_decision_native.py`、`tests/prompt/test_layout_scene_projection.py`
- `tests/prompt/golden/**`（只允许重生成；diff 限定见下）

超出即停。`evals/dataset/` 下的数据文件、`*.request.schema.json` 不在清单内，不得改动。

**验证：**
- 全量 JUnit；失败名单与基线差集为空；用例数变化逐文件解释（被删或改写的审相关用例）。
- 渲染快照：`tests/prompt/golden/**` 的 diff 单独导出（`git diff --stat` 与完整 diff 文件放 worktree 根 `.pytest_tmp_906/golden.diff`），汇报逐类说明，不得含与审、推翻、task 层 `human_note` 无关的改动。
- 旧数据集解析：`tests/evals` 下与 `legacy_requests`、`brain_calls`、`merge_exports` 相关的测试照旧通过。
- 残留检索：`AuditVerdict`、`overturned`、`FromHarnessToReviewerAudit`、`review.layers` 在仓库内（`.coordination/`、`docs/`、`evals/dataset/` 下冻结数据除外）为零。

**停止条件**
- 立即停：清单外文件需要改动；`evals/dataset/` 数据文件需要改动；`legacy_requests` 无法自包含；快照 diff 出现无关改动；"升版本"做法不明确；新失败；git 写操作；模型请求。
- 记录后继续：既有的 2 个失败；hash 变化类告警（按 registry 规则处理并汇报）。

## 四、P3（907）阻塞改非阻塞

**范围：** spec RD3.1–RD3.17（RD3.17 = 906 遗留的旧账读侧兼容）。

**前置核对：**
1. 基线 HEAD 与 P2 合入后的全量数字（由派工消息给出）核对一致。
2. 给出 `ask_inject`、`review_loop`、`ReviewRound`、`ReviewMark`、`ReviewContext`、`FromHarnessToReviewer*`、`reviewer_link`、`ReviewerTool`、`review.mode` 等的"符号 → 文件"清单，与允许清单比对，差异停。
3. 确认 `websockets` 在仓库内是否还有其他读方，结论写入汇报；确认 `TraceKind` 与 trace 请求类型的实际落点。
4. 对照 reviewer 现有三件套（`harness/interface/reviewer.py`、`harness/null_reviewer.py`、`direct/reviewer_tool.py`）与 spec 4.2 的拟定位置，结构同构；有出入时以现有约定为准并汇报。

**允许清单**

删除：
- `pokemon_agent/reviewer_link/`（整个目录）、`pokemon_agent/direct/reviewer_tool.py`
- `pokemon_agent/harness/interface/reviewer.py`、`harness/null_reviewer.py`、`harness/reviewing.py`、`harness/review_loop.py`
- `pokemon_agent/schemas/reviewer/`（整个目录）
- `pokemon_agent/schemas/harness/communication/FromHarnessToReviewerAskMsg.py`、`FromHarnessToReviewerInjectReq.py`、`FromHarnessToReviewerInjectResp.py`
- `pokemon_agent/schemas/harness/domain/review_context.py`、`review_mark.py`
- `pokemon_agent/settings/schema/review.py`
- `tests/harness/review/`（整个目录）、`tests/_doubles/reviewer.py`、`tests/_review_context.py`

新增：
- `pokemon_agent/schemas/harness/domain/external_note.py`
- `pokemon_agent/harness/interface/note_source.py`、`pokemon_agent/harness/null_note_source.py`、`pokemon_agent/harness/note_view.py`
- `pokemon_agent/direct/note_tool.py`
- `pokemon_agent/settings/schema/note.py`
- 新增 trace 请求类型一个（沿用 `FromHarnessToTraceToolAppend*Req` 命名，放在 `schemas/harness/communication/`）
- `pokemon_agent/prompt/tasks/fragments/human_note/v2/`（含 `prompt.md`、`assemble.py`、`meta.json`）
- 测试：`tests/harness/note/`（`NoteView` 的过期与可见性、harness 接线）、`tests/direct/test_note_tool.py`（文件实现）

修改：
- `pokemon_agent/build.py`、`pokemon_agent/harness/__init__.py`、`pokemon_agent/harness/interface/__init__.py`
- `pokemon_agent/harness/run/harness.py`、`harness/run/runtime.py`、`harness/episode/episode_runtime.py`、`harness/task/task_runtime.py`
- `pokemon_agent/harness/run/plan_run/plan_run.py`、`harness/episode/plan_episode/plan_episode.py`
- `pokemon_agent/harness/run/review_and_judge/review_and_judge.py`、`harness/episode/review_and_judge/__init__.py`、`harness/task/review_and_judge/__init__.py`（删与 reviewer 相关的残余调用）
- `pokemon_agent/schemas/harness/__init__.py`、`schemas/harness/domain/__init__.py`、`schemas/harness/domain/trace_event.py`、`schemas/harness/communication/TraceDecisionReq.py`
- `pokemon_agent/trace/interface/event.py`、`direct/trace/content.py`、`direct/trace/render.py`
- `pokemon_agent/settings/__init__.py`、`settings/schema/__init__.py`、`settings/schema/app_config.py`、`config.json`
- `pokemon_agent/prompt/registry.json`、`prompt/tasks/fragments/human_note/`、`prompt/tasks/decompose/`、`prompt/tasks/run_plan/`（升版本所需）
- `evals/brain_summary/grading.py`、`evals/common/capture_review.py`、`evals/common/node_prelabel_bundle.py`
- `scripts/smoke_chain_fixed.py`
- `pyproject.toml`、`uv.lock`（仅 `websockets` 及其独占依赖，且仅当核实无其他读方）
- tests：`tests/_harness_fixtures/harness.py`、`tests/settings/test_loader.py`、`tests/evals/test_brain_capture.py`、`tests/harness/episode/test_episode_memory_chapter.py`、`tests/harness/episode/test_frozen_episode_plan.py`、`tests/harness/run/test_frozen_run_plan.py`、`tests/harness/run/test_frozen_tasks_entry.py`、`tests/harness/run/test_run_goal_split.py`、`tests/harness/run/test_run_graph_termination.py`、`tests/harness/run/test_run_id_guard.py`、`tests/harness/ledger/test_node_io.py`、`tests/_harness_fixtures/node_io.py`、`tests/direct/trace/test_trace_parse.py`（RD3.17：旧键读侧兼容用例）；907 派工前设计侧全量 grep 补入（2026-11-20）：`pokemon_agent/schemas/harness/domain/trace_kind.py`（删 `REVIEW_INJECT`、`REVIEW_AUDIT` 两个账名，事件 `kind` 为字符串，旧账读成 `OtherContent`，不影响读取）、`pokemon_agent/direct/trace/__init__.py`（删对应两条渲染表项）、`evals/common/brain_capture.py`（不再包 `RecordedReviewer`）、`tests/harness/episode/test_episode_scope_requests.py`、`tests/harness/run/test_plan_reads_memory.py`、`tests/harness/task/test_frame_slot.py`、`tests/harness/task/test_store_step_memory_dialog.py`（去掉对 `reviewer` / `FromHarnessToReviewerInject*` 的引用）
- `tests/prompt/golden/**`（只允许重生成；diff 限定见下）

超出即停。

**验证：**
- 全量 JUnit；失败名单与基线差集为空；用例数变化逐目录解释（`tests/harness/review/` 整体删除、`tests/harness/note/` 与 `tests/direct/test_note_tool.py` 新增）。
- 测试分两层：`NoteView`（fake `NoteSource` + 可控 `now`）覆盖过期、范围、id 匹配；`NoteTool`（临时邮箱目录）覆盖文件缺失、损坏、字段缺失或多余、无时区、正常读取；合起来覆盖 intent §六第 6 条，均走公开出口。
- 接线：fake planner 断言 `plan_run` / `plan_episode` 各读一次、首次询问带入、规划轮数与不带 note 一致、task 层不读、未配置邮箱零等待；`note_read` 字段正确，空读不落账。
- 快照：diff 只含 `human_note` 片段措辞与相关版本号；导出方式同 P2。
- 残留检索：intent §六第 2 条的全部符号，在仓库内（`.coordination/`、`docs/`、冻结数据除外）为零，命令与输出贴进汇报。
- `scripts/smoke_chain_fixed.py` 的 import 通过（`--situation-only` 的实际运行由设计 session 在 main 上复跑）。

**停止条件**
- 立即停：清单外文件需要改动；`websockets` 或 `uv.lock` 无法按规则处理；note 读口需要改变 trace 其他事件的结构；新失败；快照 diff 出现无关改动；git 写操作；模型请求。
- 记录后继续：既有的 2 个失败；日志告警类（按 spec RD3.8 预期的 `WARNING` 不算）。

## 五、冲突判定与契约触点（交主 session）

- **在途事项：** 无；看板 `执行中 / 待合入 / 待派发` 全空。三个检查点自身串行，互不重叠。
- **共享文件：** `pyproject.toml`、`uv.lock`、`config.json`、`.github/workflows/ci.yml`、`pokemon_agent/prompt/registry.json`；每个检查点只在自己的 worktree 改，合入后下一个才开。
- **契约触点（请主 session 登记）：**
  - trace 落盘：P2 删 `judge_verdict.audit` / `human_note`、`choose_verdict.human_note`；P3 新增 `note_read` 事件。Companion 读 trace 时按新字段。
  - 配置：P1 删五项 `review.agent_*` / `ai_countdown_s`，P2 删 `review.layers`，P3 删整段 `review` 并新增 `note.mailbox_path`；本地覆盖配置若含这些键须同步删除（完整替换配置须去掉 `review` 段，稀疏覆盖里的 `review.*` 键会在加载时被拒绝）。
  - note 文件格式（spec RD3.6）：Companion 写入端的契约。
  - 提示词：`goal_table`、`task_table`、`harness_text`、`last_judge`、`decide_action`、`human_note`、`decompose`、`run_plan` 版本升级。
- **作废项：** 看板"reviewer 入口 `_memory(url)` 超时不跟随 `--config`"随 905 作废。

## 六、风险

- 清单来自 grep，间接依赖（例如通过夹具构造）可能漏列：靠前置核对与"超出即停"兜底，每次追加放行发新完整清单。
- P2 的快照量大（`tests/prompt/golden/**` 数十份），验收靠设计 session 读 diff 文件逐类核对，不靠执行方的口头结论。
- 旧 trace 文件按新解析器读会失败；这与"运行产物不兼容旧数据"一致，`memory/tracelog/` 的旧产物本来在 P-2 CP4 的删除计划里。
- 合入顺序固定为 905 → 906 → 907；任一检查点被退回时后续不派。

# plan —— 分层静态检索与动态上下文增量归并

> 依据：`docs/layered_context/spec.md`（执行依据，与本文不一致时以 spec 为准）、`docs/layered_context/intent.md`。
> 流程位置：intent → spec → **plan.md（本文）** → 派工 → 落码。

- **角色**：设计侧（我）写文档、登记台账、派工、验收、提交；执行方只改代码与测试、跑命令、在汇报中给出 CHANGELOG 条目文本，不提交、不建/删 worktree、不改台账、不改 `CHANGELOG.md`。
- **检查点**：CP1（850）→ CP2（851）→ CP3（852）→ CP4（853），严格串行；每个检查点可独立全绿；执行方每过一个检查点即停下汇报，设计侧验收并在分支上提交后再放行下一个。
- **编号**：850 = CP1，851 = CP2，852 = CP3，853 = CP4；先写入 `.coordination/ledger.md` 再派工。
- **分支与 worktree**：分支 `feat/layered-context`，worktree `.worktrees/layered-context`，由用户在 Windows 上原生创建（在设计文档提交之后、从 main 当前提交切出）。基线提交 `<BASE_SHA>` 在文档提交后填入台账与派工消息；未填不派。
- **回退**：一个检查点一个提交，用 `git revert`。
- **真实模型**：本任务全程不调用真实模型，出现任何模型请求即停。M05 真实模型对照在 CP4 合入后另案，先向用户确认费用，且以 spec 第六节的知识补齐为前提。
- **并发**：派工前跑 `python3 .coordination/overlap.py --main main`；`codex/mid-samples-20261104` 等分支若触及本任务文件，先排队。`CHANGELOG.md` 为共享文件，由设计侧合并时整理。

## 动手前第 0 步（每次都做）

在未改动的 worktree 上先跑一次全量 pytest，记录 N0（tests/failures/errors/skipped），把失败用例名单一并汇报。N0 的失败集合应是 `docs/memory_tree/n0_failures.txt` 的子集（该文件是旧口径；已知 2026-11-04 起只剩 WorkBuddy 环境项）。若 N0 出现清单外的失败，停下汇报。此后每个检查点的失败集合不得超出 N0。

## 检查点内容

| CP | 编号 | 内容 | 独立全绿 |
|---|---|---|---|
| CP1 | 850 | 契约与账：`TaskOutput.memory` / `EpisodeOutput.memory`（正常序列化，`TASK_END` / `EPISODE_END` 渲染带 `memory`）、`TaskState.memory` / `EpisodeRunState.memory`、三层载体同构的新增字段（`knowledge` / `background` / `working_set` 及三个 `*_loaded`）、`summarize_task` / `summarize_episode` 返回 `memory`、`close_*` 装入结算、`working_set.py`（`merge_memory`）、`memory_reads.read_child_memory`、`TraceKind.ABSORB_WORKING_SET`。读路径与各单元行为一律不动 | 是 |
| CP2 | 851 | task 层：`store_step_episode_memory` 直接并入、`read_task_working_set` 只装一次、新单元 `retrieve_task_knowledge`、`task_prompt_knowledge` 与 `plan_task` / `review_and_judge` 接线 | 是 |
| CP3 | 852 | episode 层：`absorb_task` 吸收、工作集 / 背景 / 知识三个单元各只在首圈做；删 `knowledge_scene`、`knowledge_at_tasks`、`_needs_refresh`，`knowledge_semantic_memory` 改名 `knowledge` | 是 |
| CP4 | 853 | run 层：`absorb_episode` 吸收；`read_plan_context.py` 拆成 `read_run_working_set` / `read_run_background`，与 `retrieve_run_knowledge` 一样各只在首圈做，写法与另两层同构；新增 `scripts/context_read_audit.py`；全量验收 | 是 |

## 通用规则（写进每条派工消息）

- **不做什么**（放消息最前）：不删任何文件；不改 prompt 文本与版本、不改 `registry.json`；不改知识库（`memory/knowledge_memory/`）、不改 `evals/` 与数据集；不改 `read_prior_siblings` 及 `loop.memory_expansion` 配置；不提交、不合并、不建 / 删 worktree；不调用任何模型。
- 临时产物（basetemp、JUnit XML、日志）放 worktree 根下，不用系统临时目录；不计入改动清单，不暂存。
- JUnit 数字只读 `<testsuite>` 属性（tests / failures / errors / skipped），用 Python 解析；basetemp 路径写在消息里。
- CP1–CP3 跑相关目录（`tests/harness`、`tests/direct/trace`、`tests/budget`、`tests/schemas`，以存在者为准）加对改动文件的 `ruff check` 与 `ruff format --check`；CP4 跑全量 pytest。仓库级 ruff 存量违规不在范围内，只核改动文件。
- 每个 CP 都跑 `python3 scripts/check_prompt_boundary.py --root .`（本任务不碰 prompt，应保持全 OK）。
- 测试只允许为适配契约改断言，不得删除用例；清单外的测试变红 → 立即停。

## CP1（850）允许清单

- `pokemon_agent/schemas/harness/domain/task_io.py`
- `pokemon_agent/schemas/harness/domain/episode_io.py`
- `pokemon_agent/schemas/harness/domain/trace_kind.py`
- `pokemon_agent/direct/trace/__init__.py`
- `pokemon_agent/direct/trace/render.py`（仅 `task_end` / `episode_end`）
- `pokemon_agent/direct/trace/content.py`（仅 `TaskEndContent` / `EpisodeEndContent` 的可选 `memory`；CP1 实施中补列）
- `pokemon_agent/trace/langfuse_support.py`
- `pokemon_agent/harness/task/task_state.py`
- `pokemon_agent/harness/episode/episode_state.py`
- `pokemon_agent/harness/run/run_state.py`
- `pokemon_agent/harness/task/task_done/summarize_task.py`
- `pokemon_agent/harness/task/task_done/close_task.py`
- `pokemon_agent/harness/episode/episode_done/summarize_episode.py`
- `pokemon_agent/harness/episode/episode_done/close_episode.py`
- `pokemon_agent/harness/working_set.py`（新）
- `pokemon_agent/harness/memory_reads.py`
- `tests/harness/layered_context/`（新目录，含 `test_working_set.py`、`test_carried_equals_stored.py`、`test_output_memory_carry.py`；若同级测试目录有 `__init__.py` 则照样加）
- 仅限因"`summarize_*` 返回多一个 `memory` 键"或"trace 账名全集多一个"而必须调整断言的既有测试：`tests/harness/task/test_task_layer.py`、`tests/harness/task/test_task_summary_fallback.py`、`tests/harness/episode/test_episode_memory_chapter.py`、`tests/harness/memory_reads/test_output_serialization.py`（改为断言含 memory）、`tests/direct/trace/test_trace_render.py`、`tests/direct/trace/test_trace_tool_contract.py`

超出即停。

**内容要点**：见 spec 4.1（只加字段，不删 episode 的旧知识字段）、4.2、4.3、4.4。`test_output_serialization.py` 改为断言 `model_dump()` 含 `memory`。
**测试**：T-EQ（真实 `MemoryCapability` + 临时目录，act / task / episode 三种携带对象与读回对象逐字段相等、同序，并列项按到达序）；`merge_memory` 的重复断言、排序、并列；`read_child_memory` 的 0 / 1 / 多行；`summarize_*` 在 `existing` 非空时返回 `memory=None`；`close_*` 装入结算；`model_dump()` 含 `memory`，`task_end` / `episode_end` 渲染带 `memory`。
**停止**：`schemas/harness/domain` 引 `schemas/memory` 出现循环 import；T-EQ 出现任何字段不等（贴出差异字段，不自行"归一化"）。

## CP2（851）允许清单

- `pokemon_agent/harness/task/perceive/__init__.py`
- `pokemon_agent/harness/task/perceive/store_step_episode_memory.py`
- `pokemon_agent/harness/task/perceive/retrieve_act_memories.py`
- `pokemon_agent/harness/task/perceive/retrieve_task_knowledge.py`（新）
- `pokemon_agent/harness/task/task_state.py`
- `pokemon_agent/harness/task/plan_task/__init__.py`
- `pokemon_agent/harness/task/review_and_judge/__init__.py`
- `tests/_harness_fixtures/node_io.py`
- `tests/harness/layered_context/test_task_once.py`、`tests/harness/layered_context/test_task_knowledge.py`（新）
- 仅限因本检查点行为变化必须调整断言的既有测试：`tests/harness/memory_reads/test_act_memory_read_scope.py`、`tests/harness/memory_reads/test_task_background_once.py`、`tests/harness/task/test_task_layer.py`、`tests/harness/task/test_task_scope_rounds.py`、`tests/harness/review/test_task_review.py`、`tests/harness/perceive/test_memory_observation.py`

超出即停。

**内容要点**：spec 5.1。`task_ctx.working_set` 内容必须与改前同样（同序、同元素）；`plan_task` / `review_and_judge` 的请求除 `knowledge` 字段外逐字不变。
**测试**：T-ONCE（task 层：≥ 5 圈，`index` / `expand` / `recall` / `selector` 次数符合守卫，工作集仅首圈装载）；T-KNOW（合成知识记录，见 spec 第八节）；`task_prompt_knowledge` 的顺序与去重；工作集每圈结果与"对同一 task 做一次 `read_working_set`"相等。
**停止**：task 层请求里 `knowledge` 以外的字段与改前不同；要改 prompt 才能过。

## CP3（852）允许清单

- `pokemon_agent/harness/episode/perceive/absorb_task.py`
- `pokemon_agent/harness/episode/perceive/retrieve_task_memories.py`
- `pokemon_agent/harness/episode/perceive/retrieve_episode_index.py`
- `pokemon_agent/harness/episode/perceive/retrieve_knowledge_semantic_memory.py`
- `pokemon_agent/harness/episode/episode_state.py`
- `tests/_harness_fixtures/node_io.py`
- `tests/harness/layered_context/test_episode_once.py`、`tests/harness/layered_context/test_episode_absorb.py`（新）
- 仅限因本检查点行为变化必须调整断言的既有测试：`tests/harness/episode/test_episode_index.py`、`tests/harness/episode/test_episode_scope_requests.py`、`tests/harness/episode/test_episode_memory_chapter.py`、`tests/harness/perceive/test_memory_observation.py`

超出即停。

**内容要点**：spec 5.2、4.3、D6。
**测试**：T-ONCE（episode 层）；T-CARRY（多 task、含失败 task 与场景变化的 episode 图回归：正常路径吸收来源全为 `carried`，结束时 `ep_ctx.working_set` 与库内读回一致）；T-CATCHUP；T-DUP；`guarded` 的 `absorb` 钩子与 perceive 内同名单元合起来只吸收一次；场景变化与 task 失败不再触发知识重查。
**停止**：T-CARRY 中正常路径出现 `store_catchup`（说明结算对象在节点边界丢了 `memory`，汇报 LangGraph 行为，不自行改成别的携带方式）。

## CP4（853）允许清单

- `pokemon_agent/harness/run/perceive/absorb_episode.py`
- `pokemon_agent/harness/run/perceive/read_plan_context.py`
- `pokemon_agent/harness/run/perceive/retrieve_run_knowledge.py`
- `pokemon_agent/harness/run/run_state.py`
- `scripts/context_read_audit.py`（新）
- `tests/_harness_fixtures/node_io.py`
- `tests/harness/layered_context/test_run_once.py`、`tests/harness/layered_context/test_run_absorb.py`、`tests/harness/layered_context/test_context_read_audit.py`（新）
- 仅限因本检查点行为变化必须调整断言的既有测试：`tests/harness/run/test_run_scope_context.py`、`tests/harness/run/test_plan_reads_memory.py`、`tests/harness/run/test_run_scope_requests.py`

超出即停。

**内容要点**：spec 5.3、4.1（同构）；`scripts/context_read_audit.py <trace 目录> [--json]`：按层、按作用域（run / episode / task）汇总 `READ_KNOWLEDGE`（按 `meta.source`）、`SELECT_EXPANSION_CALL`、`READ_SELECTION` 轮数、`READ_EXPANSION`、各 `READ_*_MEMORY`、`ABSORB_WORKING_SET`（按来源）、以及 `*_call` 的 `input_tokens` 按层求和；违反 spec I2 上界时退出码非零。
**测试**：T-ONCE（run 层）；T-CARRY / T-CATCHUP（run 层）；T-TRACE（审计脚本对合成 trace 的计数与越界退出码）；`node_io` 契约；全量 pytest，失败集合不超出 N0。
**停止**：全量失败集合出现 N0 之外的用例。

## 验收（设计侧）

- 读 diff：生产代码全读；新增 / 变更接口核对所有调用点；核对汇报里的 CHANGELOG 条目文本与 JUnit、`git status --porcelain` 一致。
- 实跑复核至少一次（读 JUnit，不信汇报数字）。
- `python3 scripts/check_prompt_boundary.py --root .` 全 OK。
- CP3 另核对 spec 第九节"清理"：`git grep -n "knowledge_scene\|knowledge_at_tasks\|_needs_refresh"` 为 0。
- CP2 另核对：`plan_task` 与 task 层 `review_and_judge` 的请求，除 `knowledge` 外与改前逐字相同。
- CP4 合入前：核对 `ABSORB_WORKING_SET` 的 `origin` 在正常路径全为 `carried`。

## 合入之后

1. 用户补常青市宝可梦中心的位置 / 入口知识（spec 第六节），再谈 M05 对照。
2. M05 单变量真实模型对照另案：先向用户确认费用；同口径报告成功条件、selector 调用数、memory index/expand 次数、recall 次数、各层 prompt token（用 `context_read_audit.py` 出数）。

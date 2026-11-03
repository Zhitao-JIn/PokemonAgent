# plan —— 背景记忆树（memory_tree）

> 依据：`docs/memory_tree/spec.md`（执行依据，与本文不一致时以 spec 为准）、`docs/memory_tree/intent.md`。
> 流程位置：intent → spec → **plan.md（本文）** → 派工 → 落码。

- **角色**：设计侧（我）写文档、登记台账、派工、验收、提交；执行方只改代码与测试、跑命令、写 CHANGELOG 条目，不提交、不建/删 worktree、不改台账。
- **检查点**：CP1（846）→ CP2（847）→ CP3（848），严格串行；每个检查点可独立全绿；执行方每过一个检查点即停下汇报，设计侧验收并在分支上提交后再放行下一个。
- **编号**：846 = CP1，847 = CP2，848 = CP3；先写入 `.coordination/ledger.md` 再派工；作废号标『空号』不回收。
- **分支与 worktree**：分支 `feat/memory-tree`，worktree `.worktrees/memory-tree`，由用户在 Windows 上原生创建。
- **基线（派工前置，未满足不派）**：当前分支 `codex/mid-baseline-20261102` 的工作区有未提交的前序工作——`decompose` v13/v14/v15 目录（未跟踪）、`registry.json` 把 `decompose` 切到 v15、`world/scripts/catalog.py` 等。本任务的 `decompose` v16 以 v15 为底，因此基线必须是**已包含这些改动的提交**。由用户先提交（或授权设计侧提交）该批前序工作；得到提交号 `<BASE_SHA>` 后，设计侧把它填入台账与派工消息。设计文档（intent/spec/plan）先于派工单独提交，不混入前序工作。
- **回退**：一个检查点一个提交，用 `git revert`。
- **真实模型**：本任务全程不调用真实模型。真实模型 A/B（复跑 `mid_buy_and_cure_poison`）在 CP3 合入后另案，须先向用户确认费用。
- **并发**：派工前跑 `python3 .coordination/overlap.py`；当前无活跃分支触及本任务文件（`fix/baseline-test-failures` 与 `feat/pc-landmark` 之间的交集不涉及本任务）；`CHANGELOG.md` 为共享文件，由设计侧合并时整理。

## 检查点内容

| CP | 编号 | 内容 | 独立全绿 |
|---|---|---|---|
| CP1 | 846 | memory 侧：`MemoryIndexRow.stamp`（必填）、真实 `child_count`、`MemoryTreeNode`；读口与 prompt 原状不动 | 是 |
| CP2 | 847 | prompt 侧：`TreeNodeRecord`、`memory_tree` v1、`decide_action` v18 / `judge_success` v14 / `decompose` v16 / `run_plan` v11，全部未激活 | 是 |
| CP3 | 848 | 接线：`read_prior_siblings`、三个调用点、状态字段、请求类型、`brain_tool` 转换、registry 激活、配置清理、reviewer、evals、测试与 golden、文档同步 | 是（整体一个检查点，中途不汇报） |

## 动手前第 0 步（每次都做）

在未改动的 worktree 上先跑一次全量 pytest，记录 N0（tests/failures/errors/skipped）。

基线 `20cbe0b` 所在分支不含 845 的测试修复（`fix/baseline-test-failures`）与 844 的代码，N0 实测 3221/35/0/77；35 个失败用例已冻结在 `docs/memory_tree/n0_failures.txt`，均为既有问题，不在本任务范围内，不修。
验收口径改为**失败集合比较**：每个检查点全量跑后，失败用例集合必须是 N0 集合的子集（不得出现新的失败或 error）；skipped 只允许增加 spec 约定的 `D33:` 前缀用例。执行方的 N0 若与冻结清单不同，停下汇报。

## 已知需要特别处理的点

- **golden 请求文件**：`tests/prompt/golden/**` 下含 `*_background` 字段的 `req.json`（约 80 个）在 CP3 随请求类型一起校验；只在校验必须失败时才改，并逐个汇报改了哪些、为什么。
- **`state_schema_hash`**：CP3 内按既有约定更新对应常量，不为旧值保留分支。
- **`scripts/smoke_chain_fixed.py`**：断言 `memory_expansion == "fixed"`，CP3 随配置清理同步改，列入允许清单。
- **构造点**：CP1 开始前先 `git grep MemoryIndexRow(` 找出所有构造点；已核：`memory/recall.py` 为构造点（须补 `stamp` / `child_count`）；`mcpclient/memory_local.py:91` 是 `MemoryIndexRow(**row)` 对服务端返回字典的反序列化，行字典已带新字段，原则上不需改动。除这两处外若还有生产构造点，停下汇报，不扩改。

## 验收（设计侧）

- JUnit 数字只读 `<testsuite>` 属性，用 Python 解析。
- 读 diff：生产代码全读；新接口核对所有调用点；核对 CHANGELOG 条目与 JUnit、`git status --porcelain` 一致。
- 运行 `python3 scripts/check_prompt_boundary.py --root .`（四条 OK）。
- CP3 另核对 spec 第九节"清理"一条：仓库内不再出现 `read_background`、`read_background_with_directory`、`task_directory`、`TaskDirectoryRecord`、`fixed` 展开分支。

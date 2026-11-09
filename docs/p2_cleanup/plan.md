# P-2 清理（L5）plan

依据：`intent.md`、`spec.md`。分支 `feat/p2-cleanup`，worktree `.worktrees/p2-cleanup`（用户在 Windows 本机创建），基线 main（派工时的 HEAD，tag `before-p2-cleanup-20261109` 打在该提交上）。
编号：CP1 = 884，CP2 = 885，CP3 = 886（派发令 2026-11-09）。CP4 由设计侧执行，不取号（只删数据，不带代码改动；若删到被跟踪文件，提交按"零散维护"处理）。三个执行方检查点严格串行。

## 全线通则（写进每条派工）
- 覆盖执行方规则第三部分第 3 条：允许删除本检查点清单内点名的文件与目录；清单外仍不删。
- 允许清单里"既有测试目录"一律只做机械适配：删除只服务被删对象的测试函数 / 参数化项 / 样例，或因被删字段、参数、类型而调整构造与断言；每个改动的测试文件在偏差说明里列出并写明对应的 spec 条目。
- 改动激活版本 prompt 目录时同步重算该版本 `meta.json` 的 hash（spec D3 例外，仅 CP2 的 D10、CP3 的 D16）。

## CP1（884）—— 旧 prompt 版本（spec §1）
删除：spec D4 所列 34 个版本目录。
修改：`pokemon_agent/prompt/records.py`、`prompt/observation.py`、`prompt/actions.py`、`pokemon_agent/prompt/tasks/*/params.py`、`pokemon_agent/prompt/tasks/fragments/*/params.py`、`pokemon_agent/direct/` 下转换代码（仅删除被删字段的赋值）；测试：`tests/prompt/`、`tests/direct/`、`tests/scripts/test_token_usage_by_provider.py`、`tests/evals/`、`tests/_harness_fixtures/`、`tests/_doubles/` 下既有文件（机械适配）。
验收：spec §5 通则 + CP1 条。

## CP2（885）—— 兼容逻辑（spec §2）
修改：`pokemon_agent/schemas/memory/datastore/`、`pokemon_agent/world/interface/domain/frame_observation.py`、`facts.py`、`pokemon_agent/prompt/records.py`、`pokemon_agent/prompt/tasks/fragments/task_frame/v2/`、`pokemon_agent/prompt/tasks/fragments/memory_records/v7/`（及其他激活版本中命中 D10 的文件，逐个列出）、`pokemon_agent/trace/`、`pokemon_agent/direct/trace/`、`pokemon_agent/schemas/harness/domain/trace_kind.py`、`pokemon_agent/memory/recall.py`、`pokemon_agent/harness/` 下记忆写入点（仅为 D13 补齐必填字段）；测试：`tests/` 下既有文件（机械适配，不含 `tests/reviewer/`）。
新增：trace 包内具名异常文件（若 D12 需要）。
验收：spec §5 通则 + CP2 条。

## CP3（886）—— 死代码（spec §3）
删除：spec D15–D20 点名的文件与目录（含 `pokemon_agent/prompt/tasks/verify/`、`tests/prompt/test_gateway_verify.py`、16 个信封文件中实际存在者、三个桩文件、`index_text.py`、两个空包目录）。
修改：`pokemon_agent/brain/`、`pokemon_agent/direct/`、`pokemon_agent/prompt/`（含 `registry.json` 删 `verify` 条目、激活版本 `assemble.py` 删 `history()` / `goals()` 并重算 hash）、`pokemon_agent/schemas/harness/`、`pokemon_agent/memory/`、`pokemon_agent/mcp_servers/memory_server.py`（仅文档）、`pokemon_agent/mcpclient/world_tool.py`、`pokemon_agent/world/pyboy_world.py`、`pokemon_agent/harness/budget_nodes.py`、`pokemon_agent/settings/schema/`、`config.json`（仅 D21 两处）、`scripts/token_usage_by_provider.py`；测试：`tests/` 下既有文件（机械适配，不含 `tests/reviewer/`）。
验收：spec §5 通则 + CP3 条；D22 扫描表进汇报。

## CP4 —— 旧运行产物（设计侧）
CP3 合入后执行 spec D23。

## 并发边界
- 不改 `pokemon_agent/reviewer/`、`reviewer_link/`、`direct/reviewer_tool.py`、`harness/review*.py`（reviewer 整体重写）。
- 不改激活版本 prompt 的措辞（只允许 D10 / D16 的结构性改写）。
- 不改 tests/reviewer/。
- 验收消息逐个列出实际改动文件完整路径与所属机械适配类别（主 session 要求）。
- 不取消 D33 跳过；不改 evals 冻结数据集。

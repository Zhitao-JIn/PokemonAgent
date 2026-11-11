# choose 单键契约（L10）plan

依据 `intent.md`、`spec.md`。分支 `feat/choose-single-key`，worktree `.worktrees/choose-single-key`（用户在 Windows 本机创建），基线 main 派工时 HEAD，各检查点打 tag `before-choose-single-key-<日期>`。
编号（主 session 取号回执 2026-11-11）：CP1 = 891，CP2 = 892，CP3 = 893。三个检查点严格串行，后一个在前一个验收合入后再派。

## 全线通则（写进每条派工）
- 允许清单里"既有测试目录"只做机械适配：删只服务被删对象的测试、按被改字段/参数/返回值调构造与断言；每个改动的测试文件在偏差说明里列出并写对应 D 号。
- 不改 registry.json 与任何 prompt 目录；不改 `tests/prompt/golden/`；若需改则停。
- 不得用占位值满足必填字段；不留兼容回退。

## CP1 —— `Action` 单键与消费者（spec §一，D1–D7）
修改：`pokemon_agent/brain/interface/domain/action.py`、`brain/interface/domain/__init__.py`、`brain/interface/__init__.py`、`brain/__init__.py`、`brain/interface/domain/results.py`（仅文字）、`brain/brain.py`、`pokemon_agent/direct/brain_tool.py`、`pokemon_agent/direct/trace/content.py`、`pokemon_agent/direct/trace/render.py`、`pokemon_agent/schemas/harness/domain/trace_kind.py`（仅 docstring）、`pokemon_agent/schemas/harness/communication/FromHarnessToGameToolExecuteReq.py`（仅 docstring）、`pokemon_agent/harness/task/plan_task/__init__.py`、`pokemon_agent/mcpclient/world_tool.py`、`pokemon_agent/world/interface/world_port.py`（仅 docstring）、`pokemon_agent/build.py`（仅 `Chooser(...)` 去掉 `action_limits` 实参）、`evals/common/brain_link.py`（同上）、`evals/choose_node/rules.py`、`evals/brain_choose/compare.py`、`evals/brain_choose/inspect_scorer.py`、`evals/agent_goal_run/oracle/composition_console.py`、`evals/agent_goal_run/scorer/movement_scorer.py`、`evals/common/node_case.py`、`evals/common/node_scan_utils.py`、`scripts/smoke_chain_fixed.py`（仅 `Action(...)` 两处）；测试：按 D7 机械适配与新增，涉及 `tests/brain/`、`tests/direct/`（含 `tests/direct/trace/`）、`tests/harness/`、`tests/mcpclient/`、`tests/prompt/`（仅 `test_reflector_structured.py` 一类构造 `Action` 的文件，不含 golden）、`tests/evals/`、`tests/test_evals_capture.py`、`tests/test_evals_choose.py`、`tests/_harness_fixtures/`、`tests/_efficiency_fixtures.py`。
验收：spec §四 + CP1 条（D1–D7，含 D1b）；共享契约单列：brain 公共导出（`ActionSegment` 消失）、trace 里 `action` 的正文形状（`sequence` → `key`）。。不能独立拆分，整体一个检查点。

## CP2 —— world 按键协议收紧成单键（spec §二，D8–D9）
修改：`pokemon_agent/world/interface/world_port.py`、`world/interface/domain/step_outcome.py`（仅 docstring，若有"各键取与"之类表述）、`world/pyboy_world.py`、`pokemon_agent/mcp_servers/world_server.py`、`pokemon_agent/mcpclient/world_tool.py`、`evals/common/world_case.py`、`experiment/paused_window_probe.py`（仅 `step` 那一行）；测试：`tests/world/`、`tests/mcp_servers/`、`tests/mcpclient/`、`tests/_harness_fixtures/`、`tests/evals/common/test_world_case.py`（D9 机械适配与新增）。
验收：spec §四 + CP2 条；MCP tool `step` 入参形状变化在验收消息里单列（共享契约）。

## CP3 —— 删 `action_limits` 配置链（spec §三，D10–D11）
修改：`pokemon_agent/settings/schema/loop.py`、`settings/schema/app_config.py`、`settings/schema/__init__.py`、`settings/__init__.py`、`config.json`（仅删 `action_limits` 段）、`evals/common/node_scan_audit.py`（仅文档条目，若不再成立）；测试：`tests/_harness_fixtures/app_config.py` 与其引用、`tests/settings/`（D11 机械适配与新增）。
验收：spec §四 + CP3 条；`config.json` 与 settings 改动在验收消息里单列（共享契约）；提醒用户删本地覆盖配置里的 `action_limits` 段。

## 并发边界
- 不改 `pokemon_agent/reviewer/`、`reviewer_link/`、`direct/reviewer_tool.py`、`harness/review*.py`。`FromHarnessToReviewerInjectReq` 含 `Action`（`schemas/harness/communication/`），形状随 D1 变化：只因 `Action` 定义变而自动变，不改该文件；执行方若发现 reviewer 侧代码读 `Action.sequence`，立即停并汇报。
- 共享文件：CP1 触 `brain` 公共导出（`ActionSegment` 消失）、trace 里 `action` 字段形状；CP2 触 MCP tool `step` 入参形状；CP3 触 `config.json` / settings schema。须主 session 判定与其它在飞线（含 Companion 线）是否冲突。

## 完成后
- 合入后，用户在 Windows 跑冒烟 A；`fix_lines.md` L10 行更新为已完成。

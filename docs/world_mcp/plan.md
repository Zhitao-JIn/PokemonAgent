# world 与 MCP 通道（L4）plan

依据 `intent.md`、`spec.md`。分支 `feat/world-mcp`，worktree `.worktrees/world-mcp`（用户在 Windows 本机创建），基线 main 派工时 HEAD，打 tag `before-world-mcp-20261111`。
编号：CP1 = 889，CP2 = 890（取号回执 2026-11-11）。两个检查点严格串行，890 在 889 验收合入后再派（CP2 依赖 D3/D4 的 server 校验与 `settled` 信封）。

## 全线通则（写进每条派工）
- 允许清单里"既有测试目录"只做机械适配：删只服务被删对象的测试、按被改字段/参数/返回值调构造与断言；每个改动的测试文件在偏差说明里列出并写对应 D 号。
- 不改 registry.json 与任何 prompt 目录（本线不触及 prompt）；若需改则停。
- 不得用占位值满足必填字段。

## CP1（889）—— world 与 server（spec §一）
修改：`pokemon_agent/world/interface/world_port.py`、`world/interface/__init__.py`、`world/interface/domain/`（新增 `StepOutcome` 文件与导出）、`world/pyboy_world.py`、`pokemon_agent/mcp_servers/world_server.py`、`pokemon_agent/mcpclient/world_tool.py`（扩展放行，仅 `press` 与 `execute` 调 `step` 时传 `enforce_mask` 一个实参 + `press` docstring 理由，D4 修订）；测试：`tests/world/`、`tests/mcp_servers/`、`tests/mcpclient/`（按 D6 机械适配与新增）。
验收：spec §三 + CP1 条（D1–D6）。

## CP2（890）—— 客户端（spec §二）
修改：`pokemon_agent/mcpclient/{client.py,world_tool.py,memory_local.py,__init__.py}`（仅相关 import/文档）、删除 `mcpclient/action_space.py`、`pokemon_agent/schemas/harness/communication/FromHarnessToGameToolExecuteResp.py`、`pokemon_agent/harness/task/act/act.py`、`pokemon_agent/build.py`、`pokemon_agent/settings/schema/deployment.py`、`config.json`、`pokemon_agent/reviewer/__main__.py`（扩展放行，主 session 已裁决：仅第 189 行给 `McpClient` 补传 `request_timeout` 实参，不得改 reviewer/ 其它文件；验收消息单列）、`pokemon_agent/direct/interface/ports.py`（仅若 `execute` 的响应类型文档需同步）；测试：`tests/mcpclient/`、`tests/evals/test_shared_memory_integration.py`、`tests/harness/task/`、`tests/_harness_fixtures/`、`tests/settings/`（D12 机械适配与新增）。
验收：spec §三 + CP2 条（D7–D12）；`config.json` 与 `settings` 改动在验收消息里单列（共享契约）。

## 并发边界
- 不改 `pokemon_agent/reviewer/`（D11 唯一一处例外除外）、`reviewer_link/`、`direct/reviewer_tool.py`、`harness/review*.py`。
- 共享文件：CP2 触及 `config.json` / settings schema / `FromHarnessToGameToolExecuteResp` / `build.py`，须主 session 判定与其它在飞线（含 Companion 线）是否冲突。
- 验收消息逐个列出实际改动文件完整路径与所属机械适配类别。

## 完成后
- 合入后，用户在 Windows 跑冒烟（起点画面与前几步），数字回报主 session。
- `fix_lines.md` L4 行更新为已完成（17 标"不改"）。

## 主 session 裁决（2026-11-11）
- 889、890 不触 prompt 与 registry.json，验收时 hash 应无变化。
- Companion 线之后若改 `reviewer/` 启动入口，须先找主 session 重新判定，不得并行改同一处。

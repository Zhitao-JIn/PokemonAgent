# spec —— 702：恢复体系移除后的小清理

> 编号 702。每个任务一个 worktree；执行方不提交；删除由用户做。
> 依据：`docs/checkpoint_removal/spec.md`（D3、第八节）、`docs/eval/changes_20261028.md`、692a、694 的汇报（无操作兼容参数、`save_state` 的调用方）。**纯清理，不改任何行为。**

## 一、范围（四件事，各自可独立验证）

| 编号 | 内容 | 规则 |
|---|---|---|
| C1 | `evals/common/capture_review.py` 里旧 audit 残余：`ReviewWaitAudit`、`audit_review`（及仅它们用的导入与辅助函数） | 先 `git grep` 确认全仓除自身外无引用；`RecordedReviewer` 与 `brain_capture.py` 所需的一切保留；`tests/evals/test_brain_capture.py` 的录制测试不动 |
| C2 | 两个无操作的兼容参数：`pokemon_agent/mcpclient/memory_tool.py` 里 `MemoryMcpTool.__init__` 的 `snapshot_root`；`MemoryTool.build`（`mcpclient/memory_local.py`）的 `memory_root`。694 之后它们不再参与任何存储或快照 | 先读代码确认它们现在**确实没有任何作用**（只是被忽略）；调用点一并改：`pokemon_agent/build.py:123`、`pokemon_agent/reviewer/__main__.py:192`、`tests/_doubles/memory_server.py`、评测里传 `memory_root` 的地方（`evals/memory_store_recall/solver.py`）；若任何一个参数其实还有作用，**停下汇报** |
| C3 | GameTool 与 MCP 的 `save_state` 链：`pokemon_agent/direct/interface/ports.py` 的 `GameToolPort.save_state`、`pokemon_agent/mcpclient/world_tool.py` 的 `save_state`、`pokemon_agent/mcp_servers/world_server.py` 的 `save_state` 工具、请求与响应信封 `FromHarnessToGameToolSaveStateReq/Resp`（源文件与 `schemas/harness/__init__.py` 的导出）、`WorldPort.save_state`（`pokemon_agent/world/interface/world_port.py`）与其实现 | 692a 的汇报：恢复包删除后这条链**没有非测试的生产调用方**；数据集构建脚本（`injured_start.py`、`long_start.py`、`mid_starts.py`）直接用 emulator 的 `save_state`，**不经过这条链，不动**。`load_state`（以及 reset 的 `state_base64`）与启动时按 `.state` 恢复世界的路径**保留**。逐项用 `git grep` 核对调用方；只删确认没有非测试调用方的；测试里专测这条链的用例列入"需要用户删除"或只改依赖部分，不放宽断言；**任何拿不准的（例如 `PyBoyWorld.save_state` 的保真测试是否还有别的用途）停下汇报** |
| C4 | `branch` 的可配置口：`settings` 的 `run.branch`（`pokemon_agent/settings/schema/deployment.py`、`default.json`）、`RunState.branch`（`pokemon_agent/harness/run/run_state.py`）与读取它的地方、`evals/common/overlay.py` 的 `run.branch`、`evals/agent_short_goal_run/solver/runner/one.py` 与 `solver/record.py` 里记录的可变 branch。**保留**：trace 元数据里的 `branch` 字段与 `(run_id, branch)` 定址（恒为 `main`）、`RunResult.branch`（恒为 `main`，scorer 与旧数据读它）、`TraceTool.build(..., branch=...)` 的参数 | 先盘点：`git grep -n -w "branch"` 全部命中分类（A 本任务 / B trace 定址保留 / C 测试 / D 拿不准）贴进汇报；**D 类与任何涉及行为的拿不准停下汇报** |

## 二、不做

- **样本 `start.kind="archive"` 的历史命名**：它在三个数据集的 `samples.jsonl` 里，改它会改数据文件与哈希，属于数据格式清理，另立任务（703 一并考虑），本任务不动；
- 不动 `evals/dataset/` 下的旧格式冻结数据与 72 个 `D33` 跳过测试；不动 `pokemon_agent/direct/trace`、`pokemon_agent/trace`；不动判稳、预算、评分规则；不改 `docs/`。

## 三、验收

- 先取全量基线（预期 `tests=2954`，以实测为准，`failures=0`、`errors=0`、`skipped=72`）；最终同口径，`tests` 的减少量逐个列出被删用例与理由（只允许删"专测被删接口"的用例，**不得删有效测试，不得改断言来迁就**）；`skipped` 仍为 72。
- 守卫四条 `[ OK ]`；ruff 三项；两种 `git diff --stat` 逐行一致；`CHANGELOG.md` 顶部新增 702 条目。
- `git grep` 复查：C1 的 `ReviewWaitAudit|audit_review`、C2 的 `snapshot_root`、C3 的 `SaveStateReq|SaveStateResp|\.save_state\(`（排除数据集构建脚本里的 emulator 调用与待删测试）、C4 的 `run\.branch|RunState.*branch` 在代码与测试里无命中，贴输出。
- 汇报要有：四件事各自的盘点表与处理；需要用户删除的清单（源文件与测试）；拿不准的项。

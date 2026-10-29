# spec —— 712a：world reset 精简（删除死参数）

> 编号 712a。每个任务一个 worktree；执行方不提交；删除由用户做。分支建议 `feat/world-reset-slim`，工作树 `.worktrees/world-reset-slim`。
> 依据：`docs/memory_read_unify/intent.md`（第三节"world reset 精简"、Q5）。本任务是纯删除型精简：**不改任何行为**，只去掉没人读的参数。
> 本 spec 里的事实均由设计侧读代码核实；"待执行方核实"的项在对应检查点先核实，与此处不符就停下汇报。

## 一、要解决的问题

`WorldPort.reset` 收五个参数（`task_id`、`goal`、`success_criteria`、`max_steps`、`initial_state_hint`）。`PyBoyWorld.reset` 把它们存进内部 `_Task` 小结构，但之后没有任何代码读它的字段：`self._task` 只在 `get_action_space`、`step`、`perceive_task` 里用来断言"已经 reset 过"。调用方（oracle、world 用例、`world_server_cli`）传的是占位值（"deterministic oracle"、"world 用例测评"、"startup-preview"）。

为了喂这五个参数，harness 还要在 `new_run` 里合成一个引导 `Task`（`start_task_for`），评测 runner 又造一个（`_task_for`）。这些全是死代码。

## 二、决定

| 编号 | 决定 |
|---|---|
| D1 | `pokemon_agent/world/interface/world_port.py`：`WorldPort.reset` 改为 `reset(self, *, start_state: bytes \| None = None) -> None`。删除 `task_id`、`goal`、`success_criteria`、`max_steps`、`initial_state_hint` 五个参数，同步改 docstring（去掉"参数是 `Task` 拆开的裸字段"一段；保留 `start_state` 的说明与"start_state 非 None 时必须非空"的前置条件；删掉"max_steps > 0"前置条件） |
| D2 | `pokemon_agent/world/pyboy_world.py`：删除 `_Task` dataclass 与 `self._task`；新增 `self._reset_done: bool = False`，`reset` 末尾置 `True`；`get_action_space`、`step`、`perceive_task` 里原来的 `assert self._task is not None, "<方法名>() before reset()"` 改为 `assert self._reset_done, "<方法名>() before reset()"`，**断言文案一字不改**。删除 `assert max_steps > 0` 与对应参数；起点优先级（`start_state` > `state_path` > 开机）与读档后推进一帧的行为**不变**。清理随之变成未使用的 import 与 `dataclass` 导入（若仅此处用） |
| D3 | `pokemon_agent/mcp_servers/world_server.py`：MCP 工具 `reset` 的参数改为 `state_base64: str \| None = None, client_id: str \| None = None`；租约检查、`state_base64` 解码、调用 `_w().reset(**start_arguments)` 的逻辑不变；docstring 去掉任务字样 |
| D4 | `pokemon_agent/mcp_servers/world_server_cli.py`：启动预览处 `world.reset(...)` 改为 `world.reset()` |
| D5 | `pokemon_agent/direct/interface/ports.py`：`GameToolPort.reset(self) -> None`（无参）。`pokemon_agent/mcpclient/world_tool.py`：`WorldMcpTool.reset(self)` 只带 `client_id`，已绑定起点字节（`use_start_state`）时照旧带 `state_base64`；`use_start_state` 不变；docstring 改为"开新一局" |
| D6 | `FromHarnessToGameToolResetReq`：从 `pokemon_agent/schemas/harness/__init__.py` 的 import 与 `__all__` 移除；删掉所有 import 点（`ports.py`、`world_tool.py`、`run_entry.py`、`evals/agent_short_goal_run/solver/runner/one.py`、`evals/common/world_case.py`、测试）。**文件 `pokemon_agent/schemas/harness/communication/FromHarnessToGameToolResetReq.py` 不删**（执行方不删除任何文件），列入汇报的"需要用户删除"清单 |
| D7 | `pokemon_agent/harness/run/run_entry.py`：删除函数 `start_task_for`（含 `__all__` 里的条目）；`new_run` 删除 `start_task` 形参及 docstring 里对应段落；世界 reset 处删掉"显式 start_task > 表序第一条 > 合成"的选择，改为 `deps.game.reset()`；保留"世界起点只在 run 开始时载一次"那段注释的前半（解释为什么 reset 住在这里），删掉讲 `reset_task` 的后半。清理变成未使用的 import（`Task`、`Goal` 视是否仍被他处使用而定） |
| D8 | `pokemon_agent/harness/run/harness.py`：`RunHarness.run` 删除 `start_task` 形参、docstring 里对应一行、转调 `new_run` 时的 `start_task=` |
| D9 | 评测：`evals/agent_short_goal_run/solver/runner/one.py` 删除 `_task_for` 与 `start_task = _task_for(sample)`，预检处改 `game.reset()`，`harness.run(...)` 不再传 `start_task`，删除讲 `start_task` 的注释；`evals/agent_short_goal_run/oracle/runner.py` 第 132 行 `world.reset(task_id=..., goal=..., ...)` 改为 `world.reset(start_state=...)`（只保留原来传给 `start_state` 的那个表达式）；`evals/common/world_case.py` 的 `world.reset(FromHarnessToGameToolResetReq(...))` 改为 `world.reset()` |
| D10 | **不动** `Task` 类与 `EvalSample.initial_state_hint`：样本里的 `initial_state_hint` 是数据集元数据，数据集构建（`dataset/build/*.py`）与 `scripts/lint_prompt_generalization.py` 在用，保持原样。`Task.initial_state_hint` 字段本身留给 712b-Ⅱ 处理 |
| D11 | 只改注释：`pokemon_agent/brain/interface/domain/task.py` 文档第 3 行"**跨层**：也出现在 `WorldPort.reset()` / `GameToolPort.reset()` 的签名里"，与 `pokemon_agent/schemas/harness/domain/goal_entry.py` 文档中"`Task` 还出现在 `WorldPort.reset()` / `GameToolPort.reset()` 的签名里，往里……"那一句：改成与事实一致（`Task` 不再出现在 world 契约里）。除这两处文档字符串，这两个文件不改 |
| D12 | 测试：按新签名改。测试替身里的 `def reset(self, req)`、`def reset(self, req: FromHarnessToGameToolResetReq)` 改为 `def reset(self)`（保留替身内原有的"置 ready/state"逻辑）；`**kwargs` 形式的替身（`tests/mcpclient/world_tool/conftest.py`、`tests/mcp_servers/test_mcp_world_server.py`）按 MCP 工具新参数调整；断言一条都不放宽。只测被删接口的**整份**测试文件，留在 worktree 不删，列入"需要用户删除"，最终跑两遍（全量允许红 + `--ignore=` 那些文件必须绿）；混合文件只删专测被删接口的用例 |

## 三、检查点

| 检查点 | 内容 | 核对点 |
|---|---|---|
| CP0 核实 | 完成第五节核实项，贴 grep 输出 | 与本 spec 的事实一致 |
| CP1 world 侧 | D1、D2、D3、D4 | `WorldPort`、`PyBoyWorld`、MCP 工具、cli 签名一致；断言文案未变 |
| CP2 harness 与 tool 侧 | D5、D6、D7、D8 | `git grep` 里 `FromHarnessToGameToolResetReq`、`start_task_for`、`start_task` 在 `pokemon_agent/` 下为 0（用户待删的文件除外） |
| CP3 评测与注释 | D9、D10、D11 | `evals/`、`scripts/` 下 `start_task`、`_task_for`、`ResetReq` 为 0 |
| CP4 测试 | D12 | 全量测试绿，现有断言一条未改 |

## 四、允许范围

- `pokemon_agent/world/interface/world_port.py`、`pokemon_agent/world/pyboy_world.py`
- `pokemon_agent/mcp_servers/world_server.py`、`pokemon_agent/mcp_servers/world_server_cli.py`
- `pokemon_agent/direct/interface/ports.py`、`pokemon_agent/mcpclient/world_tool.py`
- `pokemon_agent/schemas/harness/__init__.py`（只去掉 `FromHarnessToGameToolResetReq` 的 import 与 `__all__` 条目）
- `pokemon_agent/harness/run/run_entry.py`、`pokemon_agent/harness/run/harness.py`
- `pokemon_agent/brain/interface/domain/task.py`、`pokemon_agent/schemas/harness/domain/goal_entry.py`（仅 D11 的两处文档字符串）
- `evals/agent_short_goal_run/solver/runner/one.py`、`evals/agent_short_goal_run/oracle/runner.py`、`evals/common/world_case.py`
- 依赖上述接口的测试与夹具（`tests/_harness_fixtures/world.py`、`tests/evals/agent_short_goal_run/` 下的 `test_budget_wiring.py`、`test_cancel_start.py`、`test_healing_start.py`、`test_runner_lease.py`、`test_start_order.py`、`test_tier_runner.py`，`tests/harness/run/` 下的 `test_frozen_run_plan.py`、`test_frozen_tasks_entry.py`、`test_run_goal_split.py`，`tests/mcpclient/world_tool/`、`tests/mcp_servers/test_mcp_world_server.py`、`tests/evals/common/test_world_case.py`，以及第五节核实出的其他文件），只改依赖部分
- `CHANGELOG.md`

不改：`docs/`（除本 spec）、数据集、冻结种子、`pokemon_agent/memory/`、`pokemon_agent/brain/`（D11 的文档字符串除外）、`pokemon_agent/prompt/`、`Task` 与 `GoalEntry` 的字段。

## 五、待执行方先核实（动手前必须核）

1. `git grep -n -E "start_task|start_task_for|FromHarnessToGameToolResetReq|\.reset\(|def reset" -- pokemon_agent evals scripts tests`：列出全部命中，与 D1–D12 的文件清单对账；清单外的命中停下汇报。
2. `pokemon_agent/world/pyboy_world.py` 里 `self._task` 的全部读取点：设计侧核实只有三处断言（`get_action_space`、`step`、`perceive_task`），没有别处读 `_task.task_id`、`.goal` 等字段；若发现别的读取，停下汇报。
3. 是否还有别的 `WorldPort` 实现或替身带旧签名：`git grep -n "def reset("`（设计侧已知：`pokemon_agent/` 内为 `world_port.py`、`pyboy_world.py`、`ports.py`、`world_tool.py`、`world_server.py`；测试内见 D12）。
4. `tests/mcp_servers/` 与 `tests/mcpclient/world_tool/` 是否断言了 `reset` 的参数名（如 `task_id`）：有则按 D3、D5 的新参数改，不放宽。
5. `scripts/` 与 `experiment/` 里是否有调用 `world.reset(` 的脚本：`experiment/` 不入库，不改；`scripts/` 内命中则列入汇报，按 D9 同法改，范围外则停下。

## 六、测试要求

- 不调用真实模型。允许启动模拟器仅限现有测试已有的用法。
- 新增测试：无（纯删除型）。若 D2 的 `_reset_done` 没有现成用例覆盖"reset 前调用抛断言"，补一个合成测试：`PyBoyWorld` 未 reset 时调用 `step`、`get_action_space`、`perceive_task` 各抛带原文案的 `AssertionError`（可用现有 world 测试夹具；若需要真实 ROM 而夹具没有，则只在汇报里说明，不新增）。

## 七、验收

- 全量基线先取（预期以实测为准，`failures=0`、`errors=0`、`skipped=72`）；最终同口径；**现有断言一条都不改**。
- 守卫四条 `[ OK ]`；ruff 三项；两种 `git diff --stat` 逐行一致；`CHANGELOG.md` 顶部新增 712a 条目（五段），"影响面"里写明 world MCP 工具 `reset` 的参数变化。
- `git grep` 复查并贴输出：`start_task`、`start_task_for`、`_task_for`、`FromHarnessToGameToolResetReq`、`_Task` 在 `pokemon_agent/`、`evals/`、`scripts/`、`tests/` 下为 0（用户待删文件除外）。
- 汇报含：每个检查点的改动文件清单；"需要用户删除"清单（至少含 `FromHarnessToGameToolResetReq.py`）；`state_schema_hash` 是否变化（预期不变，因为不涉及 state 类）。

## 八、停止条件

遇到下列任一情形停下汇报，不要重试、不要绕过：改动超出允许范围；起点不是全绿；`_task` 有断言以外的读取；需要改 `Task` 或 `GoalEntry` 的字段；`state_schema_hash` 变化；需要执行被禁止的 git 命令；任何真实模型调用。

## 九、不做

不改 `Task`、`GoalEntry` 的字段；不改 `EvalSample.initial_state_hint`；不改 `reset` 的行为（起点优先级、读档后推进一帧、租约）；不动 prompt、判定逻辑；文档同步（`docs/spec/world/` 等）另案（697b）。

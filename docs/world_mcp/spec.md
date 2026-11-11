# world 与 MCP 通道（L4）spec

依据 `intent.md`。P-2：不留兼容分支，新增必填字段不给默认值，禁止为过类型塞占位值。"零调用者"一律按全仓判定（`pokemon_agent/`、`scripts/`、`evals/`、`experiment/`、`tests/`）。

## 一、world 与 server（CP1）

**D1 `step` 返回结果。** `world/interface/domain/` 新增类型 `StepOutcome`（`settled: bool | None`、`waited_frames: int`，无默认值），由 `world/interface/__init__.py` 导出；`WorldPort.step(segments, *, settle=True) -> StepOutcome`。`settle=False` 时 `settled=None`、`waited_frames=0`（"未要求等待，不作稳定性声明"）。`world_port.py` 的 `step` / `reset` / `load_state` docstring 同步，并修掉文中"进程内模式下 `mcpclient/game_tools.py`"这句已过期的话（只改这一句，不顺手改其他文档）。

**D2 等待只留 world 一处。** `PyBoyWorld.step(settle=True)`：每次按键 `button + _tick(PRESS_FRAMES)` 之后，用 `WorldConsoleAdapter(self)`（函数内延迟 import，避免与 `console_adapter` 互相 import）调用现有 `screen_wait.wait_settled(console, before_scene=按键前的 TaskScene)`；预算与稳定判据不变（沿用 `StableWait` 默认值）。返回 `StepOutcome(settled=所有按键的 settled 取与, waited_frames=累计)`。`wait_settled` 本身不改。

**D3 server `step` 收口。** `mcp_servers/world_server.py::step` 删除自带的 `console.press` + `wait_settled` 循环与 `PyBoyWorld` 相关 import，统一 `outcome = _w().step(pairs, settle=settle)`；信封 `data` 为 `{"moved": …, "settled": outcome.settled}`（`settled` 为 `None` 时输出 JSON null）。`moved` 的计算保持：前后各读一次位置。

**D4 server 校验键（2026-11-11 修订）。** server `step` 新增**必填**参数 `enforce_mask: bool`（无默认值）。`enforce_mask=True` 时，执行前读 server 当前帧的 `_w().get_action_space()`，任一 `segments` 键名在 `space.mask` 里不为 True → 返回 `fail("rejected", …)`（沿用现有 `fail` 与租约拒绝同形的信封，不抛异常，不推进世界）；`enforce_mask=False` 时只保留"键名属于 `all_actions()`"断言。脚本 tool 不加此检查（脚本自己按当前帧校验并返回具名失败码，现有行为不变）。
修订原因：889 的前置扫描发现评测用例 `evals/world_script_execute/dataset/v1/cases.jsonl` 的 `naming_enter_name:name_after_typing` 在开跑前按 `select`，此时 mask 为 False——开跑前的按键是评测造场景（setup），不是 agent 决策，不应受 mask 约束。因此：agent 决策路径（`WorldMcpTool.execute`）传 `enforce_mask=True`，评测直连口（`WorldMcpTool.press`）传 `enforce_mask=False`；`press` 的 docstring 写明理由。889 与 890 都不得再引入其它旁路。两处客户端调用在 889 内一并改（见 plan CP1 允许清单扩展），保证每个检查点都自洽。

**D5 读档帧口径：都不 tick。** `PyBoyWorld.reset` 的字节起点与文件起点两个分支，读档后删除 `self._tick(1)`；开机分支（`BOOT_FRAMES`）不变。`reset` 与 `load_state` 的 docstring 写成同一句口径："读档后不推进帧"。执行方须在测试里证明：对同一份 `.state`，`reset(start_state=…)` 与 `load_state(…)` 之后 `perceive_task()` 的观测（`observation` 与 `frame_png`）相同，且 `frame_png` 非空。若读档不 tick 时画面缓冲过期（`frame_png` 与读档后第一次 tick 的结果不同、并导致观测不同），停下汇报，不自行改回 tick。

**D6 CP1 测试。** `tests/world/`、`tests/mcp_servers/`、`tests/mcpclient/`（因 server 契约改变而需调整假 server / 信封断言的既有文件）只做机械适配；新增：(a) `PyBoyWorld.step` 返回 `StepOutcome`（settle 开/关）；(b) server `step` 的 `data.settled`；(c) `enforce_mask=True` 时键不在 mask 内被拒、`enforce_mask=False` 时放行；(d) D5 的一致性证明。

## 二、客户端（CP2）

**D7 长连接。** `mcpclient/client.py::McpClient`：由后台事件循环里的一个任务持有 `streamablehttp_client` 与 `ClientSession` 并保持打开（`start()` 或首次调用时懒打开），所有调用复用它；`stop()` 关闭。会话已关闭或传输已断时，下一次调用重新建立一次；**失败的那次 tool 调用本身绝不自动重试**（`step` 与脚本不是幂等的）。`__list_tools__` 约定、`call_tool_sync`、`call_tool_result_sync` 的外部行为与返回形状不变。

**D8 超时取消与会话丢弃。** `future.result(timeout)` 超时时：先 `future.cancel()`，再丢弃当前会话（下一次调用重建，避免迟到的应答串到后面的请求上），然后抛新增的具名异常 `McpCallTimeout`（`McpTransportError` 的子类，信息含 tool 名与秒数）。**已知残余风险（写进 `client.py` 的类 docstring）**：服务端已经在跑的脚本不会被中止，world 仍会把它跑完，客户端回来之后下一次读到的可能是仍在变化的世界；本检查点不解决这一半。

**D9 超时来自配置。** `settings/schema/deployment.py` 的 `services` 段新增必填 `mcp_request_timeout_s: float`（无默认值，`> 0` 校验）；`config.json` 填 `300.0`（world 评测自己给脚本留 300 秒）。`McpClient.__init__` 的 `request_timeout` 改为必填（删掉 `= 120.0`）；`WorldMcpTool.build`、`mcpclient/memory_local.py` 的构造、`build.py` 把它传到每个 `McpClient`。同步改：`tests/` 中直接构造 `McpClient` 的既有文件（机械适配）。

**D10 删客户端掩码重算。** 删除 `mcpclient/action_space.py`；`WorldMcpTool.execute` 去掉 `action_space_for` 与基于 `req.observation` 的"键 / 脚本在空间内"断言；保留结构性前置条件（键动作必须单键：`len(action.sequence) == 1`）。`get_action_space` 的 docstring 改成"原样返回 server 的能力掩码"（去掉"补按键说明、连按用法与地图规则"这句不实的话）。`FromHarnessToGameToolGetActionSpaceReq` 保持不变（本线不动其字段）。

**D11 `settled` 贯通。** `FromHarnessToGameToolExecuteResp` 新增必填字段 `settled: bool | None`：键路径取 server 的 `data.settled`，脚本路径为 `None`（脚本由 `observations[*].settled` 自己报告）。`harness/task/act/act.py` 键路径：`resp.settled is False` 时追加 `TraceKind.WARNING`（`warning_code="key_unsettled"`、`warning_detail=本圈步号`，与脚本路径 `observation_unsettled` 同形，同一个 `meta`）。`reviewer/__main__.py` 第 189 行的 `McpClient(mcp_endpoint(url))` 因 D9 缺必填参数会构造失败，**仅允许**补传 `request_timeout=` 一个实参（取值方式由执行方在该处就近取最小改法，并写进偏差说明）；这是对 reviewer 目录唯一一处改动，需主 session 事先裁决。

**D12 CP2 测试。** `tests/mcpclient/`、`tests/evals/test_shared_memory_integration.py`、`tests/harness/task/`、`tests/_harness_fixtures/` 的既有文件只做机械适配；新增：(a) 长连接复用（同一个会话完成多次调用、握手次数为 1）；(b) 超时抛 `McpCallTimeout` 且会话被丢弃重建；(c) 断连后下一次调用重建一次、失败调用不被重放；(d) 配置缺 `mcp_request_timeout_s` 时加载即报错；(e) `execute` 不再依据观测断言；(f) 键未稳定时 act 写 `key_unsettled` 警告。

## 三、通则（验收）
- 全量按目录跑 pytest，已知基线失败不算回归：`tests/direct/trace/test_model_identity.py` 2；执行方环境里不失败但设计侧 Linux 副本有的 `test_wiring` 2、`shop_quit` 2、`test_ai_seat` 记名称即可。基线数字：887/888 合入后的 3350 tests / 2 failures / 0 errors / 77 skipped。
- `rg "action_space_for|mcpclient.action_space" pokemon_agent scripts evals experiment tests` 为空。
- `rg "request_timeout: float = " pokemon_agent/mcpclient` 为空。
- 不得出现占位值（`""`、`0`、`[]`）来满足新增必填字段。
- 每个改动的测试文件在偏差说明里列出并标对应 D 号。
- **Windows 冒烟由用户跑**（reset 不再 tick 改变了生产 run 的起点画面一帧，需要一次真实 run 的起点与前几步数字）；不在执行方验收范围内，合入回报里写"待用户跑"。

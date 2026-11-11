# choose 单键契约（L10）spec

依据 `intent.md`。条款编号 D1 起；检查点见 `plan.md`。

## 一、CP1：`Action` 单键与消费者

**D1 `Action` 改成单键。** `pokemon_agent/brain/interface/domain/action.py`：
- 字段 `key: str | None`（`min_length=1`）与 `script: ScriptCall | None`；校验"恰好一个非空"（沿用现有 `_one_shape` 的语义）。两个字段都无默认值以外的占位：`key` 与 `script` 均默认 `None`，靠校验保证恰好一个。
- 删除 `ActionSegment`、`Action.sequence`、`Action.segments()`；`describe()` 返回键名或 `script:<name>(<args>)`（与现在单键 `times==1` 时的结果逐字相同，记忆里的动作文本不变）。
- 模块 docstring 里"不带上限常量 / 连按段"的论述同步改写；类 docstring 去掉"按序按键链"。
- `brain/__init__.py`、`brain/interface/__init__.py`、`brain/interface/domain/__init__.py` 去掉 `ActionSegment` 导出；`results.py` 里的相关文字同步。

**D1b trace 正文跟着单键（用户确认，2026-11-11）。** `direct/trace/content.py` 与 `direct/trace/render.py`：
- 按键形正文由 `{"sequence": [{"name": "up", "times": 1}]}` 改为 `{"key": "up"}`；脚本形不变。`choose_verdict` 与 `act_call` 的按键形共用同一个渲染函数（现 `action_sequence`），改名并返回单键形状，记 `key` 一个字符串，不再记 `times`。
- `content.py`：删除 `Segment`（及其导出），`ChooseVerdictContent` 与 `ActCallContent` 的 `sequence: list[Segment]` 换成 `key: str | None`；"key / script 两形恰好一个非空"的说明与解析器的区分依据随之改成 `key` / `script`。`render.py` 里 `_check_read_accounts` 等对 `sequence` 的守卫、模块 docstring 里关于 `sequence` / `segment_count` / `press_count` 的论述同步改写。
- `schemas/harness/domain/trace_kind.py` 的相关 docstring、`schemas/harness/communication/FromHarnessToGameToolExecuteReq.py` 里"`sequence` 恒为单段"的 docstring 同步（仅文字）。
- 旧 trace（带 `sequence` 的事件）不再能被新模型解析，按 P-2 不留兼容；写进 changelog 影响面。

**D2 解析产出单键。** `brain/brain.py` 解析 choose 输出：命中按键 → `Action(key=name)`；脚本分支不变。失败语义、重试、prompt、`keys` 校验均不变。

**D3 删 `Chooser._normalize` 与限额。** `direct/brain_tool.py`：
- 删除 `_normalize`、`warn_interact_times_clamped` 的写入、对 `INTERACT_KEY` / `DIRECTION_KEYS` 的 import 与 `_illegal` 中只服务它的部分（若 `_illegal` 另有调用点则保留）。
- `Chooser.choose` 返回 brain 的 `result.action` 原样，调用账不再带 `warn_interact_times_clamped`。
- `Chooser.__init__` 删除 `action_limits` 形参及其所有调用点：`build.py`、`evals/common/brain_link.py`、测试夹具与测试里的构造。（配置本身 `AppConfig.action_limits` 在 CP2 删除；CP1 结束时它仍存在但已无消费者，须在偏差说明里写明。）

**D4 `plan_task` 不再截断。** `harness/task/plan_task/__init__.py`：删除"取首段、times 置 1"与 `choose_sequence_truncated` 警告；`action` 原样落 `CHOOSE_VERDICT` 并写入 state。模块 docstring 的账说明同步（不再提"动作截断 warning"）。

**D5 执行层读 `key`。** `mcpclient/world_tool.py::execute`：键路径用 `action.key`（非脚本时它必非 `None`，以 assert 表达前置条件），发往 server 的 `segments` 恒为 `[[key, 1]]`（CP2 再把协议收成单键）；去掉 `len(action.sequence) == 1` 那条断言（类型已保证）。`world/interface/world_port.py` 的 docstring 里"`Action.sequence` 拆开的裸字段"改成"`Action.key`"。server 与 `WorldPort.step` 的 `segments` 协议在 CP1 不变，由 CP2（D8）收紧。

**D6 评测侧消费者。** 只做改读 `Action.key` 的机械适配，不改评测数据格式：
`evals/choose_node/rules.py`、`evals/brain_choose/compare.py`、`evals/brain_choose/inspect_scorer.py`、`evals/agent_goal_run/oracle/composition_console.py`、`evals/agent_goal_run/scorer/movement_scorer.py`、`evals/common/node_case.py`、`evals/common/node_scan_utils.py`。其中 `node_case.py` 自带一份 `ActionSegment` / `Action` 镜像，用来读**录制的 trace**：改成与新 `Action` 同形（`key` / `script`），因为 trace 里 `action` 字段的形状随 D1 变了。`ActionMatcher.max_times`（冻结数据格式）保留，`compare` 里"每段次数 ≤ max_times"的判断删除（次数恒为 1，且 `max_times ≥ 1` 恒成立）。
`scripts/smoke_chain_fixed.py` 里 `ScriptedBrain` 构造 `Action(sequence=[ActionSegment(...)])` 的两处同步改为 `Action(key=...)`（该脚本 B 路径已过时，只保证 A 路径不被本线弄坏）。

**D7 CP1 测试。** 既有测试按 D1–D6（含 D1b） 机械适配：凡构造 `Action(sequence=[ActionSegment(...)])` 的改为 `Action(key=...)`；只测 `_normalize` 规则 / 截断警告 / `warn_interact_times_clamped` 的用例整体删除。新增：
- (a) `Action` 形状校验：`key` 与 `script` 恰好一个；两者皆空 / 皆有、`key` 为空串均抛 `ValidationError`；`describe()` 的键与脚本两种输出。
- (b) `Brain.choose` 解析 `{"action":"up"}` 产出 `Action(key="up")`；脚本名产出脚本调用。
- (c) `Chooser.choose` 原样返回 brain 的动作，调用账不含 `warn_interact_times_clamped`。
- (d) `plan_task` 原样传递动作，不写 `choose_sequence_truncated`。
- (e) `WorldMcpTool.execute` 键路径发往 server 的 `segments` 恰为 `[[key, 1]]`。
- (f) `evals` 的 `node_case` 读新形 trace 的 `action`（`key` 与 `script` 两种）。
- (g) trace：`choose_verdict` 与 `act_call` 按键形的正文恰为 `{"key": ...}`（无 `sequence`、无 `times`），脚本形不变；新形事件可被 `content.py` 的模型解析，旧形（带 `sequence`）被拒绝。

## 二、CP2：world 按键协议收紧成单键

**D8 `step` 只收一个键。** 全仓核实：没有任何调用方发多键或连按（`execute` 恒 `[[key,1]]`，`world_case.start_world` 逐键 `[(key,1)]`）。收紧：
- `world/interface/world_port.py::WorldPort.step(self, key: str, *, settle: bool = True) -> StepOutcome`；docstring 去掉"段"、"链中间的键用 `settle=False`"与"逐键汇总"的表述，只说"按一个键，之后按 `settle` 决定是否等稳定"。`StepOutcome` 的 docstring 若提到"各键取与 / 累计"，改成单键语义；字段 `settled: bool | None`、`waited_frames: int` 不变。
- `world/pyboy_world.py::PyBoyWorld.step(self, key, *, settle=True)`：前置断言 `key in ALL_BUTTONS`，一次 `button` + `_tick(PRESS_FRAMES)`，`settle` 时对该键调用一次 `wait_settled`。去掉段与连按循环。返回值语义不变。
- `mcp_servers/world_server.py::step(key: str, settle: bool = True, *, enforce_mask: bool, client_id=None)`：用 `key` 替换 `segments`；`enforce_mask`、租约、`moved` / `settled` 信封、`rejected` 同形不变。
- `mcpclient/world_tool.py`：`press(self, key: str, *, settle=True)`；`execute` 键路径发 `{"key": action.key, "settle": req.settle, "enforce_mask": True, "client_id": ...}`；`press` 的 docstring 理由保留。
- 调用方：`evals/common/world_case.py::start_world` 改成 `world.press(key, settle=True)`；`experiment/paused_window_probe.py` 的 `world.step([(direction, 1)], settle=False)` 改成 `world.step(direction, settle=False)`（实验脚本，仅这一行）。
- 不动 `settle` 形参、`ExecuteReq.settle`、`enforce_mask`。

**D9 CP2 测试。** `tests/world/`、`tests/mcp_servers/`、`tests/mcpclient/`、`tests/_harness_fixtures/` 里按新签名机械适配：`step([("a", 1)])` → `step("a")`；`press([(k, 1)])` → `press(k)`；server 测试的 `segments=[["up", 1]]` → `key="up"`；断言发往 server 的参数字典里是 `key` 而不是 `segments`。只测多键 / 连按的用例整体删除（例如 `tests/world/test_pyboy_world_timing.py` 里 `step([("a", 1), ("b", 1)], ...)` 那一例）。新增：
- (g) `PyBoyWorld.step("a")` 返回 `StepOutcome`，`settle=True` / `False` 两档；未知键名 assert 拦下；
- (h) server `step(key="up")` 的 `data.moved` / `data.settled`、掩码拒绝（`rejected`）、租约拒绝；
- (i) `WorldMcpTool.execute` 与 `press` 发往 server 的参数恰为 `key`，且无 `segments` 字段。

## 三、CP3：删 `action_limits` 配置链

**D10 删配置。** 删除 `settings/schema/loop.py::ActionLimitsConfig`、`settings/schema/app_config.py` 的 `action_limits` 字段与 import、`settings/schema/__init__.py` 与 `settings/__init__.py` 的导出、`config.json` 的 `action_limits` 段、`tests/_harness_fixtures/app_config.py::ACTION_LIMITS` 及其引用。`Section` 是 `extra="forbid"`，**用户本地覆盖配置里若还有 `action_limits` 段会在加载时报错，须随合入提醒用户删掉**。`evals/common/node_scan_audit.py` 里 `"max_segments"` 字样的文档条目：随 D6 一并核对，不再成立就删。

**D11 CP3 测试。** 配置类测试按删字段机械适配；新增 (j)：配置里出现 `action_limits` 键时加载即报错（`extra="forbid"` 的既有行为在这里的证明）。

## 四、通则（验收）
- 全量按目录跑 pytest，已知基线失败不算回归：`tests/direct/trace/test_model_identity.py` 2；设计侧 Linux 副本另有 `test_wiring` 2、`shop_quit` 2、`test_ai_seat` 记名称即可。基线数字取派工时 main 全量（890 合入后 3339 / 2 / 0 / 77），后续检查点取上一检查点合入后的全量。
- `rg "ActionSegment|\.sequence\b|Action\(sequence" pokemon_agent evals scripts tests`：除 `scripts/bridge_reply.py` 的无关 `args.sequence`、评测冻结数据、`WorldPort.step` 的 `segments` 协议外为空。
- `rg "_normalize|warn_interact_times_clamped|choose_sequence_truncated" pokemon_agent evals tests` 为空。
- CP2 后：`rg "segments" pokemon_agent/world/interface pokemon_agent/world/pyboy_world.py pokemon_agent/mcp_servers/world_server.py pokemon_agent/mcpclient/world_tool.py` 为空（world 脚本层自己的 `segments` 不在此列）；`rg "press\(\[|step\(\[" pokemon_agent evals scripts experiment tests` 为空。
- CP3 后：`rg "action_limits|ActionLimits|max_segments" pokemon_agent evals tests config.json` 仅允许出现在冻结数据与 golden 文件（golden 不改）。
- prompt 目录与 `registry.json` 无改动，hash 不变；`tests/prompt/golden/` 不得改。
- 每个改动的测试文件在偏差说明里列出并标对应 D 号。
- 共享契约单列：CP2 的 MCP tool `step` 入参形状（`segments` → `key`）；CP3 的 `config.json` / settings schema。
- **旧 trace 不可再被新模型解析**（trace 里 `action` 形状变了，P-2 不留兼容）：评测侧读历史 trace 的入口按新形读，旧 trace 报错属预期，写进 changelog 影响面。
- Windows 冒烟 A（`--situation-only`）由用户跑；B 因脚本自 754/802 起过时不跑。

# choose 单键契约（L10）intent

来源：`docs/audit/2026-11-09_module_review.md` §8、§9、总表 4；`docs/audit/fix_lines.md` L10。

## 问题
1. **审查里的前提已经不成立，但死代码还在**：总表 4 说"choose 多段输出被静默截成首键，与 `_normalize` 多段规则矛盾"。现状是：decide_action v19 prompt 只要求 `{"action":"up"}` 一个动作；`Brain.choose` 的解析（`brain/brain.py`）对按键只会生成 `Action(sequence=[ActionSegment(name, times=1)])`。模型已无法表达多段或连按，所以 `Chooser._normalize` 的三条规则（`a` 只按一次、多段链中间只能是方向键、链尾可带一个 `a`）、段数 / 次数上限校验、`plan_task` 的"取首段、times 置 1"和 `choose_sequence_truncated` 警告、`warn_interact_times_clamped` 全是走不到的代码。
2. **类型仍允许表达多段**：`Action.sequence: list[ActionSegment]`，每段带 `times`。执行层 `WorldMcpTool.execute` 只接受单键，靠一条 `assert len(sequence) == 1` 兜住——契约写在断言里，没有写在类型里。
3. **`action_limits`（`max_segments`、`max_times`）只剩一个消费者**——就是 `_normalize`。配置、装配、测试夹具都在为它服务。
4. **world 的按键协议比实际用法宽**：`WorldPort.step(segments)`、server `step(segments)`、`WorldMcpTool.press(segments)` 都接受"多段 × 连按次数"，但全仓没有任何真实调用发过多键或连按：harness 的 `execute` 恒发 `[[key, 1]]`，评测 setup 的 `press` 逐键调用 `[(key, 1)]`。协议里的多键、连按只是没人用的能力。

## 目标
- 单键是类型：`Action` 要么是一个按键、要么是一个脚本调用，无法表达多段与连按。
- 删除 `_normalize`、`plan_task` 的截断与对应警告、`action_limits` 全链。
- world 的按键协议同样收紧：`step` / `press` 只接受一个键名，不再接受段列表与连按次数。
- 不改 prompt，不改 registry.json，hash 无变化。

## 已决定（用户，2026-11-11）
- 清理范围：**连 `Action` 结构一起改成单键**（不只删死代码）。
- **world 的 `step(segments)` 协议也收紧成单键**（用户，2026-11-11；设计侧原先误以为评测 setup 需要多键，核实后撤回）。

## 检查点
- CP1：`Action` 改成单键，并让所有消费者、`Chooser`、`plan_task`、`world_tool`、评测侧与测试同步；删 `_normalize` 与截断（不能独立拆分：改类型必须与消费者同时落地）。
- CP2：world 按键协议收紧成单键（`WorldPort.step`、`PyBoyWorld.step`、server `step`、`WorldMcpTool.press` / `execute` 的调用方式及测试）。MCP tool 入参形状变化，是共享契约。
- CP3：删 `action_limits` 配置链（`ActionLimitsConfig`、`AppConfig.action_limits`、`config.json`、settings 导出、测试夹具）。共享契约，单独检查点。

## 不做
- 不改 prompt 与 registry.json；不改 `evals/dataset/` 冻结数据与其 JSON schema 快照（其中的 `sequence`、`max_times` 是冻结格式，留给数据集下次重生成时处理）。
- 不动 `step` 的 `settle` 形参与 `ExecuteReq.settle`：`experiment/paused_window_probe.py` 仍在用 `settle=False`，这一项留给下一次动 `step` 时再判断。
- 不碰 `reviewer/`、`reviewer_link/`、`direct/reviewer_tool.py`、`harness/review*.py`。
- 不改 `ActionMatcher.max_times` 等评测数据格式字段（冻结格式）；只让比较逻辑读 `Action.key`。

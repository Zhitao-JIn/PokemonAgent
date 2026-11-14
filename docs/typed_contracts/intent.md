# 类型化契约（L7）intent

补写说明（2026-11-14）：本线在主 session 缺席期间已完成并合入（901，合入 `d11a0b1`）。本文依据 `docs/audit/2026-11-09_module_review.md`、`changelog/2026-11-12.md` 的 901 记录与 main 上的代码补写，不是实施前的设计；与记录或代码不一致处，以记录和代码为准。

来源：审计总表第 13a 项（§11 C1）；`docs/audit/fix_lines.md` L7；§7、§8 关于 `ModelCall` 无类型 payload 的发现。

## 问题
1. harness 直接解析 MCP 原始 `CallToolResult`：`FromHarnessToGameToolExecuteResp.report` 是 `dict[str, Any]`，`harness/task/act/act.py::_script_result` 与 `task/perceive/detect_stall.py` 直接按键取 `structuredContent`、`data` 等。
2. trace 请求是一个带几十个可选字段的万能信封，字段含义靠调用方自觉。
3. `ModelCall` 的 payload 是无类型字典：token 数被转成字符串、起止时间是 float，类型不一致，字段漂移靠人工同步。

## 目标
- 脚本结果按能力分具名类型，MCP 外部结果在适配边界校验，异常得到具名错误。
- 模型调用账的 payload 有类型字段。
- trace 请求按账名区分成具名请求类型。

## 已决定（用户）
- 现有 trace 的落盘事件种类、位置与字段保持不变；布尔、数值在内存中用原生类型，落盘仍按原有字符串表示写出。
- 删除没有调用点的旧 trace 请求入口；`call_failed`、`summary_parse_error` 仍由模型调用渲染器产出，不改。

## 检查点
- 单个检查点（901），不能拆开独立全绿：类型与全部消费者必须同时迁移。

## 不做
- 不改 trace 的事件种类、打点位置与落盘字段（落点与结构变更须先与用户确认）；不改 prompt、registry、golden、配置与冻结数据；不碰 `reviewer/`；不为其余脚本逐个做 MCP 端到端验证。

# 类型化契约（L7）spec

补写说明（2026-11-14）：依据 901 的 changelog 记录与提交 `baf5c96` 的代码补写；条款描述的是已落地的形状。

## D1 脚本结果分能力类型
`FromHarnessToGameToolExecuteResp.report` 由裸字典改为具名类型；脚本结果按能力分类型，放在 `pokemon_agent/schemas/harness/communication/script/`。13 种脚本能力的 113 份完整结果做过类型核验；其余脚本依赖共用的场景结果契约与既有测试，没有逐个做 MCP 端到端验证。

## D2 MCP 边界校验
`mcpclient/world_tool.py` 在适配边界把 MCP 原始结果校验并转换成 D1 的类型，服务端结果异常在此处得到具名错误；harness 不再接触原始 `CallToolResult`。

## D3 模型调用账类型化
`ModelCall` 的 payload 改为类型化（`TypedDict`，`extra="forbid"`、`strict`，字段含 provider、model、ok、raw、prompt、images、起止时间、各类 token 数），brain 侧的 `brain/interface/domain/model_call.py` 同步。trace 渲染负责把标量转换成账本字段，落盘表示不变。

## D4 trace 请求按账名拆分
原万能信封拆为 `TraceActionReq`、`TraceCallReq`、`TraceDecisionReq`、`TraceLifecycleReq`、`TraceMemoryReq` 各文件下的具名请求，`TraceAppendReq` 是它们的联合（`TraceRequestVariants`）。信封名沿用 `FromHarnessToTraceToolAppend*Req`。落盘由 `direct/trace/render.py` 渲染，事件种类、位置、字段不变。

## D5 删除项
- 旧 `goals` 请求字段（无生产读写点）与旧观察形状兼容测试。
- 无调用点的直接请求入口；`call_failed`、`summary_parse_error` 仍由模型调用渲染器自动记账。

## D6 不兼容
P-2：不留旧形状的兼容回退。

## 影响面（共享契约）
`ModelCall` 载荷、`FromHarnessToGameToolExecuteResp.report`、`TraceAppendReq`。Companion 线读 trace 时按落盘字段，不按内存类型。

# 模型调用失败语义与降级留痕（intent）

## 要解决的问题

1. **超时不终止请求。** `brain/providers.py::_post` 把请求放进全局 8 线程池，`result(timeout=…)` 到点后只是不再等待，请求线程继续挂着、继续计费。网关慢吐数据时 8 个线程会被占满，后续请求排队，排队时间也计入它们自己的超时，于是健康请求接连超时。
2. **截断被当成失败。** `Brain.choose`（纯文本分支）与 `select_expansion` 遇到截断就抛 `OutputTruncated`，重试循环再用同样的参数重问；其余五个方法不检查截断，截断的输出解析不了时记成 `ParseFailure`。`Brain._ask()` 还把 provider 返回的 `truncated` 与 `reasoning_content` 丢掉了。
3. **summary 解析宽容且不留原因。** `Brain._parse_summary` 接受两种外层写法、给缺失字段补默认值、静默丢弃模型多给的 `filename`，任何失败都返回 `None`，调用账只记一句固定的“摘要输出无法解析”。
4. **静默降级没有痕迹。** 运行中有几处“不中断但改变了实际行为”的降级，现在既不报错也不记账，事后无法从 trace 看出发生过（清单见下）。

## 目标

- 单次请求到达总时限时，底层连接被关闭，不留后台线程；请求之间不因排队互相拖累。
- **截断不再是失败。** 七个调用方法都不因截断抛错，按正常输出继续解析：解析成功就用，解析失败按 `ParseFailure` 走现有重试。截断本身在 trace 上落一条 warning。带图与不带图两条路径都把 `truncated` 与 `reasoning_content` 交回调用方。`OutputTruncated` 异常类型随之删除。
- summary 只接受 prompt 约定的那一种输出形状，必填字段缺失即失败，调用账的 `error` 写明具体原因（缺哪个字段、哪步失败）。
- 新增 **warning 账**：一种“运行照常、但这里发生了降级”的 trace 记录，下列各点各落一条。

## warning 落点（待你确认）

| # | 位置 | 降级内容 |
|---|---|---|
| W1 | 七个模型调用方法 | 输出被 `max_tokens` 截断 |
| W2 | `Brain.choose` / `plan` / `decompose` | 调用方给了图，但该链路模型不是多模态，图片未发送、退化为纯文本 |
| W3 | `direct/brain_tool.py::cap_images`（plan / decompose / judge / summarize_run） | 帧数超过 `memory.scope_image_cap`，较早的帧被丢弃（记丢弃张数） |
| W4 | `Brain._load_json` | 模型输出在第一个 JSON 值之外还有内容，被忽略 |
| W5 | `direct/brain_tool.py::_thinking_after` | 出现过空输出后，本次重试强制关闭 thinking |
| W6 | `Deadline.allowed` | 剩余总时长不足，单请求时限被压到低于配置值（复用已登记但无产出方的 `budget_clamped` 账） |
| W7 | `Chooser._normalize` 与 `harness/task/plan_task` | `a` 连按被改成 1 次；多段动作被截成首键（L10 定案前的临时留痕） |
| W8 | task 层观测 | world 等待超时、`settled=False` 的一步 |

warning 账的结构提议：新增 `TraceKind.WARNING`，粗类沿用 `error`；content 为 `{code, detail}`，`code` 取上表的稳定名字（如 `output_truncated`、`images_dropped`），`detail` 为该点的结构化参数（截断时的输出 token 数、丢弃的帧数等），`meta` 与所在节点一致。trace 落点与结构按规范须经你确认后定稿。

## 范围

- `brain/providers.py`：请求发送与总时限实现。
- `brain/brain.py`：`_ask()` 返回值、截断不再抛错、`_parse_summary`、W2 / W4 的信号。
- `direct/brain_tool.py`：重试错误分类（去掉 `OutputTruncated`）、W3 / W5 / W7、把 brain 交回的降级信号转成 warning 账。
- `deadline.py`、`harness/task/plan_task`、task 层观测处：W6 / W7 / W8。
- `schemas/harness/domain/trace_kind.py`、`direct/trace/`：warning 账的类型与渲染。
- 对应单元测试（写之前按规则单独征得同意，清单在 plan 里列出）。

## 不做

- 不换 HTTP 库：总时限用“按块读取 + 截止时刻检查 + 超时关闭连接”实现，不引入新依赖。
- 不调整 `max_tokens`。
- 不动 verify 链（死代码，归 L5 删除）、`ModelCall` 字段形状（归 L7）、`render_history`（归 L5）。
- 不改任何 prompt 版本。
- W7 只留痕，不改 `_normalize` / 截首键本身的行为（归 L10）。

# 模型调用失败语义与降级留痕（spec）

依据：`docs/call_failure/intent.md`（已确认）。三个检查点：CP1 provider 总时限，CP2 brain 截断与解析，CP3 warning 账。

## 1. provider 总时限（CP1）

### 1.1 发送
- 删除 `brain/providers.py` 的 `_POST_POOL` 与 `ThreadPoolExecutor` 导入；`_post` 在调用线程内同步完成。
- 时限口径不变：`socket_timeout = self._timeout if timeout_s is None else timeout_s`；`total_timeout = self._timeout + 15 if timeout_s is None else timeout_s`。
- 读取方式：`urllib.request.urlopen(req, timeout=socket_timeout)` 打开后，以 `response.read1(65536)` 循环读块；每次读块前检查 `time.monotonic()` 是否超过 `开始时刻 + total_timeout`，超过即退出 `with` 块（关闭连接）并抛 `ToolTimeout`，消息写明总时限秒数。读完后 `json.loads` 拼接结果。
- 最坏总耗时为 `total_timeout + socket_timeout`（最后一次 `read1` 阻塞到 socket 超时）；在 `_post` 函数文档写明。
- HTTP 错误分类（4xx→`ProviderRejected`、429 与 5xx 与网络层→`ToolTimeout`）不变。响应体不是合法 JSON 时抛 `ToolTimeout`（现状会以 `JSONDecodeError` 漏出）。

### 1.2 实际时限回报
- `brain/schemas/completion.py::LlmCompleteResp` 与 `brain/schemas/vision.py::VisionDescribeResp` 新增必填字段 `timeout_s: float`（`gt=0`），值为本次请求实际使用的 `socket_timeout`。
- `VisionDescribeResp` 新增必填字段 `reasoning_content: str`，`describe()` 按 `complete()` 同样的规则从响应里取（thinking 关闭时为空串）。
- `ExecutorBridgeProvider.complete` / `describe` 填自己的 `self._timeout_s`。
- 新字段不给默认值（铁律 7）；所有构造点与测试替身同步补齐。

## 2. brain 截断与解析（CP2）

### 2.1 统一问答
- `Brain._ask(provider, prompt, images)` 返回一个模块私有的冻结 dataclass `_Answer`：`text`、`input_tokens`、`output_tokens`、`cached_tokens`、`reasoning_tokens`、`reasoning_content`、`truncated`、`timeout_s`。两条分支都从 provider 响应完整搬运，不丢字段。
- `choose` 改用 `_ask`（`images` 传实际要发的图，即 `with_vision` 判定之后的 `sent_images`），删除它自己的分支实现。`select_expansion`、`plan`、`decompose`、`judge`、`verify`、`summarize` 同样只走 `_ask`。

### 2.2 截断不再是失败
- 删除 `OutputTruncated`：`brain/errors.py` 的类、`brain/__init__.py` 的导出与文档、`brain/brain.py` 两处抛出与捕获、`direct/brain_tool.py::_PARSE_ERROR_KINDS` 中的成员、`evals/brain_choose/solver.py` 与 `evals/choose_node/__main__.py` 错误名集合中的成员、各处 docstring 里的提及。
- 截断的输出照常解析。解析成功即返回结果；解析失败按现有 `ParseFailure` 处理。

### 2.3 调用账新增键
每个方法成功与解析失败两条账（传输失败的账不变）统一写入：
- `timeout_s`：`str(answer.timeout_s)`。
- `reasoning_content`：非空时写入（现状只有 choose 纯文本分支写）。
- 降级标记，统一前缀 `warn_`，值为字符串化的结构化参数：

| 键 | 条件 | 值 |
|---|---|---|
| `warn_output_truncated` | `answer.truncated` | `str(output_tokens)` |
| `warn_images_not_sent` | `choose` / `plan` / `decompose` 收到非空 `images` 但 provider 非多模态 | `str(len(images))` |
| `warn_json_extra_ignored` | 解析时 JSON 值之外存在非空白内容 | 被忽略的非空白字符数 |
| `warn_summary_extra_fields` | summary 输出含协议外字段（见 2.5） | 逗号连接的字段名，按字母序 |

### 2.4 `_load_json`
- 签名改为 `_load_json(text) -> tuple[object, int]`，第二项为第一个 JSON 值之前与之后的非空白字符数之和（围栏剥除后计）。值内语法错误仍抛 `json.JSONDecodeError`。
- 所有调用点（`_parse`、`_parse_plan`、`_parse_decomposition`、`_parse_verdict`、`_parse_verify`、`_parse_summary`、`select_expansion`）把该数交回所在方法，由方法按 2.3 写 `warn_json_extra_ignored`。

### 2.5 `_parse_summary` 严格解析
- 签名改为 `_parse_summary(text) -> tuple[EpisodeSummary, int, list[str]]`（结果、JSON 外多余字符数、协议外字段名），失败抛 `ParseFailure(text, 原因)`；删除未使用的 `grounding_texts`、`termination` 参数及调用处实参。
- 接受的形状只有一种：顶层即摘要对象。字段与类型按 prompt 协议：`summary`、`reason`、`quality_rationale`、`markdown` 为字符串；`reusable_patterns`、`critical_decisions`、`failure_points`、`applicable_scenes`、`tags` 为字符串数组；`quality_score` 为数（`bool` 不算）；`index` 为对象，沿用 `_valid_summary_index` 校验。以上 11 个字段全部必填。
- 失败原因逐类写明：`不是合法 JSON：<异常消息>`、`顶层不是对象`、`缺少字段：<名>`、`字段类型错误：<名> 应为 <类型>`、`index 不合规`、`EpisodeSummary 校验失败：<第一条错误>`。
- 协议外字段（含原先静默丢弃的 `filename`）不导致失败：忽略并经 2.3 记 `warn_summary_extra_fields`。
- `summarize` 解析失败时调用账 `error_kind="ParseFailure"`、`error` 为上述原因。

## 3. warning 账（CP3）

### 3.1 类型
- `schemas/harness/domain/trace_kind.py` 新增 `TraceKind.WARNING = "warning"`。
- 粗类为 `EventType.ERROR`（满足 `render_request` 后置条件：连带产出的账只许是 error 粗类）。
- content（`direct/trace/content.py` 新增 `WarningContent`，在 `parse.CONTENT_MODELS` 登记）：`link: str`（来源链路或节点名）、`code: str`、`detail: str`。标量一律字符串。

### 3.2 code 词表
| code | 来源 |
|---|---|
| `output_truncated` | 调用账 `warn_output_truncated` |
| `images_not_sent` | 调用账 `warn_images_not_sent` |
| `json_extra_ignored` | 调用账 `warn_json_extra_ignored` |
| `summary_extra_fields` | 调用账 `warn_summary_extra_fields` |
| `images_capped` | 调用账 `warn_images_capped`（见 3.3） |
| `thinking_forced_off` | 调用账 `warn_thinking_forced_off`（见 3.3） |
| `request_timeout_clamped` | 调用账 `warn_request_timeout_clamped`（见 3.3） |
| `interact_times_clamped` | 调用账 `warn_interact_times_clamped`（见 3.3） |
| `choose_sequence_truncated` | harness 直接记账（见 3.4） |
| `observation_unsettled` | harness 直接记账（见 3.4） |

### 3.3 由调用账产生的 warning
- `direct/trace/render.py::model_call`：对每条调用账，在调用账（与现有的错误账）之后，按键名字母序为 payload 中每个 `warn_<code>` 键补一条 `Rendered(EventType.ERROR, TraceKind.WARNING, {"link": link, "code": <code>, "detail": <值>})`。调用账本身的 payload 原样保留这些键。
- `direct/brain_tool.py` 负责写入下列键（在 `_attempt_loop` 收编之后、返回之前，盖到对应的账上）：
  - `warn_images_capped`：`Planner` / `Decomposer` / `Judger`（无 act 记忆分支）/ `RunSummarizer` 中 `cap_images` 丢掉的帧数大于 0 时，盖到本次调用的全部账上，值为丢弃张数。`cap_images` 改为返回 `(保留的帧, 丢弃张数)`。
  - `warn_thinking_forced_off`：`_thinking_after` 返回 `False` 的那次尝试的账，值为 `"true"`。
  - `warn_request_timeout_clamped`：`_stamp_calls` 在有 `policy` 时，若账上的 `timeout_s` 小于 `policy.request_timeout_s`，写入实际值（`str`）。
  - `warn_interact_times_clamped`：`Chooser._normalize` 把 `a` 的 `times` 改成 1 时，盖到最后一条账上，值为原 `times`。`_normalize` 改为返回 `(动作, 原 times 或 None)`。
- `Deadline` 与 `BudgetProvider` 不改；W6 的信号来自 provider 回报的 `timeout_s`。

### 3.4 harness 直接记账
- `FromHarnessToTraceToolAppendReq` 新增 `warning_code: str | None = None`、`warning_detail: str | None = None`。
- `direct/trace/render.py` 新增渲染函数 `warning(req)`：断言两字段非空，`link` 取 `req.meta["source"]`，产出一条 `TraceKind.WARNING`；在 `_RENDERERS` 登记。
- `harness/task/plan_task`：截首键时若原动作段数大于 1，或首段 `times` 大于 1，追加一条 warning，`code="choose_sequence_truncated"`，`detail` 为 `"segments=<原段数> times=<原首段次数>"`。行为本身不变。
- `harness/task/act/act.py::_script_result`：`last_observations` 中 `settled` 为 `False` 的观测，追加一条 warning，`code="observation_unsettled"`，`detail` 为这些观测的 `step` 逗号连接。按键动作的 settled 现在拿不到（world server 未回报），归 L4。

## 4. 不变量与验收
- 全仓 `grep -rn "OutputTruncated\|_POST_POOL\|ThreadPoolExecutor" pokemon_agent evals tests` 为空。
- `render_request` 的后置条件不改即成立。
- 新增与修改的测试按 plan 的允许清单；全量 pytest 与 ruff 通过。

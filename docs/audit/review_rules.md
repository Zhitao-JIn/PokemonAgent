# 代码审查规则（由 2026-11-09 全项目审查归纳）

来源：`docs/audit/2026-11-09_module_review.md` 里反复出现的问题类型。每条给出判据和可执行的检查方法；与 AGENTS.md 铁律重叠的，这里只补“怎么查”。

## A. 正确性

**A1 持久化身份在存储根内唯一。** 写进共享存储的记录，主键与判重键必须在整个存储根内唯一；不得由配置常量（如 `run.run_id`）单独派生，判重键要用完整层级路径。
- 查：找所有 id 生成处（`f"{...}-ep"`、`-task`、`uuid`）和 `existing` / 判重逻辑，问“同一配置跑两次会怎样”。

**A2 账本不参与控制。** trace / 日志只供人、评测、复核读；生产控制逻辑（计数、判定素材、结算）不得读回 trace。运行期需要的量由 State 携带或在调用处直接传递。
- 查：`grep -rn "read_events("`，排除 reviewer / evals / scripts 后应为零。

**A3 超时即终止。** 对外调用超时后，底层请求必须被真正取消；不留孤儿线程、协程、子进程或租约。持有排他资源的一方崩溃后，资源要能自动回收。
- 查：`ThreadPoolExecutor`、`run_coroutine_threadsafe(...).result(timeout=...)`、`Popen`、租约 / 锁的获取与释放路径。

**A4 接受的参数必须生效。** 公开签名里出现的参数要么被使用，要么删掉；契约说会做的事（如 `settle=True` 会等待），实现必须做。
- 查：AST 扫描“参数在函数体内从未出现”（Protocol 桩与回调签名除外）。

**A5 不静默改写、不静默丢弃。** 对模型输出、外部返回、持久化记录的截断、改写、跳过，要么报错，要么留痕并计数。宽容解析（多种写法都收、缺字段给默认值）视为静默改写。
- 查：`[0]` 取首个、`times=1` 这类覆写、`except ...: continue`、`except Exception: return None`、`.get(k, default)` 读模型输出。

**A6 重试只针对可能改变结果的失败。** 确定性失败（输出截断、4xx、参数非法）不得用同样参数重试。
- 查：重试循环的错误分类表，逐类问“同参数再来一次会不同吗”。

## B. 单一来源

**B1 一条规则只在一处实现。** 掩码、等待稳定、按键语义、脚本签名、观测形状、调用账等，同一判据只能有一份实现；其余地方调用它或由它生成。
- 查：同名或同义函数在两个包里出现；客户端复算服务端已算的结果；手写的“镜像”定义。

**B2 配置只有一个来源。** 除密钥外，运行参数只从 settings 读；禁止 `os.environ` / `getenv` 读配置；禁止生产路径上的参数默认值、`x or y` 回退、`None` 回落到随包或启动目录默认。
- 查：`grep -rn "os.environ\|getenv\|env_str("`；构造函数和工厂里带默认值的配置型参数；` or self.`、` or judge` 这类回退。

**B3 评测专用逻辑不进生产路径。** 评测隔离、冻结、桥接、评分参数放在 evals 或独立入口，生产模块不读评测环境变量、不带评测分支。
- 查：生产包里出现 `eval`、`EVAL`、`freeze`、`bridge`、`executor` 字样。

## C. 契约与数据

**C1 跨层传类型，适配层负责解包。** 外部系统的原始结构（MCP `CallToolResult`、HTTP JSON）只在 tool 层内出现并就地转成类型化模型；harness、prompt 不解析外部原始 dict。
- 查：harness / prompt 里的 `structuredContent`、`.get("data")`、`dict[str, Any]` 返回值。

**C2 不兼容旧数据（铁律 7 的检查法）。**
- 查：`extra="allow"`；`model_fields_set` 判新旧；`serialize_incremental`；`default=""` / `default_factory` 用在本应必填的字段；别名表；注释含“旧数据 / 旧格式 / 旧账 / 旧快照 / 墓碑 / Obsolete”。

**C3 零调用即删除。** 零调用方的类、函数、参数、字段、信封、配置键、渲染器、桩文件直接删，不留墓碑。
- 查：每个公开名字 `grep -rlw`；渲染表 / 注册表里只有登记没有产出方的项。

**C4 依据过期即复审。** 规则、阈值、改写逻辑的注释理由引用了已删除的能力（视觉感知、verify、checkpoint 恢复、进程内模式），这条逻辑本身要重新论证。
- 查：注释里的“视觉 / 感知失败 / verify / 恢复 / 检查点 / 进程内 / 火山方舟”等字样。

## D. 模型输入

**D1 模型可见文字只在 prompt 模块。** 任何最终进入 prompt 的文字（含写进记忆、再被渲染进 prompt 的 summary / reason / headline）都由 prompt 模块的 md 提供措辞；其他模块只交结构化字段。
- 查：harness / direct / memory 里给 `summary`、`reason`、`headline`、`judge_reason` 赋中文字面量或 f-string。

**D2 模型输入不含内部标识与异常原文。** trace uuid、进程内序号、时间戳、Python 异常消息不进 prompt。
- 查：prompt 标签里的 `trace=`、`seq=`、`time=`；`str(exc)` / `{exc}` 流向 reason 字段。

## E. 代价

**E1 热路径代价不随历史增长。** 每步执行的路径不得全量扫描或全量重写随运行累积的数据（trace 目录、记忆索引）。
- 查：每步调用链上的 `glob`、全量 `read_text`、`_save_index` 类全量重写。

**E2 每步只做必要的重活。** 一次按键 / 一次模型调用内，昂贵操作（截图编码、源文件哈希、建立网络会话）不重复做。
- 查：同一请求内多次 `perceive_task()`、每次调用新建会话、每次渲染重算 hash。

**E3 大对象只存一份。** 截图等大对象在记忆里存一次，账本与其他记录用引用。
- 查：trace / ModelCall payload 里的 base64 data URI。

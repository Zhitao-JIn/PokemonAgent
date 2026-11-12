# spec —— 707：执行方桥（让执行方会话担任 harness 的模型）

> 历史设计：ExecutorBridge、其选型入口、环境变量与桥脚本已在 L6 CP4（899）删除，下文不再描述当前可用能力。

> 目的：长期任务一需要一个比较强的模型在**真实 harness** 里探索，而我们没有可用的强模型 API，只有执行方会话。桥让 harness 把每次模型调用交给执行方，执行方亲自作答。**实时，不重放。**
> 关联：`docs/eval/long_tasks/intent.md` 第三版；`docs/eval/long_dataset/spec.md`（`export_memory_to`、`initial_memory`）；`docs/eval/run_budget/spec.md`（预算）。

## 一、结构

| 部件 | 说明 |
|---|---|
| **ExecutorBridgeProvider** | 一个 brain provider，`PROVIDER_NAME="executor"`，由型号名前缀 `executor` 选用（在 `pokemon_agent/brain/providers.py` 的 `provider_for()` 选型表里登记，位置与现有 qwen、deepseek 等一致）；实现与其他 provider 相同的 `complete(LlmCompleteReq)` 与多模态的 `describe(...)`；`multimodal=True` |
| **桥目录** | 环境变量 `EXECUTOR_BRIDGE_DIR` 指定（缺则报错，不默认）；`requests/<序号>-<角色>.json`（请求）、`images/<序号>-<i>.png`（请求带图时）、`responses/<序号>.json`（执行方的回复）、`log.jsonl`（每次往返的序号、角色、起止时间、字节数） |
| **请求文件** | 提示词原文、请求类型（complete 或 describe）、角色（choose、plan、decompose、judge、summarize、reflect、verify 等，由 provider 从调用点推出，推不出就写 `unknown`）、`thinking` 开关、图片文件名列表、期望的输出格式说明（调用点已经在 prompt 里写了，不另造）、序号与时间 |
| **回复文件** | `{"text": "…"}`（原样返回给调用点作为模型输出；调用点自己解析 JSON 或工具调用并负责重试与错误归类） |
| **两个命令**（`scripts/bridge_next.py`、`scripts/bridge_reply.py`） | `bridge_next`：阻塞到出现下一条未答的请求，把它按可读形式打印（角色、提示词原文、图片的绝对路径、序号），并在没有新请求且 harness 进程已结束时退出并报告；`bridge_reply <序号> --file <路径>` 或 `--text`：写回复文件（原子写：先写临时文件再重命名）。目的是让执行方每条请求只要两次工具调用 |
| **超时** | provider **忽略**调用点传来的 `timeout_s`（它是为远程 API 设的，几十秒），改用自己的 `EXECUTOR_BRIDGE_TIMEOUT_S`（默认 3600）；超时抛调用点已有的超时错误类型，让现有重试与失败归类照常工作 |
| **用量** | token 用量全部报 0；`cost_guard` 不适用（没有 API 花费）；日志里记往返条数与墙钟 |

## 二、运行规程（执行方玩任务一）

1. 执行方在**专用 worktree** 里工作（不入库的运行配置：四个角色型号都写 `executor-bridge`，`export_memory_dir` 指向 `experiment/long_seed/attempt_<n>/`，桥目录指向 `experiment/long_seed/bridge_<n>/`，`ignore_initial_memory` 关）。
2. 后台启动评测（`inspect eval ... -T version=<长期新版本> -T samples=<任务一>`，日志目录单独），随即进入循环：`bridge_next` → 读请求 → 作答 → `bridge_reply`，直到 `bridge_next` 报告 harness 已结束。
3. 作答规则：回复**严格按调用点要求的格式**（JSON、工具调用等，调用点会校验，格式错误会重试并记账）；**不读仓库里的路线、oracle、数据集说明**（`experiment/`、`docs/eval/`、`revision.json`），只依据请求里的画面与提示词；摘要类请求（task、episode、run 级）按请求里给的格式、长度与证据规则认真写。
4. 一次尝试结束后，执行方汇报：判据结果、往返条数、墙钟、导出的记忆目录路径；**不选择、不重来**，由设计侧与用户决定是否冻结。

## 三、决定

| 编号 | 决定 |
|---|---|
| D1 | 桥是**真实 harness 的一个 provider**，不改 harness、memory、trace 的任何代码；唯一的生产代码改动是 `providers.py` 里新增一个类与选型表的一项 |
| D2 | 桥不写入也不读取任何游戏或记忆文件；只做请求与回复的文件交换，所有记忆由系统自己的流水线写 |
| D3 | 测试全部合成：用一个假的"执行方"线程在桥目录里读请求写回复，覆盖 complete 与 describe（含图片）、序号顺序、超时、`unknown` 角色、回复缺失或乱序、原子写；不起 harness、不起模拟器 |
| D4 | 允许范围：`pokemon_agent/brain/providers.py`（新增类与选型表一项）、`pokemon_agent/brain/build_llm_providers.py`（若选型需要）、新增 `scripts/bridge_next.py`、`scripts/bridge_reply.py`、新增测试、`CHANGELOG.md`。不改 `docs/`、数据集、评分规则 |
| D5 | 验收：先取全量基线（预期 `tests=2954`，以实测为准，`failures=0`、`errors=0`、`skipped=72`）；最终同口径；守卫四条 `[ OK ]`；ruff 三项；两种 `git diff --stat` 逐行一致；`CHANGELOG.md` 顶部新增 707 条目 |

## 四、已知风险

- **执行方的负担**：任务一的真实探索大约要 150 到 250 次选动作请求，加上 plan、decompose、judge 与各级摘要的二三十次，总共约 200 到 300 次往返，每次两个工具调用，约几百个工具调用、数小时；每次选动作的提示词含画面与记忆，较长，**一个会话需要多次压缩上下文**。用 `bridge_next` 只打印必要内容、图片按路径让执行方按需读取来减轻。
- **执行方不是被测系统**：种子里的记忆反映的是"执行方水平的探索与摘要"，这是我们有意取的"高质量"，要在 `revision.json` 里明写，不得与流水线种子混用。
- **时间线不可恢复**：不做中途恢复，一次尝试中途断了就整个作废；运行规程里要求执行方每约 50 次往返在桥目录的 `log.jsonl` 里自然留下痕迹，便于诊断。

# spec —— Reviewer 对话主干（第一期）

> 流程位置：intent.md → **spec.md** → plan.md → 落码
> 版本：v1（2026-10-27）
> 依据：`docs/reviewer_persona/intent.md`（已确认，第一期范围见其第十节）；`docs/reviewer/spec.md`（reviewer 总规范）
> 基线：main `e7155c3`

## 一、范围

第一期只做三件事：**直接通过规划**、**和复核席讨论**、**发送你们的共识**。其余（推翻/插话的自然语言入口、二次确认、人格口吻、术语换装、开场情况说明）一律后续期。

## 二、已核实的事实（读代码得出，未跑探针）

沙箱里没有项目 `.venv`（无 pydantic），未能跑探针；执行方起点用 worktree 内真实环境复核以下断言，不符即停下汇报。

| 编号 | 事实 | 位置 |
|---|---|---|
| F1 | 讨论只传最新一句：`Hub.discuss` 清掉暂存提案后调 `_discuss_handler(seq, text)`；`ReviewerApp._discuss` 取消在跑的 AI 任务，再 `_run_ai(ask, text)`。AI 席每次是全新 agent，没有此前几轮的记忆 | `reviewer/hub/hub.py` `discuss`；`reviewer/app.py` `_discuss`、`_run_ai` |
| F2 | AI 席的插话答复 `_AiInjectAnswer.text` 要求非空（`min_length=1`），`system.md` 要求无需修改时写「按当前方案继续」 | `reviewer/seats/ai/seat.py`；`seats/ai/prompts/system.md` |
| F3 | harness 的重问回路：回话 `reply` 为空 → 规划原样接受；非空 → 带着它让规划重做。因此 F2 使「无异议」也会白白触发一次重做 | `harness/review_loop.py` `review` 节点 |
| F4 | 倒计时：`_run_ai` 在 `stage_proposal`、`show_proposal` 后 `sleep(countdown_s)`，到点 `hub.propose`（`by="agent"`）；`hub.accept_proposal` 记 `by="human"`；`ai_countdown_s` 默认 30 | `reviewer/app.py`；`settings/default.json` |
| F5 | 命令层按裸名解析（`say`/`overturn`/`ask-ai` 取整段正文，其余 `shlex`），`ok` 无参；`Commands(hub)` 只依赖 `CommandHub` 端口 | `reviewer/hub/commands.py`、`hub/ports.py` |
| F6 | 终端输出点：`HumanSeat.show_ask / show_proposal / prompt / activity / show_result`；`ask_text`、`_proposal_controls`、`_CONTROL_HELP` 里列着全部命令名 | `reviewer/seats/human.py`、`hub/context.py`、`hub/commands.py` |
| F7 | 设置段 `review.*` 的字段全部必填无默认，值写在 `default.json`；新增字段须两处同改 | `settings/schema/review.py`、`settings/default.json` |
| F8 | reviewer 包边界测试：除 `__main__.py` 外只许 import `pokemon_agent.schemas.*` 与本包 | `tests/reviewer/test_reviewer_boundaries.py` |
| F9 | 现有终端测试用裸命令输入（`ok`、`ctx` 等），第一期后它们须改为 `/ok`、`/ctx` | `tests/reviewer/test_commands.py`、`test_human_app.py`、`tests/_doubles/reviewer_link.py` |

## 三、决定表

| 编号 | 决定 | 取舍 |
|---|---|---|
| D1 | **命令分流**：去掉首尾空白后，行首为 `/` 的行去掉 `/` 交给现有 `Commands` 语法；非空且不以 `/` 开头的行进入自由文本通道；裸命令名不再被识别为命令 | 一条规则分流，不拆行；代价是旧习惯的裸 `ok` 变成自由文本（由翻译器当「通过」处理，基本不吃亏） |
| D2 | **翻译器意图只有三种**：`pass`（通过）、`send`（发送）、`discuss`（讨论）；`推翻`/`插话`第一期只有 `/overturn`、`/say`。拿不准时翻译器必须选 `discuss`，没有「听不懂」 | 先做核心；推翻的二次确认状态机留给后续期 |
| D3 | **阶段由 hub 推出，不另存**：`Hub.stage(seq)` 返回 `thinking`（无暂存意见、无讨论）/ `window`（有暂存意见、无讨论）/ `drafting`（有讨论、暂无暂存意见，即复核席正在更新共识稿）/ `discussing`（有讨论、有暂存意见）；旧编号或无问返回 `None` | 阶段只由 `_proposal` 与讨论记录是否非空推出 |
| D4 | **意图到命令的映射与阶段约束**（代码强制，不信任模型）：`pass` → `ok` 路径，任何阶段可用，复核席任务随问了结被现有 `finally` 取消；`send` → `accept_proposal`，仅 `window`/`discussing` 可用；`thinking` 阶段的 `send` 视同 `pass`（此时「同意」指规划本身）；`drafting` 阶段的 `send` 不提交，系统行提示「她还在想」；`discuss` → 讨论路径 | 同意的对象由阶段决定，对应 intent 原则 14 |
| D5 | **讨论记录**：新增 `DiscussionTurn(speaker: Literal["human","reviewer"], text: str)`。`Hub` 持有当前问的记录，`open_ask` 与 `_finish` 时清空；`Hub.discuss` 追加人的一句；复核席每次产出意见后经 `Hub.add_reviewer_turn(seq, text)` 追加其 `voice`。`AiReviewer.run_turn` 的第二参数由 `human_note: str` 改为 `discussion: Sequence[DiscussionTurn] = ()`，记录整段渲染进该轮 instructions | 复核席每轮带完整讨论记录，解 F1 |
| D6 | **共识稿 = 每轮更新的提案正文**：不加「总结」调用。讨论中每轮的 `ReviewProposal.answer` 就是吸收了人的意见后的最新正文；`send` 提交的就是它 | 少一次模型调用；正文由同一次调用先于 `voice` 生成 |
| D7 | **`ReviewProposal.voice: str = ""`**：只给终端的口语化回应（第一人称、一两句，回答人的问题或说明自己的意见），提交时丢弃，不进回话、不进 trace。AI 席的提交工具把 `voice` 排在 `verdict`/`note`/`text` 之后、且非空；第一期 prompt 只要求口语、不要求人格 | 讨论需要一个会话通道；人格留给后续期 |
| D8 | **无异议**：AI 席的插话答复 `text` 允许为空（去空白后空串），`system.md` 改为「认为规划无需修改时 text 留空，并在 voice 里说明」；hub 照常提交 `InjectAnswer(text="")`，harness 原样接受规划 | 解 F2/F3 |
| D9 | **倒计时只管第一次意见**：`ReviewerApp._run_ai` 在 `stage_proposal` 后，若该问已有讨论记录，则只展示、不 `sleep`、不 `propose`；该问了结前不再自动采用任何东西。无终端的纯 AI 模式不受影响（仍立即 `propose`） | intent 第三节 |
| D10 | **翻译器端口**：`reviewer/ports.py` 增 `IntentTranslator` 协议：`async translate(line: str, *, kind: Literal["inject","audit"], stage: str, opinion: str | None) -> Literal["pass","send","discuss"] | None`；`opinion` 取值：插话问 `"keep"`（无异议）/`"revise"`（有修改意见）/`None`（暂无意见），审问问 `"accept"`/`"overturn"`/`None`；失败、超时、解析耗尽返回 `None` | 协议放本包，实现放 `seats/ai/`；翻译器看不到快照，只看一句话与阶段，便宜 |
| D11 | **翻译器实现**：`seats/ai/translator.py`，同样用 Pydantic AI + `review.agent_model`/`agent_base_url`，无工具，`output_type` 为三值字面量，关闭思考，总时限取新增设置 `review.translator_timeout_s`；指令放 `seats/ai/prompts/intent.md`（自管，不进 `prompt/` 模块）。指令把输入当待分类文本，写清三种意图、四个阶段下「同意」类的话怎么判、拿不准判 `discuss` | 沿用既有选型，不新增厂商 |
| D12 | **设置**：`review.translator_timeout_s`（float，>0），`default.json` 写 15；翻译器在 `mode` 为 `ai`/`both` 且 AI 席已装配时构造，`human` 模式或无 key 时不构造 | F7；无翻译器时自由文本返回系统行提示 |
| D13 | **自由文本通道**：`Commands.execute` 增加对自由文本的处理（或新增 `Commands.converse`，由 `execute` 分流），依赖可选的 `IntentTranslator`：取 `hub.stage(seq)`、被审问的 `kind` 与暂存意见的方向，调翻译器，按 D4 映射；翻译失败/无翻译器返回「没听清，请说得明确些，或用 / 开头的命令」 | 命令层仍是类型化调用的唯一出口 |
| D14 | **终端输出（朴素版）**：每行输出带行首标签 `[系统]` / `[臭橡皮]`；`show_proposal` 把 `voice` 以 `[臭橡皮] …` 播出，首次意见另起一行 `[系统] 倒计时 N 秒，归零自动采用`；讨论中的意见只播 `voice`，另起 `[系统] 等你表态`；`ask_text`、`_proposal_controls`、`prompt` 里不再列命令名（只保留 `/help` 一处指引）；提示符改为 `[系统] 第 N 问（插话/审问）· 等你回话`；你的输入行不回显（终端本身已显示）。`voice` 为空时退回播正文 | 人格口吻后续期；第一期只立标签和去清单 |
| D15 | **回显（朴素版）**：自由文本被执行后追加一行 `[系统] 理解为：通过` / `采用意见` / `继续讨论`；`send` 与 `pass` 在回显的同时已提交 | 第一期已知偏离 intent 的「不露选项名」，后续期换掉 |
| D16 | **不改的**：`InjectAnswer`/`AuditAnswer`/`Ask`/`Settle`、harness 的 `Reviewer` 端口与 `review_loop`、线上信封（`ReviewRequest`/`Settle` 经 WS 的形状）、trace 事件；`voice` 与讨论记录不过线 | 契约零变化 |

## 四、改动文件清单（允许范围）

- `pokemon_agent/schemas/reviewer/interaction.py`：`DiscussionTurn`、`ReviewProposal.voice`
- `pokemon_agent/schemas/reviewer/__init__.py`：按现有导出方式补导出（如需）
- `pokemon_agent/reviewer/ports.py`：`AiReviewer.run_turn` 签名、`IntentTranslator`
- `pokemon_agent/reviewer/hub/hub.py`、`hub/ports.py`：讨论记录、`stage`、`add_reviewer_turn`、`discussed`
- `pokemon_agent/reviewer/hub/commands.py`：`/` 分流、自由文本通道
- `pokemon_agent/reviewer/hub/context.py`：`ask_text` 去命令清单
- `pokemon_agent/reviewer/app.py`：讨论后不倒计时、把 `voice` 与讨论记录接入
- `pokemon_agent/reviewer/seats/human.py`：标签、`show_proposal`、`prompt`、`activity`
- `pokemon_agent/reviewer/seats/ai/seat.py`、`prompts/system.md`：讨论记录入 instructions、`voice`、无异议
- `pokemon_agent/reviewer/seats/ai/translator.py`、`prompts/intent.md`、`__init__.py`：新增
- `pokemon_agent/reviewer/__main__.py`：装配翻译器
- `pokemon_agent/settings/schema/review.py`、`settings/default.json`：`translator_timeout_s`
- `tests/reviewer/**`、`tests/_doubles/reviewer.py`、`tests/_doubles/reviewer_link.py`：改写与新增
- `CHANGELOG.md`、`docs/reviewer/*.md`（措辞同步，见检查点 3）

禁止触碰：`pokemon_agent/harness/**`、`pokemon_agent/brain/**`、`pokemon_agent/schemas/harness/**`、`pokemon_agent/reviewer/link/**` 的线上形状、`AGENTS.md`、`CLAUDE.md`。

## 五、测试清单（读起来像用法示范；FakeLLM / 脚本化替身，不调用真实模型）

- 阶段：`Hub.stage` 在四个状态下的返回值；了结后为 `None`。
- 映射：对每个 (阶段, 意图) 组合断言命中的 hub 调用：`thinking`+`send` 提交 `ok`；`window`+`send` 采纳暂存意见（`by="human"`）；`drafting`+`send` 不提交；任何阶段 `pass` 提交认账/空插话；`discuss` 追加记录且不提交。
- 讨论记录：连续两轮讨论后，第二轮传给 `run_turn` 的记录含第一轮的人话与复核席的 `voice`；问了结后清空，下一问为空。
- 倒计时：窗口内走完倒计时仍自动采用；已有讨论的问，倒计时不触发，`propose` 不被调用。
- 无异议：AI 席脚本化返回空 `text` 的插话答复，提交的 `InjectAnswer.text == ""`；harness 侧用现有 `review_loop` 夹具断言空回话即结束。
- `/` 分流：`/ok` 等价于原 `ok`；裸 `ok` 走自由文本；`/say 原文` 保留引号与内部空格；空行提示；翻译器缺席时的系统行提示。
- 翻译器：脚本化模型返回非法值/超时 → `None`；提示词渲染里含阶段与意见方向（不测措辞全文）。
- 终端：输出行首标签；`ask_text`/`_proposal_controls`/`prompt` 输出里不含 `accept-ai`、`ask-ai`、`overturn`、`say`、`ok` 这几个词（`/help` 的输出除外）；`voice` 为空时退回正文。
- 边界与契约：`test_reviewer_boundaries` 仍通过；`ReviewProposal.voice` 不出现在提交给 harness 的 `Settle.response` 里；线上信封往返测试不变。
- 破坏验证（对新增的承重逻辑各做一次）：临时让 `send` 在 `thinking` 阶段也走 `accept_proposal`、让讨论后仍倒计时、让 `run_turn` 不传讨论记录，指定用例必须失败，还原后 `git diff` 生产目录只剩预期改动。

## 六、验证方式

- 默认全量 pytest + `ruff check` + `ruff format --check`（每个检查点前都要全绿，沿用 worktree 内主仓库 `.venv` 解释器）。
- 真实模型：**执行方一律不得调用**。第一期做完后由用户在本机跑一次真机（检查点 3 之后，设计侧另给步骤）：`review.mode` 设 `both`，起 reviewer 进程与一个短目标 run，走一遍「窗口内同意」「意见没出来时同意」「讨论两轮后同意」三条路径；费用与授权由用户当时确认。

## 七、停止条件（执行方遇到就停下汇报，不要重试或绕过）

1. 起点不是全绿，或 HEAD/关键哈希与交接消息不符。
2. 事实 F1–F9 任一在 worktree 里与代码不符。
3. 需要改禁止触碰的文件，或要改 `InjectAnswer`/`AuditAnswer`/线上信封才能继续。
4. `voice`、讨论记录或意图标签需要进 trace/回话才能实现。
5. 需要新增依赖，或需要调用任何真实模型。
6. 需要执行被禁止的 git 命令才能继续。
7. 改动出现整文件行尾翻转的迹象（`git diff --stat` 增删行数远超预期）。

## 八、非目标

推翻/插话的自然语言入口与二次确认；臭橡皮口吻、术语换装、幕后词检查；开场情况说明；回显不露选项名；文案模块集中化；自然语言查询；网页前端；改动 harness 的重问回路。

## 九、已知观察（记录，不钉成预期，由设计侧与用户裁决）

- O1：`Hub.submit` 的 `by` 只接受 `human`/`agent`；本期 `send` 沿用 `accept_proposal` 记 `human`，讨论后同意提交的共识稿同样记 `human`（人同意的），符合「提交权在人」。
- O2：现有 `_forced_submit`（查询额度耗尽后强制提交）也要产出 `voice`，输出类型一并改。
- O3：`ask_text` 现在仍打印整份表单与 `context_text` 目录；第一期不动其内容，只去掉命令清单。

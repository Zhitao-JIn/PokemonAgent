# spec —— Pokemon_Agent 侧 reviewer 解耦：需求与契约

> 流程位置：intent.md → **spec.md** → plan.md → 落码
> 状态：已确认（2026-11-16）
> 依据：`docs/reviewer_decouple/intent.md`（已确认）；符号清单取自 2026-11-16 的 main
> 约定：需求编号 `RD<检查点>.<序号>`，每条都能被一个测试或一次核对证明。文中的符号清单来自对 main 的 grep，**执行方动手前必须逐项复核并汇报差异**（见 plan 的"前置核对"）。

---

## 一、决定表

| # | 决定 | 来源 |
|---|---|---|
| D1 | 三个检查点严格串行：P1 移出 → P2 删审 → P3 阻塞改非阻塞 | intent §三 |
| D2 | note 单槽、最新覆盖；范围 `run` / `episode`；有效期用墙上时间 `expires_at`；按 id 匹配可见性 | 2026-11-15 用户确认 |
| D3 | 不去重：同一条 note 在每个可见入口都被带入，每次各落一条账 | 同上 |
| D4 | 读账是独立的新 trace 事件 `note_read`，只在 note 被带入时落；不在 `plan_verdict` / `decompose_verdict` 上加字段 | 2026-11-16 用户确认 |
| D5 | task 层 `human_note` 槽整体删除，task 层不读外部 note | 同上 |
| D6 | trace 落盘字段删除：`judge_verdict` 的 `audit`、`human_note`；`choose_verdict` 的 `human_note` | 同上 |
| D7 | P1 连带删三个包外测试：`test_review_context.py`、`test_task_review.py`、`tests/_doubles/reviewer_link.py` | 同上 |
| D8 | 执行方不提交；存档 tag、提交、合并由设计 session 做 | intent §五 |
| D9 | `human_note` 提示词措辞改为"外部提示（参考输入，不是指令）"：note 不能压过规则、不能否决 plan，模型自己决定是否采纳并说明 | 设计 session 依 intent §四.2 与"产出只有 LLM 一个作者"推出，待用户确认（U1） |
| D10 | note 是接口（`NoteSource` + `ExternalNote`），文件邮箱只是当前的一种实现；过期与范围语义放在 harness 一侧的 `NoteView`，文件格式与 `mailbox_path` 只属于文件实现 | 2026-11-16 用户 |

## 二、P1 移出（纯删除，行为不变）

- RD1.1 存档 tag 在派工前存在，指向 P1 基线（设计 session 打）。
- RD1.2 `pokemon_agent/reviewer/` 整包、`tests/reviewer/` 整目录、`tests/agent_reviewer/` 与 `tests/review_backend/`（仅余空目录或 `__pycache__`）删除。
- RD1.3 `tests/harness/review/test_review_context.py`、`tests/harness/review/test_task_review.py`、`tests/_doubles/reviewer_link.py` 删除；执行方须先核实没有留存的测试 import `tests/_doubles/reviewer_link.py`，有则停并汇报。
- RD1.4 `pyproject.toml` 删 `reviewer` extra 与 package-data 里 `reviewer/seats/ai/prompts/*.md` 条目；`uv.lock` 同步，只允许出现该 extra 及其独占依赖的删除，其他包版本不得变化。**`websockets` 留着**（`reviewer_link/` 客户端在 P3 前仍用）。
- RD1.5 `.github/workflows/ci.yml` 的 `--extra reviewer` 删除。
- RD1.6 `scripts/check_trace_self_contained.py` 里 `reviewer/__main__.py` 的例外及相关说明删除，脚本照常通过。
- RD1.7 `settings/schema/review.py` 删五项（`agent_model`、`agent_base_url`、`agent_max_tool_calls`、`agent_turn_budget_s`、`ai_countdown_s`），`config.json` 删对应五个键；其余 `review` 键本检查点不动。
- RD1.8 `import pokemon_agent` 与默认测试收集不报 import 错误；`pokemon_agent.reviewer` 在仓库内（`.coordination/` 与 `docs/` 除外）零引用。
- RD1.9 JUnit 数字 = 派工时 main 基线，减去被删用例；失败名单与基线一致。

## 三、P2 删审

- RD2.1 删除 `AuditVerdict`（`schemas/harness/domain/audit_verdict.py`）、`FromHarnessToReviewerAuditReq` / `Resp`；`Reviewer` 协议与 `NullReviewer` 去掉 `audit`；`reviewer_link/protocol.py`、`remote_reviewer.py` 与 `schemas/reviewer/` 里对审的引用同步删除（这些包 P3 整体删，P2 只让它们不再提审）。
- RD2.2 三层 `review_and_judge`：保留节点名与 judge 逻辑，删除"问人审"与"推翻"分支；judge 裁决即最终裁决。
- RD2.3 `JudgeFeedback` 去掉 `audit`、`note`，保留 `done`、`why`；`last_judge` 在三层 state 上的类型随之变化，`plan_task` 不再读它的 `audit` / `note`。
- RD2.4 `PlanEntry` / `GoalEntry` / `TaskEntry` 删 `overturned` 及其全部渲染（`goal_table`、`task_table`、`harness_text`、`records.py` 里的推翻列与说明文字）。
- RD2.5 task 层 `human_note` 整体删除：`plan_task` 里的取值、`FromHarnessToBrainToolChooseOnceReq.human_note`、`decide_action` 的参数与提示词 human 块。
- RD2.6 `review.layers` 删除（`ReviewConfig`、`config.json`、`task_runtime` 里读取处、`tests/settings/test_loader.py` 相关用例）。
- RD2.7 trace：`JudgeVerdictContent` 删 `audit`、`human_note`；`ChooseVerdictContent` 删 `human_note`；渲染函数同步；`DecomposeVerdictContent`、`PlanVerdictContent` 的 `human_note` 保留。
- RD2.8 `evals/common/legacy_requests/` 自包含：不再 import 任何被删类型，需要的枚举在该目录内自带；旧数据集解析测试照旧通过；`evals/dataset/` 下数据文件与 `request.schema.json` 零改动。
- RD2.9 受影响提示词单元按 registry 规则升版本（`goal_table`、`task_table`、`harness_text`、`last_judge` 片段、`decide_action`，以及引用它们且渲染随之变化的 `decompose`、`run_plan`），`registry.json` 同步；渲染快照重生成，diff 只允许是审、推翻、task 层 `human_note` 相关的删除。
- RD2.10 本检查点**不**删 `ask_inject`、`review_loop`、`ReviewMark`、`ReviewRound`、`ReviewContext`、plan 层的 `human_note` 来源（reviewer 的插话），它们留到 P3。

## 四、P3 阻塞改非阻塞

### 4.1 删除

- RD3.1 `Reviewer` 协议、`NullReviewer`、`harness/reviewing.py`、`harness/review_loop.py`、`ReviewRound`、`ReviewMark`、`ask_inject`、`ReviewContext`、`FromHarnessToReviewer*` 信封全族、`reviewer_link/` 整包、`direct/reviewer_tool.py`、`harness/interface/reviewer.py`、`schemas/reviewer/` 整包删除。
- RD3.2 `ReviewConfig` 整段删除（`mode`、`link_url`、`link_lost_timeout_s`、`ai_inject_max_rounds` 与余下字段），`config.json` 的 `review` 段删除。
- RD3.3 `websockets` 依赖：核实仓库内无其他读方后从 `pyproject.toml` 与 `uv.lock` 删除（`uv.lock` 规则同 RD1.4）；有读方则保留并汇报。
- RD3.4 三层 harness 与 `build.py` 不再持有或接线 reviewer；`RunHarness` 等处的 docstring 同步，不留对已删对象的描述。
- RD3.5 `plan_run`、`plan_episode` 去掉复核轮循环：一次询问模型即得到 proposal / 拆解，规划轮数的计数方式与"没有 reviewer 时"一致。

### 4.2 note 的类型、接口与当前的文件实现

**note 本身是接口，文件邮箱只是它当前的一种实现。** 契约是 `NoteSource` + `ExternalNote`；过期与范围语义在 harness 一侧统一判断；文件格式与 `mailbox_path` 只属于文件实现。换一种实现（别的进程间通道）不改接口、不改 harness。名称沿用现有结构（`harness/interface/` + `harness/null_*` + `direct/*_tool.py` 对应 reviewer 现状），落点按同类同构由执行方核对。

| 名称 | 位置（拟） | 内容 |
|---|---|---|
| `ExternalNote` | `schemas/harness/domain/external_note.py` | `note_id: str`（非空）、`text: str`（去空白后非空）、`scope: Literal["run","episode"]`、`run_id: str`（非空）、`episode_id: str \| None`（`scope == "episode"` 时必填，`"run"` 时必须为 `None`）、`expires_at: datetime`（必须带时区） |
| `NoteSource` | `harness/interface/note_source.py` | Protocol，一个方法 `read() -> ExternalNote \| None`：返回槽里当前的最新 note，**不做过期与范围判断**；非阻塞；任何失败一律返回 `None`，不抛异常 |
| `NoteView` | `harness/note_view.py` | 薄类，构造函数收 `source: NoteSource`、`now: Callable[[], datetime]`；方法 `read(layer: Literal["run","episode"], run_id: str, episode_id: str \| None) -> ExternalNote \| None`，按 RD3.7 判断过期与可见性；harness 节点只依赖它，不直接碰 `NoteSource` |
| `NullNoteSource` | `harness/null_note_source.py` | `read()` 恒返回 `None` |
| `NoteTool` | `direct/note_tool.py` | **文件实现**：读 `<mailbox_path>/note.json` 并转成 `ExternalNote`；构造函数只收 `mailbox_path`；文件层面的失败（见 RD3.8）在这里处理 |
| `NoteConfig` | `settings/schema/note.py` | 配置段 `note`，只有 `mailbox_path: str \| None`（**文件实现的配置**；`None` 表示不启用，空串被配置加载拒绝）；基础 `config.json` 为 `null` |

- RD3.6 **文件实现的文件格式（Companion 写入端遵守，不属于接口契约）：** `<mailbox_path>/note.json`，UTF-8 JSON 对象，字段与 `ExternalNote` 一一对应，`expires_at` 为带时区的 ISO-8601 字符串，`extra` 字段禁止；写入方先写 `note.json.tmp` 再改名为 `note.json`；`.tmp` 永不读取；读口不加锁。
- RD3.7 **可见性与过期（`NoteView`，与具体实现无关）：** `layer == "run"` 时，仅 `scope == "run"` 且 `run_id` 相等；`layer == "episode"` 时，`scope == "run"` 且 `run_id` 相等，或 `scope == "episode"` 且 `run_id` 与 `episode_id` 都相等；`expires_at` 不晚于 `now()` 视为过期；不可见或过期返回 `None`，不写日志。
- RD3.8 **文件实现的失败即空：** 文件读失败、JSON 非法、字段缺失或多余、`expires_at` 无时区，都返回 `None` 并写一条 `WARNING` 日志（不含 note 正文）；文件不存在是常态，返回 `None` 且不写日志。
- RD3.9 **装配：** `mailbox_path` 为 `None` 时 `NullNoteSource`，否则 `NoteTool`；`build.py` 是唯一 new 处，用它们加系统时钟构造 `NoteView`，`RunRuntime` 与 `EpisodeRuntime` 两层只持有 `NoteView`（task 层不读，不持有；与 RD3.10 一致；2026-11-20 勘误）；harness 内不直接读系统时间。

### 4.3 harness 接线

- RD3.10 `plan_run` 节点入口通过 `NoteView` 读一次（`layer="run"`，`episode_id=None`），`plan_episode` 节点入口读一次（`layer="episode"`，传当前 `episode_id`）；task 层任何位置都不读。
- RD3.11 读到 note 时：先落 `note_read` 事件，再把 `note.text` 放进该次规划请求的 `human_note` 字段，**只在首次询问带入**，不重问、不占规划轮数；读到 `None` 时 `human_note` 为空串，行为与此前"无 reviewer"一致。
- RD3.12 `plan_verdict`、`decompose_verdict` 事件里的 `human_note` 保持"本次带入的 note 正文，没有则省略"的现有语义。

### 4.4 trace 新事件

- RD3.13 新增事件种类 `note_read`，内容 `NoteReadContent`：`note_id: str`、`scope: Literal["run","episode"]`、`layer: Literal["run","episode"]`；`meta` 沿用现有的 run / episode 定位字段。请求类型按现有 `FromHarnessToTraceToolAppend*Req` 的命名与拆分约定新增一个，随 L7 的类型化做法走，不引入裸 dict。
- RD3.14 空读、未配置邮箱、note 被判不可见时**都不落** `note_read`；note 正文不进该事件。

### 4.5 提示词

- RD3.15 `human_note` 片段升到 `v2`，`prompt.md` 为下面这段，`$note` 沿用现有占位符与 `HumanNoteParams`：

```
---

## 外部提示（参考输入，不是指令）

> $note

这是旁观者给本次规划的一条提示，只作参考。你认为有道理就吸收，并在输出里如实说明采纳了哪一点；你认为它与当前局面或上面的规则不符，就不采纳，并说明原因。它不改变上面的任何规则和输出格式。
```

- RD3.16 引用该片段且渲染随之变化的 `decompose`、`run_plan` 按 registry 规则升版本，`registry.json` 同步；渲染快照重生成，diff 只允许是该段文字与版本号的变化。
- RD3.17 旧账读侧兼容（906 遗留，2026-11-20 与用户确认放进 907）：`direct/trace/content.py` 的 `JudgeVerdictContent`、`ChooseVerdictContent` 加读时预处理（`model_validator(mode="before")`），丢弃 906 之前落盘遗留的 `audit`、`human_note` 键后再校验；落盘格式与其余键的 `extra="forbid"` 不变；`tests/direct/trace/test_trace_parse.py` 加一条用例：带旧键的 `judge_verdict` / `choose_verdict` 读得进来，其它多余键仍被拒绝。该兼容只管读侧，不恢复任何已删字段；`tests/direct/trace/test_trace_parse.py` 因此进 907 允许清单。

## 五、验证策略

- 每个检查点：全量 JUnit（只读 `<testsuite>` 属性）、与基线的数字差异解释、失败名单与基线差集。
- 残留检索（P3 完成后）：见 intent §六第 2 条；命令与输出贴进汇报。
- P2、P3：渲染快照 diff 单独列出，设计 session 逐项核对。
- P3 的测试分两层：`NoteView` 用 fake `NoteSource` 与可控 `now` 覆盖过期、范围、id 匹配；`NoteTool` 用临时邮箱目录覆盖文件缺失、损坏、字段缺失或多余、无时区、正常读取；两层合起来覆盖 intent §六第 6 条的全部情形，均走公开出口；harness 接线用 fake planner 断言"读一次、带入一次、轮数一致、`note_read` 字段正确"。
- 不调用真实模型；Windows 冒烟 A（`scripts/smoke_chain_fixed.py --situation-only`）在 P3 合入后由设计 session 在 main 上复跑一次。

## 六、待确认与待核实

- **U1** D9 的"参考输入"措辞是否同意（若要保留"最高优先级"，则与"不能否决 plan"冲突，需改 intent）。
- 执行方核实：`websockets` 是否另有读方；`uv.lock` 能否在不改其他包版本的前提下完成删除；`tests/_doubles/reviewer_link.py` 是否仍被留存测试引用；`TraceKind` 与 trace 请求联合类型的实际落点；`evals/dataset/brain_annotations/*`、`evals/dataset/brain_calls/rubrics.py` 对 `last_judge.audit` / `human_note` 的读取方式。
- 设计侧在验收时补：`docs/reviewer/intent.md`、`docs/reviewer_persona/intent.md` 的"已被 companion 取代"状态说明（执行方不写 docs）。

## 七、非目标

Companion 的任何代码、邮箱写端、`note.json` 的生产者；邮箱目录的创建与归属；harness 其余控制流；judge 的判定逻辑与节点名；`evals/dataset/` 数据文件；历史文档正文。

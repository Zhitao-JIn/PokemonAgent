# 961 —— Companion note 交互与跨端契约

> 状态：需求核对与增量设计；未写生产代码。基线：`b364cb506066f8299fc7a7ee608b053af5a746b0`。

## 一、结论与证据范围

Pokemon_Agent 的 P3 note 读端已在 907 落地，当前没有理由重做读口或新增同步回执协议。真实缺口在 Companion：当前已提交仓库只有内核 demo，没有 Pokemon trace 上下文适配、对话式 note 草拟/确认流程或 `note.json` 写端。另有两处宿主请求字段说明仍沿用旧 reviewer 语义，应在后续明确放行时修正。

证据版本：

- Pokemon_Agent：本 worktree 的基线 `b364cb506066f8299fc7a7ee608b053af5a746b0`；905、906、907 的合入提交 `5c091a5`、`4e737b0`、`3ec9635` 均为祖先。907 实现提交为 `1b4ea7a`。
- Pokemon_Agent 的 `docs/companion/{intent,spec,handoff,migration}.md` 在主检出中是未跟踪文件，本次只读；其中 intent §4.2、§4.4 已写出用户发起、预览后确认、写到 Companion 自有目录的方向。
- 同级 Companion 仓库仅按已提交快照阅读：`HEAD=d1d6c74b06578d11907de94ca08d4a3ea976a041`（2026-11-24）。其 `docs/intent.md`、`docs/spec.md`、`docs/plan.md` 定义的是内核 demo；`src/companion/kernel/ports/text_ports.py` 只有文本输入/输出基础端口。已提交 `src/` 中检索不到 `note.json`、`mailbox_path`、`note_id`、`expires_at` 或 note mailbox writer。该仓库工作树另有未提交文件，本次没有读取其内容或改动。
- 955 提交 `772170a847f8e1fbbcd41a1b17bf73e0a1b879e4` 已在基线内，只改 `experiment/manual_grass_fight.json` 与 `experiment/start_grass_fight.ps1`。它完成 Pokemon 手动草地战斗启动入口迁移，没有增加 Companion 输入或 note 写入路径。

范围文档有一处待收口：Pokemon 主检出未跟踪的 `docs/companion/intent.md` §4.4 把 note 写端列为阶段一余项；同组 `spec.md` 的决定表 D2 仍写“阶段二写”，但功能表又列为阶段一余项。Companion 仓库当前已提交设计仍限定在内核 demo，并把 Pokemon 接入留在封存范围。961 的设计结论是：先把本增量契约定清，再由后续同号实施放行明确 Companion 写端的阶段归属；本次不改这些既有文档。

## 二、P3（RD3.1–RD3.17）逐项核对

| 条目 | 当前结论 | 落地证据与边界 |
|---|---|---|
| RD3.1 | 已落地 | 907 合入移除了 reviewer 协议、阻塞循环、信封、链接与关联包。 |
| RD3.2 | 已落地 | `ReviewConfig` 与 `review` 配置段已删除；note 邮箱路径单独配置。 |
| RD3.3 | 已落地 | `websockets` 已从 `pyproject.toml` 直接依赖及根包锁定依赖删除；`uv.lock` 仍保留它作为 `langgraph-sdk` / `langsmith` 的传递依赖，不是 reviewer 残留。 |
| RD3.4 | 已落地 | `build.py` 接入 `NoteTool` 或 `NullNoteSource`，run/episode runtime 持有 `NoteView`，没有 reviewer 接线。 |
| RD3.5 | 已落地 | 规划轮不再经过 reviewer；只有预算允许真正发起规划请求时才读 note。 |
| RD3.6 | 宿主契约已落地，写端缺失 | `ExternalNote` 与 `NoteTool` 对应 `<mailbox_path>/note.json`、严格字段、无额外字段、带时区的 `expires_at`；宿主只读最终文件、不读 `.tmp`。Companion 生产者尚不存在。 |
| RD3.7 | 已落地 | `NoteView` 按 run/episode 坐标及 `expires_at <= now` 过滤；run note 可见于同 run 两层，episode note 仅对应 episode 可见。 |
| RD3.8 | 已落地 | 缺文件静默为空；读失败、UTF-8/JSON/Pydantic 校验失败返回空并记不含正文的 WARNING；临时文件不作为输入。 |
| RD3.9 | 已落地 | `mailbox_path=None` 装配 `NullNoteSource`，否则装配文件读取器；时间函数由 build 注入。 |
| RD3.10 | 已落地 | run 与 episode 实际规划入口各读一次；task 层不读。预算耗尽而未发起规划时不读。 |
| RD3.11 | 行为已落地，字段说明滞后 | 可见 note 先 append `note_read`，再把正文放入首次请求的 `human_note`，不另加规划轮。`FromHarnessToBrainToolPlanOnceReq.py` 与 `FromHarnessToBrainToolDecomposeReq.py` 的字段说明仍写“对上一版规划/拆解的插话”，与外部 note 语义不符。 |
| RD3.12 | 已落地 | `plan_verdict` / `decompose_verdict` 保留 `human_note`；因此 note 正文会进入现有规划 trace。 |
| RD3.13 | 已落地 | `note_read` 是独立生命周期事件，正文为 `note_id`、`scope`、`layer`，meta 复用 run/episode 定位信息。 |
| RD3.14 | 已落地 | 空、未配置、无效、过期或不可见 note 不产出 `note_read`；回执不记录正文。 |
| RD3.15 | 已落地 | `human_note/v2` 明确说明外部提示只是参考输入，模型可采纳或拒绝，不能改变上方规则与输出格式。 |
| RD3.16 | 已落地 | `decompose`、`run_plan` 通过 registry 引用新片段版本。 |
| RD3.17 | 已落地 | `JudgeVerdictContent` / `ChooseVerdictContent` 读旧 trace 时丢弃旧 `audit`、`human_note` 键；其它额外字段仍拒绝。 |

宿主实现的公开证据包括 `schemas/harness/domain/external_note.py`、`direct/note_tool.py`、`harness/note_view.py`、`harness/run/plan_run/plan_run.py`、`harness/episode/plan_episode/plan_episode.py`、`direct/trace/content.py`、`direct/trace/render.py`，以及现有 `tests/direct/test_note_tool.py`、`tests/harness/note/test_note_view.py`、`tests/harness/note/test_planning_note.py`。本次只读检查测试源码，没有运行测试。

## 三、单一增量设计

### 3.1 谁写、从哪里发起、何时写

写入者是 Companion 的文件输出适配器；人是 note 的最终作者。用户在 Companion 对话入口明确要求起草后，Companion 可以把草稿整理成类型化候选，但模型本身没有文件写权限。应用控制器向用户展示完整候选并等待明确确认。确认绑定该候选的正文、范围、目标 id 和到期时间；任一字段改变都生成新候选并重新确认。拒绝、取消或确认超时均不触碰邮箱。

逻辑入口是 Companion 的文本对话输入，再由应用层接入现有 `TextInputEntry`。`TextInputEntry` 目前只是收取类型化文本消息的内核入口，不是可用的终端会话或 note 流程；`experiment/start_grass_fight.ps1` 是 Pokemon 的任务启动器，不是 note 输入入口。现有 Companion 缺少真正的对话应用壳，因此不能把“用户可在对话里确认”描述为已实现行为。

范围必须由用户在预览中明确选择。`run_id` / `episode_id` 从 Companion 观察到的 Pokemon trace 上下文取得，并在预览中显示；目标不唯一或上下文不足时先让用户选择/补全，不能猜“最新运行”。run note 的 `episode_id` 固定写 JSON `null`；episode note 必须同时绑定 `run_id` 与非空 `episode_id`。note 只能作为该目标规划的参考输入，不能修改或否决宿主 plan。

### 3.2 mailbox 载荷与覆盖策略

文件固定为 Companion 自有目录下的 `note.json`，UTF-8 JSON 对象，字段只允许：

| 字段 | 写端规则 |
|---|---|
| `note_id` | 每次新确认生成一个新的 UUID 字符串；同一发布失败后的重试复用该 id，便于判断是否已发布及与 trace 回执关联。 |
| `text` | 去首尾空白后非空；预览展示最终写入的完整文本。建议首版限制 500 个 Unicode 字符，超限拒绝并请用户缩短，不静默截断。该上限是写端上下文/成本策略，不改变宿主当前 wire schema。 |
| `scope` | 只允许 `run` 或 `episode`，由用户明确选择。 |
| `run_id` | 非空，必须来自被确认的目标运行。 |
| `episode_id` | run 范围为 JSON `null`；episode 范围为所选运行内的非空 id。 |
| `expires_at` | 必填、带时区的 ISO-8601 时间。首版建议默认有效 1 小时；确认画面显示绝对 UTC 到期时刻，用户可在确认前调整。使用注入时钟生成，不用模型估算时间。 |

每次被确认的新 note 覆盖单槽旧值；不追加历史、不按 `note_id` 去重，也不自动删除过期文件。用户取消不覆盖旧值。发布先在同一目录写完临时文件，再用 `os.replace` 原子替换 `note.json`；若使用固定名 `note.json.tmp`，必须由单一 writer 串行发布；若可能并发发布，则每次尝试使用独占临时名。宿主始终只读 `note.json`、忽略所有临时文件：临时文件遗留本身不使槽变空；若旧的有效 `note.json` 仍在，宿主继续读旧版本，只有最终文件缺失或无效才按空处理。写临时文件失败或替换失败不得改动旧有效最终文件。文件写入失败必须返回具名失败结果并留 Companion 侧记录，不能向用户报“已写入”；原子替换成功才可报“已写入邮箱”。

### 3.3 宿主可见结果与回执

宿主缺文件、未配置邮箱、格式/字段无效时按空 note 处理；缺文件是常态且不告警，其余读取或校验错误写不含正文的 WARNING。到期、错 run、错 episode 与不匹配范围均静默视作空，不清理邮箱、不写 `note_read`。`.tmp` 永不读取。

每个实际被带入的规划入口都独立写一条 `note_read`，包括同一 run note 随后被 run plan 与多个 episode plan 读到的情形。事件证明“宿主在这一入口接受并带入了该 note”，不是同步应答；字段为 `note_id/scope/layer`，meta 给出宿主 run/episode 定位，不含 note 正文。Companion 只能在之后观察到 Pokemon trace 中该事件时显示“宿主已读入”；原子写成功仅能显示“已写入邮箱”。当前 Companion 还没有读取 Pokemon trace 的适配器，所以这个观察回执目前也不可用。

注意：`note_read` 不含正文，但宿主的 `plan_verdict` / `decompose_verdict` 保留 `human_note`；按现有 trace 约定，note 正文可能随规划账保存。确认界面应明确说明内容会进入规划输入及对应 trace。宿主 `human_note/v2` 只把它定义成参考，不提供强制执行保证。

### 3.4 PlantUML 流程图

```plantuml
@startuml
actor User
participant "Companion 对话入口" as Input
participant "note 控制器" as Flow
participant "邮箱写端" as Writer
database "Companion mailbox" as Mailbox
participant "Pokemon NoteView" as View
participant "Pokemon plan" as Plan
database "Pokemon trace" as Trace
participant "Companion trace 观察器（待实现）" as Watch

User -> Input: 明确请求起草
Input -> Flow: 用户输入 + 观测到的目标上下文
Flow -> User: 预览正文、范围、目标 id、到期时间
User --> Flow: 确认该候选
Flow -> Writer: 已确认的不可变载荷
Writer -> Mailbox: 写 note.json.tmp
Writer -> Mailbox: 原子替换为 note.json
Plan -> View: 在 run/episode 规划入口读一次
View -> Mailbox: 只读 note.json
View --> Plan: 可见且未过期的 note / 空
alt 有效且可见
  Plan -> Trace: 先 append note_read(note_id, scope, layer)
  Plan -> Plan: 首次规划请求携带 human_note
  Trace --> Watch: 后续 trace 文件事件
  Watch --> User: 观察到回执后显示宿主已读入
end
@enduml
```

### 3.5 PlantUML 数据流图

```plantuml
@startuml
left to right direction
rectangle "用户明确输入" as UserText
rectangle "Companion 观测上下文\nrun_id / episode_id" as Context
rectangle "确认预览\ntext / scope / ids / expires_at" as Approved
rectangle "Companion 本地 wire schema\n独立声明，不 import pokemon_agent" as Wire
database "note.json.tmp\n→ 原子替换 → note.json" as File
rectangle "Pokemon NoteTool\nJSON → ExternalNote" as Tool
rectangle "NoteView\nscope + id + expires_at 过滤" as Filter
rectangle "plan request\nhuman_note = text" as Request
rectangle "note_read trace\nnote_id / scope / layer + meta" as Receipt
rectangle "Companion trace 观察\n异步、只读" as Observe

UserText --> Approved
Context --> Approved
Approved --> Wire
Wire --> File
File --> Tool
Tool --> Filter
Filter --> Request : 仅有效且可见
Filter --> Receipt : 同步记录接受事实
Receipt --> Observe : 后续观察
@enduml
```

## 四、离线跨端验收

跨端核验不导入对方仓库的 Python 类型，不启动服务、游戏或真实模型：

1. Companion 用固定时钟与临时邮箱运行公开写端，确认取消不写文件、确认后只产生规范字段、同一目录临时文件原子替换、失败不报告成功；第二次确认覆盖首条且产生新 `note_id`。
2. Pokemon 用现有公开 `NoteTool` 读取 Companion 实际写出的 `note.json`，再用固定时钟的 `NoteView` 与 fake planner 跑离线计划接线；精确核对 `human_note`、规划轮数和 trace 事件。
3. 覆盖 run note 在同 run 的 run/episode 入口均可见；episode note 仅匹配 episode 可见；错 run、错 episode、过期（含到期边界）、空文件、缺文件、损坏 JSON、缺字段、多余字段、无时区、未发布 `.tmp` 均为空且不误记 `note_read`。
4. 核对每次真实带入各有一个 `note_read`，其 meta 坐标匹配本次宿主入口；正文不进该事件；同一 note 多次带入不去重；追踪事件晚于文件写入，Companion 观察回执不被解释为写入确认。
5. 加入覆盖回退反例：邮箱内已有有效 A，再留下只包含未发布/损坏 B 的临时文件；宿主仍读 A，且可见时 `note_read.note_id` 仍为 A。模拟 B 写入或原子替换失败后重复读取，A 继续有效；仅当 B 完整写成并成功替换最终 `note.json` 后才读到 B。若只有临时文件而没有最终文件，宿主为空；临时文件不得被当成新版本或导致旧最终值被删除。

当前宿主的 NoteTool、NoteView 与 fake planner 用例已覆盖大部分本端行为，但没有实际读取 Companion 写端产物的跨仓测试。补上第 1–4 步的跨端离线用例才是闭环验证。

## 五、Agent 工程清单（仅本增量）

| 项 | 结论 | 本增量落点 |
|---|---|---|
| 1. 自然语言到工具调用 | 缺（待实现） | 用户请求只生成类型化 note 候选；严格字段校验后，代码等待用户确认，不执行模型裸输出。 |
| 2. Prompt 中心 | 缺（待实现） | 若 Companion 用模型起草，提示模板必须由 Companion 自己的 Prompt 模块管理；宿主已有 `human_note/v2`。 |
| 3. 上下文窗口与成本 | 部分 | 宿主有既定模型链路；note 当前无长度上限。本设计建议写端 500 字符拒绝上限与预览，无截断；tokens 计量由各自模型调用账承担。 |
| 4. 黑盒工具 | 缺（待实现） | 增加类型化邮箱写端与具名失败结果，避免对话流程直接操作文件。 |
| 5. 状态与审计 | 部分 | 宿主 `note_read` 已审计读入；Companion 需记录提案、确认/取消、发布成功/失败。 |
| 6. 暂停与恢复 | 缺（待实现） | Companion 当前提交代码没有应用级 note 流程恢复。恢复出的候选必须仍等待对同一正文、目标与期限的再次确认，不能自动写。 |
| 7. 人类介入 | 有（设计）/缺（实现） | 用户确认是发布前置条件，确认绑定具体载荷；对话界面尚未实现。 |
| 8. 控制流由代码持有 | 有（设计）/缺（实现） | 只有控制器在收到明确确认后才调用 writer；模型只能提出候选。 |
| 9. 从结果学习 | 不适用 | note 是外部规划参考，不更新模型权重或自行学习。 |
| 10. 小而专注 | 有（设计） | 草拟与发布分成提案和写入两个动作；写入本身不调模型。 |
| 11. 随处触发 | 缺（实现） | 本增量只定义 Companion 用户对话入口；当前代码只有文本消息端口，没有实际交互壳。 |
| 12. Agent 无状态 | 有（边界）/缺（应用实现） | 模型不持有跨轮状态；目标、待确认载荷及发布状态放 Companion 控制层/外部存储，宿主只通过文件和 trace 交换。 |

## 六、后续实施候选清单与跨仓顺序

本检查点只授权新增本文。以下是若要闭环所需的候选，不是本次已放行改动：

1. **先修宿主契约说明**：`pokemon_agent/schemas/harness/communication/FromHarnessToBrainToolPlanOnceReq.py`、`FromHarnessToBrainToolDecomposeReq.py` 更新 `human_note` 的旧 reviewer 描述为外部参考 note。两文件未列入 907 P3 修改清单，必须由后续派工明确放行。
2. **Companion 增加目标上下文与回执观察**：新增 `src/companion/application/pokemon_trace_context.py`，只读解析 trace 中的 run/episode 坐标及 `note_read`，不写 Pokemon 数据；当前 Companion 仓库没有该适配器。
3. **Companion 增加输入、确认和写端**：新增 `src/companion/application/note_authoring.py`（请求、预览、确认/取消及恢复状态）、`src/companion/kernel/schemas/note_mailbox.py`（Companion 自有 wire schema）、`src/companion/kernel/ports/note_mailbox.py`（原子写端）与应用装配入口；在 `src/companion/kernel/ports/__init__.py` 按现有出口规则导出端口。对话 UI 若仍未提供，另新增 `src/companion/application/terminal_session.py` 接现有 `TextInputEntry`。
4. **最后做离线跨端验证**：Companion 侧新增写端/确认用法测试；Pokemon_Agent 侧新增 `tests/harness/note/test_companion_mailbox_contract.py`，从真实 Companion writer 输出文件开始，经公开 NoteTool、NoteView 与 fake planner 核验 `note_read`。不共享 Python 类型、不调用真实模型。按“宿主描述清理 → Companion 上下文/确认/写入 → 跨端核验”串行实施。

Companion 新增目录与恢复状态的存储落点须在实施派工中按该仓库既有结构再核；当前 Companion commit 是内核 demo，尚无 application 层。任何 Pokemon_Agent 源码修正也须先取得相应清单授权。

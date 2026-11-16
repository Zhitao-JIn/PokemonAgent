# intent —— Pokemon_Agent 侧 reviewer 解耦：移出、删审、阻塞改 note 读口

> 流程位置：**intent.md** → spec → plan → 落码
> 状态：已确认（2026-11-16；第三节 P2 补充、第四节第 7 条读账方案与 P1 连带删测试由用户按设计 session 建议确认）
> 关联：`docs/companion/intent.md` 4.2（本文是它在 Pokemon_Agent 一侧的落地与细化；冲突处以本文为准，因为本文对照了 11-15 的 main）、`docs/companion/migration.md`
> 本文只写最终意图；字段、签名、路径与实施顺序细节归 spec 与 plan。

---

## 一、一句话意图

Pokemon_Agent 不再含任何 reviewer：整包移出，"审"与"推翻"从三层 judge 里删除，阻塞式复核链路整体拆除；
唯一新增是一个**非阻塞的 note 读口**，让外部进程（首个是 Companion）能通过文件邮箱给 plan 递一段建议。
Companion 项目本身不在本轮范围内。

## 二、为什么这样做

1. reviewer 是阻塞 harness 的函数，Companion 要的是旁路常驻的进程；两种形态不能共存于同一个控制流里。
2. 拆除后 harness 少一条跨进程长连接（WebSocket）、一整套降级预算和三层的审/推翻分支，控制流回到"plan → run → judge"。
3. 唯一保留的 note 只作为 plan 的**输入**，不能否决当前这版 plan，所以 agent 的产出仍只有 LLM 一个作者。
4. 观察面零新增：Companion 读 trace 的落盘文件，Pokemon_Agent 为它不加夹具、不加版本号、不加读接口。

## 三、范围

### 3.1 做什么：三个检查点，严格串行

**P1 移出。**
- 抽离前打存档 tag（设计 session 在派工前打，执行方不做 git 写操作）。
- `pokemon_agent/reviewer/` 整包、`tests/reviewer/` 及遗留空测试包移出；`pyproject` 的 `reviewer` 可选依赖与 package-data 条目删除。
- 只被该包读取的配置（`agent_model`、`agent_base_url`、`agent_max_tool_calls`、`agent_turn_budget_s`、`ai_countdown_s`）删除。
- 包外依赖该包的测试同删：`tests/harness/review/test_review_context.py`、`test_task_review.py`（测 hub 内部）与 `tests/_doubles/reviewer_link.py`（真实链路替身）；它们的存在不是保留包的理由。
- CI 与脚本里对该包的引用同删：`.github/workflows/ci.yml` 的 `--extra reviewer`、`scripts/check_trace_self_contained.py` 里为 `reviewer/__main__.py` 设的例外；`uv.lock` 随 `reviewer` extra 的删除同步。
- `docs/reviewer/`、`docs/reviewer_persona/` 各加一条"已被 companion 取代"的状态说明，正文不改；该说明由设计 session 在验收时写，执行方不写 docs。
- `websockets` 依赖留到 P3：`reviewer_link/` 客户端在 P3 之前仍在用。
- **P1 不是纯行为不变的检查点：** 被删测试会让用例数下降，验收按"基线数字减被删用例"核对。

**P2 删审。**
- 删除 `AuditVerdict`、审的信封、三层 `review_and_judge` 里的审与推翻分支；节点与 judge 保留，节点名不改。
- 删除 `overturned` 及其渲染（提示词表格的推翻列、trace 渲染字段）、`last_judge` 上随审而来的字段及 `plan_task` 对它的读取、`review.layers`。
- 仅来自推翻的 `human_note` 写入点：核实无其他读方后删除。
- **task 层的 `human_note` 槽整体删除：** `plan_task` 里取自上一次被推翻的 judge 的那一段、`ChooseOnceReq` 的 `human_note` 字段、`decide_action` 的参数与提示词里的 human 块；`decide_action` 因此出新提示词版本。task 层此后没有 note 的来源，也不读外部 note。
- **trace 落盘字段的删除（用户已确认）：** `judge_verdict` 的 `audit`、`human_note`；`choose_verdict` 的 `human_note`。`decompose_verdict`、`plan_verdict` 的 `human_note` 保留（P3 之后它记录的是外部 note）。旧 trace 文件按新解析器读会失败，按"运行产物不兼容旧数据"处理。
- **`evals/common/legacy_requests/` 须自包含：** 它是旧数据集请求的冻结副本，现在直接 import 将被删的 `audit_verdict.py`；P2 要让它不再依赖任何被删类型（需要的枚举在该目录内自带一份），使旧数据集仍可解析。`evals/dataset/` 下的数据文件与 `request.schema.json` 是冻结版本，不改。
- 改变提示词渲染与状态结构，渲染快照须重生成；快照差异只允许出现与审/推翻相关的删除。

**P3 阻塞改非阻塞。**
- 删除：`Reviewer` 协议与 `NullReviewer`、`review_loop`、`ReviewRound`、`ReviewMark`、`ask_inject`、`ReviewContext`、`FromHarnessToReviewer*` 信封全族、`reviewer_link/` 整包、`direct/reviewer_tool.py`、`harness/interface/reviewer.py`、`schemas/reviewer/`，四项阻塞配置（`mode`、`link_url`、`link_lost_timeout_s`、`ai_inject_max_rounds`），以及 `websockets` 依赖（核实无其他读方后）。
- 新增唯一接口 **note 读口**（语义如第四节）。
- 配置只新增一项：邮箱路径；沿用 L6 的显式规则，键必填，`null` 表示不启用，空串被配置加载拒绝。
- `human_note` 槽的字段说明与提示词措辞改写为"外部 note"，成为新的提示词版本，渲染快照再生成。

### 3.2 不做什么

- 不写任何 Companion 代码，不建 `companion` 仓库（骨架迁移另排）。
- 不改 judge 的判定逻辑、节点名与 harness 其余控制流；不改 trace 封套，除第四节第 7 条那一类新增事件外不加任何 trace 内容。
- 不清理历史文档正文，不动 `.coordination/` 下的历史审计产物。
- 清单之外、但看起来也该删的东西：只列在汇报里，不自行处理。

## 四、note 的语义（已定）

1. **note 是接口，文件邮箱只是当前的一种实现。** 接口是一个 Protocol、一个读方法，返回槽里当前的最新 note 或空；非阻塞。空实现与文件邮箱实现是两个现有实现；换实现不改接口与 harness。
2. **单槽、最新覆盖。** note 带：正文、范围类型（`run` 或 `episode`）、范围 id（`run_id`；episode 范围另带 `episode_id`）、有效期、用于记账的 id。
3. **有效期是墙上时间 `expires_at`。** Companion 与 agent 同机，不需要时钟同步；过期与范围的判断在 harness 一侧的 `NoteView` 里做，它的构造函数接收一个取当前时间的函数，装配点传系统时钟，harness 内不直接读系统时间，测试传固定时间而不用 sleep 或 patch。
4. **可见性按 id 匹配：** run 范围的 note 在该 run 的 `plan_run` 与每次 `plan_episode` 可见；episode 范围的只在对应 episode 的 `plan_episode` 可见；过期、范围或 id 不符一律视为没有。
5. **不去重。** 同一条 note 在每个可见入口都被带入，每次带入各落一条账，评测可数出采纳次数；harness 不记"见过哪些 id"，保持无状态。想让 note 只生效一次的写入方，用短有效期或覆盖。
6. **文件实现的失败一律按"空"处理：** 邮箱文件缺失、内容损坏、字段缺失都返回空并写日志，不抛异常、不阻塞。文件格式、原子写与 `mailbox_path` 配置只属于文件实现，不是接口契约；写入方负责原子写（先写临时文件再改名），读口不加锁。
7. **读账（用户已确认，做法 A）：** 读取当下落一个**独立的新 trace 事件**，只在 note 被带入 plan 时落，空读不落账；字段为 note id、范围类型（run 或 episode）、读取发生的层。不在 `plan_verdict` / `decompose_verdict` 上加字段，因为规划轮数耗尽时不会写这两个事件，而 note 已被读取、模型已看到，账必须不受后续成败影响。
8. **读取时机：** 只在 `plan_run` 与 `plan_episode` 入口各读一次，task 层不读；读到的内容经现有 `human_note` 槽带入首次提问，**不重问、不占规划轮数**。

## 五、核心原则

1. **纯减法优先：** 除 note 读口及其配置与读账外，本轮不新增任何东西。
2. **一个检查点一个号，串行：** P1 → P2 → P3，每个验收通过后才派下一个；P2、P3 派工前不再另行询问授权（用户 2026-11-15 已按此方式认可），但每步验收后的合入仍由主 session 放行。
3. **reviewer 目录的任何改动，包括其测试夹具，先经主 session 裁决**（11-14 起的规则）；立项申请即走这一步。
4. **执行方不提交、不合并、不暂存、不删除之外的文件**；本轮的删除是派工清单里逐项授权的删除。存档 tag、提交与合并由设计 session 做。
5. **不调用真实模型。**
6. **契约先行：** note 读口先有 Protocol 与具名类型，再有实现；跨层不传裸 dict；读口只返回类型化的 note 对象。
7. **错误兜底：** 读口对外部文件的失败走显式路径（空 + 日志），不吞错也不抛。

## 六、验收（机械可验）

1. **存档：** 抽离前存在存档 tag，指向 P1 的基线。
2. **残留为零（P3 完成后，仓库内搜索，`.coordination/` 与 `docs/` 历史正文除外）：** `pokemon_agent.reviewer`、`reviewer_link`、`review_loop`、`NullReviewer`、`ReviewMark`、`ReviewRound`、`AuditVerdict`、`overturned`、`ask_inject`、`review.layers`、五项 `agent_*` / `ai_countdown_s` 与四项阻塞配置。
3. **依赖：** `pyproject` 无 `reviewer` extra 与对应 package-data 条目；`websockets` 仅当核实无其他读方时删除，结论写进汇报。
4. **JUnit：** 每个检查点的 `<testsuite>` 数字（tests / failures / errors / skipped）与基线（main `f234032`：3340 / 2 / 0 / 77，失败为 `test_model_identity` 两个既有用例）相比，差异只来自被删用例，失败名单与基线一致。
5. **快照（P2、P3）：** 渲染快照 diff 单独列出；P2 只含审、推翻与 task 层 `human_note` 相关的删除；P3 只含 `human_note` 槽措辞与版本号变化。受影响的提示词单元预计为 `goal_table`、`task_table`、`harness_text`、`last_judge` 片段、`decide_action`（P2），`human_note` 片段及引用它的 `decompose`、`run_plan`（P3）；每个单元按 registry 规则升版本，具体号由执行方核实后汇报。
5a. **evals 兼容（P2）：** `evals/common/legacy_requests/` 不再 import 任何被删类型，旧数据集的解析测试照旧通过；`evals/dataset/` 下数据文件零改动。
5b. **trace（P2、P3）：** P2 后 `judge_verdict` 无 `audit`、`human_note`，`choose_verdict` 无 `human_note`；P3 后出现 `note_read` 事件且字段与第四节第 7 条一致。
6. **note 读口（P3）至少覆盖：** 空实现恒空；文件缺失、损坏、字段缺失、过期、范围或 id 不符都返回空且不抛异常；只在 `plan_run` 与 `plan_episode` 入口各读一次；run 范围 note 在这两个入口都可见、episode 范围只在对应 episode 可见；读到时落账且字段正确；规划轮数与不带 note 时一致；提示词版本号已更新；未配置邮箱路径时入口零等待。
7. **边界：** Companion 相关内容零新增；`pokemon_agent` 内不出现对 `companion` 的 import。
8. **零真实模型调用。**

## 七、已采纳的默认值与风险

- **号：** 905、906、907 分别给 P1、P2、P3，主 session 已于 2026-11-16 取号确认。
- **基线会变：** 验收数字以派工时 main 的实际 HEAD 与该 HEAD 上的全量 JUnit 为准，此处的 3340 / 2 / 0 / 77 是 11-14 的值。
- **intent 清单已过期的风险：** Companion intent 的删除清单写于 11-10，之后 L6–L9 改过 settings、trace 请求类型、prompt 注册表。执行方须对照派工时的 main 逐项核实每个符号与读方，清单外的发现只汇报。
- **提示词版本：** `human_note` 槽现有措辞是"对上一版规划的插话"，非阻塞后没有"上一版"；改写须新增提示词版本，不原地改旧版本。
- **共享文件：** `pyproject.toml`、`uv.lock`、`config.json`、`.github/workflows/ci.yml`、`pokemon_agent/prompt/registry.json` 都会被改；当前没有其他在途事项，立项时由主 session 复核冲突。`uv.lock` 只允许出现 `reviewer` extra 与 `websockets` 相关的删除，其他包版本不得变化，做不到就停。
- **主 session 看板：** "reviewer 入口 `_memory(url)` 超时不跟随 `--config`"一项随 P1 作废，由主 session 关闭。
- **Companion 一侧的接口依赖：** 本文第四节是 Companion 写 note 时要遵守的格式；邮箱目录归属与写端实现属于 Companion 项目，不在本轮。

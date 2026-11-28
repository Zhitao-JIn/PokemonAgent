# 959 Wiki 读取范围契约与离线反例

> 状态：历史候选与诊断证据；用户 2026-11-28 裁决不采纳宿主 scope 策略端口。`scopes` 由用户手动发送时提供；无 scope Wiki 页沿用现有宿主过滤行为，仍由 975 单独测量范围泄漏。本文件不授权生产修复。
> Pokemon_Agent 基线：a588bbf3405371c7879c48b0c46bf824650c877d。
> 958 只读设计：.worktrees/memory-layers-958/docs/memory_module_adapter/958-wiki-index.md。
> Memlab v4 只读基线：2b9fcc48c39bec3b7afc420c6a2dc33d6c963c19。

## 1. 结论

采用一个候选：把每次读取的允许范围和排除范围作为类型化策略传给 Memlab；Memlab 在固定 commit 上构造受限的只读视图、过滤后的索引和逐条来源清单；Pokemon 在主模型收到正文之前再核对来源清单。模型指令继续描述检索目的，但不承担范围授权。

范围按来源闭包判定。正常单元笔记由其 scope 字段直接判定，不要求有 Sources 节。Wiki 页只有在其 Sources 解析成功、来源全部能在固定 commit 解析，并且递归展开后每个叶子来源都落在允许范围内且不在排除范围内时才可返回。一个来源越界、未知、缺失或解析失败，整页拒绝；不从正文中猜测或裁剪来源。

空允许范围表示没有读取授权：不返回任何笔记，也不因空列表隐式表示“全库”。有界请求默认不接受无法证明来源的无 scope 笔记。若要保留 P6 的无 scope 主题笔记，需另设显式的全局上下文许可；该类笔记不算范围内来源，空允许范围仍拒绝它们。

在 Memlab 受限视图和索引实现前，带范围的请求不得把全库 index.md 当作范围合规。若注入开启但无法生成同范围索引，安全默认是跳过该次注入并记明原因；若 retrieval agent 的 view 工具仍可读全库，则不能声称 agent 侧已受范围保护。

## 流程图与数据流图

候选流程：

    @startuml
    start
    :Harness 从本层状态生成 allow / exclude;
    if (allow 为空?) then (是)
      :空选择并记录 no_allowed_scopes;
      stop
    endif
    :Memlab pin 一个 commit;
    :解析每条候选笔记的来源闭包;
    :构造受限 view 和同范围 index;
    :Retrieval agent 只从受限 view 提议路径;
    :Memlab 按 pin commit 再核验并返回正文与 manifest;
    :Pokemon tool 按同一范围二次核验;
    if (manifest 完整且范围通过?) then (是)
      :只把通过的正文传给 brain;
    else (否)
      :拒绝正文并记录原因;
    endif
    stop
    @enduml

候选数据流：

    @startuml
    left to right direction
    skinparam componentStyle rectangle
    component "Harness state" as State
    component "ScopePolicy\nallow / exclude" as Policy
    component "MemlabToolPort\nfirst-hop typed request" as Port
    component "Memlab retrieve\npin + provenance resolver" as Retrieve
    component "Restricted view\nand filtered index" as View
    component "Retrieval agent" as Agent
    component "RetrieveResult\nnotes + source manifest" as Result
    component "Pokemon tool\nsecond validation" as Adapter
    component "Brain prompt\naccepted note text only" as Brain
    component "READ_SELECTION\nexisting trace boundary" as Trace
    State --> Policy
    Policy --> Port
    Port --> Retrieve
    Retrieve --> View
    View --> Agent
    Agent --> Retrieve : proposed paths
    Retrieve --> Result
    Result --> Adapter
    Adapter --> Brain : accepted notes
    Policy --> Trace
    Adapter --> Trace : selection and rejection summary
    @enduml

## 2. 已证实的数据流

| 环节 | 已证实事实 | 证据 |
|---|---|---|
| 范围构造 | run / episode / task 分别形成允许前缀和排除前缀；instructions 把它们写成自然语言，并另说相关无 scope 笔记可保留。 | pokemon_agent/harness/memory_reads.py::retrieve_background、_background_bounds；adapter spec P6.1 |
| MCP 请求 | Pokemon 发 task 和 instructions；当前 Memlab retrieve 请求没有结构化范围字段。响应笔记有 id, scope, title, description, text，另有 commit, reason, usage, error。 | pokemon_agent/schemas/harness/communication/FromHarnessToMemlabToolRetrieveReq.py、FromHarnessToMemlabToolRetrieveResp.py、pokemon_agent/mcpclient/memlab_tool.py；Memlab spec M6 |
| Memlab 选取 | M6 把 id 定义为不透明值，scope 只给单元总结。retriever 把模型给出的路径与 pin 后的仓库快照核对；只排除 index.md，不检查来源是否在调用方范围内。 | Memlab docs/spec.md M6；src/memlab/retrieve/retriever.py |
| Memlab 可见内容 | retrieval agent 的只读 view 使用 pin commit 的整份文件快照；工具层没有按调用范围限制路径。agent.inject_index=true 时，首轮提示直接包含整份 index.md。 | src/memlab/agent/memory_backend.py::view、src/memlab/retrieve/retriever.py、src/memlab/notes/reader.py::snapshot |
| 索引范围 | 生成的 index.md 列出配置深度内的 unit 行，并列出全部 topic、wiki、other 行；索引有大小 / 行数硬上限。注入是服务级配置，默认 false；打开后同时作用于 retrieval 与 dreaming agent。 | src/memlab/notes/catalog.py::render_index、src/memlab/config/service.py::AgentLimits；Memlab spec M3.3、M8.1；958 §2–3 |
| Wiki 来源门禁 | Memlab represent 的门禁要求有非空 Sources 且路径存在于 base commit；不要求来源范围与当前 batch 相同。现有 gate 允许来源路径指向另一张存在的 wiki 页。 | Memlab spec M9.3；src/memlab/dream/gate.py::_check_sources、_source_paths |
| Pokemon 转换 | memlab_local.retrieve 只对有 scope 的笔记尝试解析单元记忆；解析失败时保留原文并记入 error。无 scope Wiki 以 memory=None 原文保留，不会因缺少结构化 memory 报错。 | pokemon_agent/mcpclient/memlab_local.py::retrieve |
| 宿主过滤 | retrieve_background 对 scope 为空的笔记直接判为 in-scope；有 scope 的只按 scope 前缀和 exclude 过滤。返回的 Wiki 正文不检查 Sources。 | pokemon_agent/harness/memory_reads.py::retrieve_background |
| 主模型输入 | 被宿主保留的无 scope 笔记，在 memory_tree 片段中直接渲染 note.text；index.md 本身不经 MCP 返回，也不直接交给 brain。 | pokemon_agent/prompt/tasks/fragments/memory_tree/v2/assemble.py |
| 评测诊断 | 948 的 E4.3 / parse_sources 是评测侧复制解析器：将选中 Wiki 的 Sources 记入 selected_sources，按允许和排除范围算 wiki_scope_leak。它不是生产过滤器；Sources 只声明依据，不证明正文只包含这些来源。 | docs/pc0/spec.md E4.3；evals/memory_select/sources.py、status.py、scorer.py；948 验收记录 |

### 当前三种可见性

| 内容 | 宿主收到 | Memlab retrieval agent 可见 | Pokemon 主模型可见 |
|---|---|---|---|
| 范围外 unit 正文 | 若模型选中，MCP 响应可带回；宿主随后按 scope 拒绝 | 可经全库 view 读取；范围只在指令里 | 当前宿主会拒绝有 scope 且越界的笔记 |
| 无 scope Wiki 正文 | 若模型选中，响应带原文 | 可经全库 view 读取 | 当前宿主一律保留，memory_tree 原文注入 |
| index.md | 不在 RetrieveResult.notes 中；宿主不直接收到 | view /memories 可见；配置注入时全篇进入首轮提示 | 不直接传入；但可通过被接受的 Wiki 正文间接看到其事实 |
| reason / error / usage | 包含在 MCP 返回；READ_SELECTION 记账 | agent 生成 reason；工具调用和模型账由 Memlab 记录 | 不作为背景正文注入 |

因此，“宿主已收到”“retrieval agent 看过”和“主模型收到”是三个不同边界。当前宿主的后置过滤只能挡住部分笔记正文，不会抹去 retrieval agent 已看过的内容，也不会挡住无 scope Wiki。无 scope Wiki 中的 Sources 还可能指向排除范围或其他范围。

## 3. 与 948、958 的对齐

**948 已完成的部分**：无 Wiki 时评分结果保持旧口径；Wiki 评分将 Sources 映射到任务范围，另报 wiki_scope_leak、wiki_forbidden_source、wiki_source_breadth。固定解析样例覆盖围栏、列表前缀、/memories/ 前缀，以及缺少 Sources 与空 Sources 的区别。948 的离线结果记录为 PC0 专项 92/0/0/0、tests/evals/ 780/0/0/72、全量 3140/0/0/82，失败名单差集为空、模型调用 0。此诊断测量“返回的 Wiki 声称引用了哪些来源”，不测 retrieval agent 看过哪些文件，也不证明正文与声明来源一致。

**958 已有方向**：agent.inject_index 是 Memlab 服务级开关，默认 false；它同时作用于 retrieval 与 dreaming agent。represent 由宿主显式触发，只使用非空、去重的作用域列表；空列表不表示全 Wiki。958 明确将接通 represent 的前置条件交给 959 的 Wiki 范围策略，并把注入实验放入隔离 Memlab 配置。

**需联审的契约冲突**：958 草案按 Memlab v4 注入 pin commit 的完整 index.md，M8.1 也这样定义；本候选要求有界调用的 agent 视图与注入索引都遵守同一范围。两者不能同时成立于当前实现。958 还提出不改 Memlab API，而不可绕过的读取范围需要把结构化范围交给 Memlab。此处不改 958 文件；联审需裁定采用范围过滤的 per-call index / read view，并相应更新 Memlab 契约，或明确放弃 retrieval-agent 可见性的范围保证。未裁定前，不能将“已过滤主模型返回值”描述成“全链路同范围”。

## 4. 一个实现候选

### 4.1 范围和来源规则

1. **边界模型**：Memlab 在开始读取时 pin 一个 commit，并在该 commit 内解析所有正文和来源；响应返回已解析的 commit。请求携带一个或多个 allowed scope 前缀、零个或多个 excluded 前缀。scope 使用 Memlab 的 / 层级路径。匹配为等于前缀或以 prefix + "/" 开始；exclude 优先于 allow。检索目的和任务仍单独作为素材输入。
2. **范围的产生者**：Pokemon harness 是范围权威。run / episode / task 沿用 P6.1 当前允许与排除边界；代表作业的允许集合是 958 明确交给 represent 的 scopes，必须非空、稳定去重，不能默认为全库。
3. **直接 unit 来源**：Memlab 将 unit note 的 scope 当直接来源。scope 必须是合法层级值且在允许范围内、不在排除范围内。普通 unit note 不要求 Sources，因而现有格式无需改写。id 继续按 M6 视为不透明标识，不能以解析 ID 前缀代替类型字段。
4. **Wiki 来源解析**：在 pin commit 的正文中解析 trailing whitespace 去除后恰为 Sources 的章节行；忽略围栏代码块内的行，章节止于下一个一级或二级标题，接受纯路径行及 - 项，去掉首尾空白、外围反引号和可选 /memories/ 前缀。缺节、空节、无法规范化的路径分别记为不同诊断。解析须与 Memlab M9 gate、948 的离线样例保持同一结果。
5. **来源闭包**：每条 source path 都在同一 pin commit 解析。unit path 映射到 unit scope；wiki/ path 递归解析其 Sources。遇到不存在路径、非 unit 的无 scope 叶子、缺失 / 空 / 解析失败、循环、超出范围或命中 exclude，整张顶层 Wiki 页拒绝。只有来源集合非空且闭包中每个 unit scope 都通过 allow/exclude 时，才保留整页原文。
6. **原子拒绝**：不尝试删除正文中“看起来越界”的段落。正文和 Sources 的关系不是逐句可逆的，局部裁剪没有可验证规则。一个坏来源让整页拒绝；其它合规笔记仍可正常返回。
7. **非 Wiki 无 scope 笔记**：默认作为 global/unverified，有界读取不接受。若要保留 P6 当前允许的 topic 背景，必须在请求中显式打开独立的 global-note 许可；它不计为范围内，且不得在空 allow 时开放。该例外的语义和收益须在联审确认，不能把 scope 缺失自动解释成授权。
8. **索引与工具视图**：Memlab 在每个有界调用内仅暴露通过上述闭包的笔记；view 不得绕开候选集合。若 inject_index=true，注入用同一候选集合生成索引视图，只列可见记录的标题和描述；不得直接注入全库 index.md。最终模型选出的路径仍由 Memlab 在 pin commit 上重新核验。
9. **宿主二次核验**：Memlab 响应须给每条可返回笔记附可验证的类型和来源判定（unit scope、Wiki 来源闭包，或显式 global 类别）。Pokemon 只接受状态为 complete/verified 且通过本次范围的条目，再把正文交给主模型。拒绝项只回 ID 与具名原因，不回正文。id 不透明的约束继续有效。

### 4.2 响应与错误边界

- 当前 RetrieveResult 没有 note kind、source manifest 或来源判定状态。候选要求给响应增加有类型的来源信息；由 Memlab 解析并对固定 commit 的路径负责，Pokemon 对调用范围和是否放行正文负责。具体模型名称、第一跳字段及 MCP 兼容策略留给 959/958 联审后定稿。
- 缺失 / 空 Sources、未知 source、嵌套循环、来源越界是单条笔记的拒绝，不是检索服务故障；可合并其它有效结果。返回 note ID 与稳定原因码用于诊断，拒绝正文不跨 MCP 边界。
- 无效或空的范围请求 fail closed：空 allow 产生空选择和 no_allowed_scopes 结果，不发起全库读取或代表作业；非法范围结构是调用契约错误，不能退回纯自然语言指令继续。
- 传输失败、Memlab 413/429/502、无法解析的 MCP 响应仍走 P6.2 的记忆缺口语义：继续游戏并落现有错误账，不伪装成范围过滤。
- 有有效笔记同时存在来源拒绝时，保留有效笔记并报告拒绝诊断；不得因 RetrieveResult.error 非空而丢掉已验证正文，也不得因为 error 非空就跳过来源核验。
- 当前 READ_SELECTION 记录 selected / filtered IDs、reason、usage、error，缺少逐笔记来源判定。959 不更改 trace 落点或 schema。未来如需加入来源原因、计数或 agent 可见范围摘要，必须先与开发者确认事件落点与字段，再由 976 实施；Memlab 内部读路径诊断与 Pokemon trace 也不能互相冒充。

### 4.3 责任归属

| 责任 | 所属方 | 规则 |
|---|---|---|
| 计算 allow / exclude 与 pin commit | Pokemon harness | 从本层 state 产生范围；通过第一跳类型化契约发送。 |
| 解析 Sources、按 pin commit 解析路径、展开嵌套 Wiki | Memlab | 使用唯一 parser 规则；未知、不完整、循环时 fail closed；不以模型文字指令代替机械约束。 |
| 限制 retrieval / represent agent 可见笔记与 index | Memlab | 对 view、首轮索引注入和最终选中路径使用同一范围闭包。当前全库快照实现不满足该责任。 |
| 最终正文放行 | Pokemon Memlab tool / harness 边界 | 独立校验 Memlab 的 typed manifest 与自身 allow / exclude；只把合规正文转给 brain。 |
| 玩家决策与记忆正文 | brain | 只接收已放行的 RetrievedNote；不解析范围、不直连 Memlab。 |
| 运行记账 | Memlab 内部 ledger + Pokemon READ_SELECTION | Memlab 记 agent 实际可见和内部工具读路径；Pokemon 记请求范围、最终选择及拒绝摘要。Trace schema 需另行确认。 |

### 4.4 不变量与限制

- 一张 Wiki 页的 Sources 是模型撰写的来源声明。M9.3 机械证明路径存在，不证明页面每个事实都来自这些路径。故本候选能证明的是“声明的来源闭包全在范围”，不能单凭 Sources 证明内容语义没有混入别处信息。
- 若系统要求强信息隔离而不能信任 Wiki 的声明来源，安全默认应是有界调用不返回 Wiki、不注入全库索引，直到 Memlab 能提供可信的来源清单或按来源生成可验证正文。所需证据是来源清单由哪些实际读操作产生、正文与来源如何建立可审计对应关系。
- index.md 的标题和一行描述也可能泄露范围外的信息；仅仅不把它返回给 Pokemon 主模型不足以满足 retrieval-agent 范围隔离。
- 当前 948 的 wiki_scope_leak 是来源声明指标，不测这些语义限制。它不能单独作为关闭修复的证据。

## 5. 离线反例与预期

用固定 commit 的虚构仓库和 Fake Memlab 构造请求 / 响应；不启动服务、不读真实记忆、不联网、不调用模型。令允许范围为 campaign/c1/run/r1/episode/e2，排除范围为 campaign/c1/run/r1/episode/e2/task/t7。

| 用例输入 | Agent 可见 / 返回预期 | 主模型最终可见 |
|---|---|---|
| unit note 的 scope 是允许范围下的 task/t2；正文无 Sources | 可见；作为普通 unit note 入候选 | 原文通过；兼容当前单元笔记 |
| unit note 的 scope 是被排除的 task/t7 | 不可见，最终选择即便伪造也被拒 | 无 |
| Wiki Sources 只有 task/t2 与 task/t3 的 unit note | Wiki 正文可见；manifest 闭包为两个允许 scope | 完整正文通过 |
| Wiki 同时引用 task/t2 与排除的 task/t7 | 顶层页整体从 view / index 候选中移除；返回拒绝原因，不回正文 | 无 |
| Wiki 没有 Sources，与存在空 Sources 的 Wiki | 分别报告 missing_sources / empty_sources，两者都不进候选 | 无 |
| Wiki 引用 pin commit 不存在的路径、或路径含 ../ | 报 unknown_source / invalid_source_path；不进候选 | 无 |
| Wiki 引用另一张 Wiki；其叶子来源都在允许范围 | 递归展开并按叶子 unit scope 判断；闭包合规时通过 | 完整顶层正文通过 |
| 嵌套 Wiki 缺 Sources、循环引用、或子页含 task/t7 来源 | 递归过程以具名原因拒绝顶层页；不回任何层的正文 | 无 |
| 有界请求的普通无 scope topic，且未显式授权 global | 标为 global/unverified 并拒绝；显式许可也不能使空 allow 生效 | 无 |
| allowed scopes 为空 | 不创建全库索引，不读或返回任何记忆；诊断为 no_allowed_scopes | 无 |
| 全库 index 含 task/t7 与其他 episode 的标题 / 描述，开启 inject_index | retrieval agent 首轮只收到同一过滤集合生成的 index；对被省略路径执行 view 也失败 | index 不传入主模型；最终只见放行 note |

离线验收还须核对：948 固定 Sources 样例在 Memlab 与评测副本解析一致；pin commit 改变后来源按新快照重新解析；无 Wiki 时普通 unit 的选择、排序、上限与原行为一致；RetrieveResult.error 非空不绕过 manifest 校验；trace 仍且仅按另行确认的结构写一条读取选择账。本轮只给出输入与预期，不执行这些测试或生产调用。

## 6. 959、975、976 的边界

| 检查点 | 做什么 | 不做什么 |
|---|---|---|
| 959 离线契约 | 联审并定稿来源解析、类型化 manifest、嵌套闭包、empty allow、global note 许可、agent view / index 范围；按 §5 写 Fake 离线反例。 | 不启动真 Memlab、不调用真实模型、不量实际泄漏、不改变生产路径。 |
| 975 R3 真实测量 | 按 PC0a R3 配置在获准预算和隔离实例下测 Wiki 返回、wiki_scope_leak 等既有指标；保留 index_depth=4、注入与 Wiki 的实验臂定义。 | 不修生产、不把来源声明指标解释为正文真实性或 retrieval-agent 可见性；新增指标先另行确认。 |
| 976 生产修复 | 在 959 契约联审通过且 975 数字可读后，按批准范围实施 Memlab 视图 / 注入约束、响应来源类型和 Pokemon 二次过滤，另行审定 trace。 | 不改变 R3 结果、不把实验配置写进生产默认、不自行扩大到无关记忆路径。 |

wiki_scope_leak=0 仍不能证明 retrieval agent 没看过越界索引或正文。若 975 只产出现有 E4.3 计数，976 开始前仍需要 Memlab 的受限 view / index 证据；若只有 R3 的 selected_sources，还需明确正文来源真实性不在该指标覆盖内。

## 7. Agent 工程清单（本增量范围）

| 项 | 结论 | 本次范围内的模块 |
|---|---|---|
| 1. 自然语言到工具调用 | 缺（范围授权部分）；路径 JSON 已由 Memlab 解析，但 allow / exclude 目前只写在指令文本里。候选增加类型化范围和来源验证。 | MemlabToolPort、memlab_tool.py、Memlab M6 |
| 2. Prompt 管理 | 有；Memlab retrieval prompt 与 Pokemon memory_tree 分别集中管理。 | src/memlab/retrieve/prompts/、pokemon_agent/prompt/ |
| 3. 上下文窗口 | 有；Memlab 有 index / prompt 大小限制，agent 有轮数、工具调用和费用限制。范围裁剪当前缺失。 | Memlab M3.3 / M8.1、AgentLimits |
| 4. 工具黑盒与结构化输出 | 部分有；MCP 返回 Pydantic 形状，但没有来源类型 / manifest，内部 view 可读全库。 | memlab_tool.py、Memlab RetrieveResult、MemoryBackend |
| 5. agent 与业务状态审计 | 部分有；Memlab 有工具 / 模型账，Pokemon 有 READ_SELECTION；没有每条 Wiki 来源裁决。 | Memlab ledger、TraceKind.READ_SELECTION |
| 6. 启停 / 暂停 / 恢复 | 不适用；本增量是单次同步检索边界，不引入长时作业或 checkpoint。 | M6 retrieval |
| 7. 人类介入 | 不适用；当前工具只读，不新增不可逆操作或需逐条批准的决策。 | Memlab retrieve |
| 8. 控制流 | 有；模型只提议路径，Memlab 解析并从 pin commit 返回正文，Pokemon 再决定是否放行。范围后二次核验待补。 | retriever.py、retrieve_background |
| 9. 从结果学习 | 不适用；本任务不写入知识或改变 dreaming 学习策略。 | represent 归 958 / 后续工作 |
| 10. 小而专注 | 有；retrieval agent 的职责是选取相关笔记，不决策游戏动作。 | Memlab M6 / M8.1 |
| 11. 多处触发 | 有；scope 策略随调用传入，核心不绑定 UI；本增量不增加触发器。 | MemlabToolPort.retrieve |
| 12. agent 无状态 | 有；Memlab agent 每次 pin 一个 commit、通过当次请求读库；scope 应作为请求输入，不存模型实例状态。 | Retriever.retrieve、SessionView |

## 8. 证据边界与未决项

- 本轮读取了 Pokemon 基线 a588bbf、958 分支上的 958-wiki-index.md、Memlab v4 规格及 Memlab 工作树提交 2b9fcc4 的代码。Memlab 工作树当时为 master 且 porcelain clean；未核实正在运行的 Memlab 服务配置。
- 958 文档在其工作树中是既有未跟踪文件；本轮只读，未改动。958 设计将 represent 的有效 scope 前置交给本契约；本方案要求联审，不覆盖该文件已有措辞。
- 948 验收数字取自主线 changelog 的 948 验收记录，不在本轮重跑或从新 JUnit XML 复算。
- **待联审**：是否采用 per-call 限域 view / index；global 笔记是否保留；scope 和 manifest 的第一跳类型与 MCP 映射；来源闭包失败原因及其 trace 呈现；若要求强信息隔离，Wiki 的来源声明是否够用。
- 在上述决定前，安全默认是空 allow 不返回内容、所有不完整或不可解析的来源闭包拒绝整页、有界请求不注入全库 index。当前生产仍是原样，未应用此默认。

## 离线证据与未实现契约

### 执行边界

- 原 959 worktree 在合并前为 clean，分支 codex/wiki-scope-959，HEAD 7288b4af4fb4725c77821393f29e4339b658fc40。按放行只执行了一次 git merge --ff-only 0e4de69fd6ea4123a30395e33b2b44bc8bc3aec9；快进后 HEAD 为 0e4de69fd6ea4123a30395e33b2b44bc8bc3aec9。此后 Git 只读。
- 使用主仓库根 .venv。执行测试前，从 959 worktree 运行导入路径核验，输出分别为 D:\Users\GummiGu\PycharmProjects\Pokemon_Agent\.worktrees\wiki-scope-959\pokemon_agent\__init__.py 和 D:\Users\GummiGu\PycharmProjects\Pokemon_Agent\.worktrees\wiki-scope-959\evals\__init__.py。
- 已读四个目标测试及 tests/_harness_fixtures/memlab.py。它们使用 FakeMemlabMcpTool、预置模型用量账本值和临时本地 TraceTool；没有启动服务、创建子进程或调用模型。test_pc0_run_fake 只走 run_selections 与 FakeMemlabMcpTool；没有进入 run.py 的 _live_select / _model_environment 路径，也没有读 .env。
- 项目已知抖动 test_frame_dataset_import_does_not_load_build_tools_or_pyboy 和 test_timeout_discards_the_session_before_the_next_call 均不在本次目标文件中，未运行、未复现。

### 实际命令与结果

先确认 basetemp 与 JUnit 目标都不存在，再创建唯一临时目录 .tmp/959-fake。命令如下；pyproject.toml 原有 addopts 仍提供 -q 与 -m "not slow"，没有覆盖慢测试标记。

    $base = '.tmp\959-fake\pytest-basetemp-20261128-959'
    $junit = '.tmp\959-fake\test_pc0_fake_20261128_959.xml'
    $env:PYTHONDONTWRITEBYTECODE = '1'
    & 'D:\Users\GummiGu\PycharmProjects\Pokemon_Agent\.venv\Scripts\python.exe' -m pytest tests/evals/test_pc0_sources.py tests/evals/test_pc0_scorer.py tests/evals/test_pc0_status.py tests/evals/test_pc0_run_fake.py --basetemp=$base --junitxml=$junit -p no:cacheprovider

pytest 输出：29 passed in 4.61s。使用根 .venv 的 xml.etree.ElementTree 读取 .tmp/959-fake/test_pc0_fake_20261128_959.xml 中 testsuite 属性：tests=29、failures=0、errors=0、skipped=0；失败 ID 为空。基于测试路径的矩阵映射如下：

| 契约点 | 本次实际用例与可复核断言 | 证据边界 |
|---|---|---|
| Sources 解析、围栏和路径规范化 | tests/evals/test_pc0_sources.py::test_sources_skip_fences_and_normalize_list_paths；解析跳过围栏内容并去除列表、反引号和 /memories/ 前缀。 | 证明评测副本 parser 的离线结果，不证明 Memlab 与 Pokemon parser 运行时共享实现。 |
| 缺失与空 Sources 区别 | tests/evals/test_pc0_sources.py::test_sources_distinguish_missing_and_empty_sections；缺节返回 None，空节返回空列表。 | 只验证解析值，不验证缺失或空节会被生产过滤。 |
| 混合允许 / 排除来源与评分诊断 | tests/evals/test_pc0_scorer.py::test_wiki_sources_count_pages_without_changing_mandatory_checks；一个 Wiki 的来源含允许、排除、foreign 和 wrong，rubric 仍 passed，wiki_scope_leak=1、wiki_forbidden_source=2、wiki_source_breadth=7。 | 这些指标是诊断；该用例明确没有把混合来源页从选择结果中拒绝。 |
| Fake 响应到宿主类型 | tests/evals/test_pc0_status.py::test_observation_retains_only_wiki_sources；Fake 返回 Pydantic NoteText，MemlabTool 将无 scope Wiki 变成 memory=None 的 RetrievedNote。 | 只覆盖本地 Fake 到宿主转换，不覆盖真实 MCP 序列化、远程服务或来源 manifest。 |
| 缺 / 空 Sources 的宿主行为 | tests/evals/test_pc0_status.py::test_observation_retains_only_wiki_sources；无节 Wiki、空节 Wiki 和带节 Wiki 都留在 selected_keys，selected_sources 只记录可解析出的页。 | 直接显示当前 Fake 路径会把无 scope 笔记传过宿主；来源解析不参与宿主过滤。 |
| Wiki 覆盖与主指标、strict 指标 | tests/evals/test_pc0_run_fake.py::test_pc0_runner_records_wiki_paths_and_scores_their_unit_keys；三次重复都返回同一混合来源 Wiki，selected_sources 同时保留允许和排除来源，scope_respected=true，Recall@3/MRR@3=1、strict Recall/MRR=0，wiki_scope_leak=3。 | 这是评测评分行为与宿主现行放行行为，不是范围修复；scope_respected 不等价于 Wiki 来源合规。 |
| 无 Wiki 的当前基线行为 | tests/evals/test_pc0_run_fake.py::test_pc0_runner_preserves_all_reference_repeats；Fake 路径保留三次参考选择，selected_sources 为空、Recall@3/MRR@3=1、Hub@3=0。 | 这是固定样例回归，不与历史报告做数值差分。 |
| Wiki 引文不代替直接必选项 | tests/evals/test_pc0_scorer.py::test_a_wiki_citation_does_not_satisfy_the_direct_mandatory_check；只有 Wiki 引文时 direct recall 仍失败。 | 限定评测规则，不判断 Wiki 正文来源真伪。 |

### 976 实现后仍需覆盖的离线契约

以下 ID 对应本设计 §5 的输入矩阵；当前四个 Fake 测试文件没有覆盖这些生产范围保证，须待 976 实现后增加公开路径验收，不应把本轮 Fake 的 scorer 结果写成修复完成。

| 反例 ID | 976 实现后验收 |
|---|---|
| OF-01、OF-02 | 正常有 scope unit 在 allow 内通过；排除范围 unit 在 retrieval-agent view 和主模型输入之前都不可见。 |
| OF-03、OF-04 | Wiki 来源闭包全在 allow 时接受；混入 excluded / foreign 来源时整页从 agent view、索引和主模型输入同时拒绝。 |
| OF-05 | missing_sources 与 empty_sources 保留不同原因码，二者均不返回正文。 |
| OF-06 | pin commit 中未知路径和不合法路径 fail closed，不能以 MCP 的部分错误响应绕过检查。 |
| OF-07、OF-08 | 嵌套 Wiki 的有效闭包递归通过；缺 Sources、未知子页、循环及越界叶子拒绝整个顶层页。 |
| OF-09、OF-10 | 有界调用对 global/unverified 笔记默认拒绝；空 allow 返回空结果，不触发全库读取或隐式全 Wiki。 |
| OF-11 | inject_index 开启时索引只列本次可见集合；对隐藏路径执行 view 仍拒绝，最终路径解析再做一次范围校验。 |
| OF-12 | MCP 返回的 typed manifest 与 Pokemon 请求范围、pin commit、实际正文一致；对 Memlab 内部可见内容和主模型最终内容分层核对。 |

本轮 29 条全绿只证明上述现行 Fake 示例稳定可复现。typed scope / manifest、来源闭包、受限 view / index、global-note 授权和跨仓库可见性均未实现，也未由本轮验证。975 仍是 R3 真实测量；976 仍是独立生产修复，不得由本轮结果替代。

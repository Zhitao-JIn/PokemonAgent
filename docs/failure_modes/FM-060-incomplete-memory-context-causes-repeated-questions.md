# FM-060 历史对话未完整进入决策上下文导致重复询问

- 整理日期：2026-10-31（Europe/Berlin）
- 分类：M 记忆·上下文与收尾 / 记忆/决策上下文
- 状态：Run 1 中观察到重复询问；是否由记忆缺失造成，尚待沿数据链核验
- 适用边界：重复动作是症状，不单独证明 memory expand 出错；也可能是摘要丢失细节、上下文装配/提示渲染遗漏，或模型没有利用已收到的信息。

## 现象

模型在同一房间反复与 NPC 对话，已获得的信息没有明显变化，却再次发起相同询问。Run 1 trace 中存在重复交互；需要将重复轮次与对应对话、ActMemory 和模型输入逐步对齐，才能判断具体断点。

## 当前记忆链路

- 同一个 task 内，task perceive 通过 `task_id` 读取全部 ActMemory，展开后写入 `task_ctx.working_set`；代码断言展开 ID 与索引 ID 完全一致。task choose/judge 使用这份工作集。
- task 之间的历史经 TaskMemory 蒸馏；episode perceive 读取本 episode 的 TaskMemory，不直接读取原始 ActMemory。蒸馏若省略“已问过、没有新信息”，上层就看不到该细节。
- task background 会筛选同 episode、同目标身份的旧 TaskMemory，并由 selector 选择展开；progressive 模式还受最大轮数和最大 ID 数限制。候选记录不保证全部进入上下文。

因此“memory 不完整”至少有四个可能位置：源 ActMemory 未写入；索引/作用域未选中；TaskMemory 蒸馏丢失关键对话；记录虽展开但没有进入 brain 请求或最终 prompt。也存在另一种情况：prompt 已完整包含此前对话，模型仍重复询问，此时根因是决策未遵循上下文。

## 机制核对：目录、expand 与 choose

本节按当前代码核对 `index → selector → expand → choose prompt`，避免把“selector 看过摘要”误认为“choose 看过所有摘要”。

1. **目录由 memory `index` 返回。** `MemoryIndexRow` 对 task / episode / run 行带 `goal`、`summary`、`index`（headline、keys、evidence）、层级 ID、`has_detail` 等字段。Act 行没有摘要，`index` 为空。`memory/recall.py::index()` 从已存的相应记忆构造这些行。
2. **selector 的确能看到候选行的目录摘要。** `harness/memory_reads.py::read_background()` 把候选行映射为 `CatalogEntry{id, kind, goal, headline, keys, summary}`，交给 `select_expansion`。selector prompt 会序列化并展示整个本轮 catalog。fixed 模式一次展示筛选后的候选；progressive 模式每轮展示当前可展开行，展开父记录后才读取并展示其子目录。它因此能按目录摘要选 ID。
3. **`expand(ids)` 不接收或返回目录行。** memory 的 `expand` 只按 ID 返回完整 recall item（`kind`、`uuid`、`content`、`payload`）及 missing IDs。Task 的 payload 本身有 `summary`、`index` 等字段；expand 返回的不是“目录摘要 + 正文”双层对象，也不会附带其他未选记录的目录行。对 run / episode，`content` 是 markdown 正文，payload 含其结构化摘要字段。
4. **choose 收到的是已展开记录形成的背景，不是 selector 的原目录。** `read_background()` 最终只返回被展开且成功返回的 items；task perceive 将这些 TaskMemory 放入 `task_ctx.background`。decide_action 的 `TaskBackground` / prompt 区块由这份列表渲染。未被 selector 选择展开的候选行及其摘要，在当前代码中没有传到 choose 的输入或 prompt。choose 可见的 `INDEX` 区块是已展开背景记录的索引渲染，不是完整候选目录。
5. **当前 task 的原始动作历史是另一条输入。** task perceive 会按当前 `task_id` 读出全部 ActMemory 放入 working set；choose 的 `HISTORY` 区块渲染这组当前 task 记录。跨 task 的重复对话要依赖 TaskMemory 蒸馏/背景选择，不能从当前 task 的 ActMemory working set 自动看到旧 task 的逐步记录。

所以，对“把目录和目录摘要一起展示给 brain，让 choose 也能访问”的判断是：**selector 已经有这份目录输入；choose 还没有未展开候选的目录视图。** expand 不是丢掉自身摘要，而是只针对已选 ID 返回记录；缺口在于完整候选目录没有沿背景链路传到 choose。若讨论要补这一层，应保留目录字段为客观、可追溯的信息，并与展开正文分开呈现；摘要正文仍允许受格式约束的语义概括，不能把客观目录字段误当成完整正文替代品。

## 设计决定

Memory 只保存客观记录：观察到的对话原文、动作、时间/步号、对象与可观测状态变化。Index 可以保存这些记录的身份、时间、对象、地点、关联 ID 和中性摘要，但不写“无新信息”“未生效”“已确认”等带判断的结论，也不写建议下一步或停止条件。是否重复、信息是否变化、应该采取什么行动，由 brain 根据目标、当前观察和客观历史自行判断。

这项决定避免把一次性的解释写成跨情境规则。若需要记录判断性结论，必须有独立的明确契约与来源，不能伪装成 ActMemory 或 index 中的客观事实。

## 定位方法

对重复询问发生的 task/step，依次比对：

1. `WRITE_ACT_MEMORY` 中是否保存 NPC 对话及其结果。
2. `READ_ACT_MEMORY.refs` 是否包含该 ActMemory；同 task 的 index / expand 是否返回完整记录。
3. 跨 task 时，旧 TaskMemory 是否保留“已询问且没有新信息”；background 的候选、selector 选择和 expand 是否包含它。
4. `choose` brain 请求与渲染后的模型 prompt 是否实际包含这条记录。

若第 1–3 步缺失，是记忆写入/检索/蒸馏完整性问题；第 4 步缺失，是上下文装配或渲染问题；若 prompt 已包含完整证据，则不能继续称为 memory 缺失，应转查模型是否识别并遵循重复信息。

## 验收边界

在同一重复对话样本上保存上述每一层的 ID 与正文证据。只有当已知对话在模型请求中可见且仍重复时，才把结果归为“模型未利用记忆”；只有找到第一个丢失记录的层，才把根因归为对应 memory 链路。

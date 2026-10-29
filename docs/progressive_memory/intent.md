# intent —— 渐进记忆：规划先看目录，按需展开

> 流程位置：**intent.md**（2026-10-29，已确认；取代 ROADMAP B15 的"未定"清单）→ spec（同目录，700）→ 实现。
> 关联：`docs/memory_read_unify/intent.md`（统一读取，712–717 的总意图，本文的前置）；`docs/step_observation/spec.md`（D9、D10、D18、D19：事实与索引的分工）；`docs/eval/long_tasks/intent.md`（探索与复用两个任务）；ROADMAP B15、B16、F13。

## 一、一句话

规划读取**背景**记忆时，不再一次灌入全部历史，而是先读一份**目录**（每条记录的标题 `headline`、关键词 `keys`、摘要与层级关系），由 brain 从中选出少量节点展开，必要时沿指针逐层下钻，下钻到 task 层为止；原始事实只在 task 层。**固定策略（全展开）仍是默认与兜底。**

## 二、为什么

1. **全读随规模失效**：背景读取（过往 run、同目标的其他局、同目标的此前 task）现在一次取全，记忆一多上下文就撑满，而且大多数条目与当前目标无关。
2. **摘要会丢线索**：上层摘要只基于下层的 `headline` 与 `keys` 写（D18），一次性线索（例如某个人物的指引）可能在 task→episode→run 的传递中丢失（B16 挂着没答）。渐进读取能否找回它，是这项工作要用评测回答的核心问题。**找不回也可接受，固定策略兜底。**
3. **长期任务需要"带着过往经验起跑"**（F13、长期任务二）：任务二要找到的关键信息只在任务一的记忆里，而且要能在数百条记录里被找到。

## 三、记忆结构（已定，依据 step_observation spec）

| 层 | 事实 `facts` | 索引 `index`（headline、keys、evidence） | 解读（LLM） | 指针 `pointers` |
|---|---|---|---|---|
| task | **有**（机械，不截断） | 有（LLM，同次调用产出；机械兜底与空章为空） | 有 | 步号区间（机械） |
| episode | **无** | 有（LLM，基于各 task 的 headline 与 keys 写） | 有 | 指向各 task（机械） |
| run | **无** | 有（LLM，基于各 episode 的 headline 与 keys 写） | 有 | 指向各 episode（机械） |

**事实不向上拼接**（D9）：展开路径是 目录（index）→ 指针（pointers）→ task 的 facts。

## 四、要做什么

1. **读取收敛（713，前置）**：memory 服务端的 `index(scope)`、`expand(ids)`，run、episode 幂等写入；brain 的 `select_expansion` 方法与**固定实现**；三层读取分成"工作集"（全读，不经选择）与"背景"（经选择）两种。
2. **渐进实现（700，本文）**：`select_expansion` 的渐进实现（提示词、`models.retrieve` 位置）；背景读取沿指针下钻；预算（轮数与每轮条数）、终止与失败不挡路；trace 账（`SELECT_EXPANSION_CALL`、`READ_SELECTION`、`READ_EXPANSION`）。
3. **消融（之后，用户定时间）**：同一份任务二样本，固定策略与渐进策略各用各自冻结的种子对照。

## 五、不做

- **不改写入格式**。如果评测证明 `headline`/`keys` 不够用，那是单独的立项，并且会使种子重冻。
- **不展开到原始观察**：最细到 task 的 `facts`；画面与逐键观察不进入规划读取。
- **不改 `decide_action`**：渐进只发生在三个背景读取点；各层的工作集永远全读。
- **不做知识库的渐进展开**。
- **没有字符数与 token 数上限，不截断**；预算只按轮数与每轮展开条数计。
- **不做独立的 memoryer 进程，不用 pydantic-ai**。
- **本期不跑评测**。

## 六、成功的样子

- 同一份种子下，任务二的渐进读取能在**不读全部记忆**的前提下，展开到与目标相关的节点，并拿到能支撑结论的 `facts`；做不到时固定策略兜底，且有数据说明差在哪。
- 展开的轮数与条数在预算之内，任何失败或超时都不让规划中断，带着已展开的内容继续。
- trace 能回答：为什么展开了这个节点、展开前目录里有什么、哪一轮开始没有新信息。

## 七、已定的决策

| 编号 | 结论 |
|---|---|
| Q1 | **没有 K 局规则**。`brain_scope` 已明确不设 L0 条数上限，代码里也没有；固定策略读本 run 全部 episode，量由 `max_episodes`（默认 10）约束。ROADMAP B15 与上一版里"现行规则 K 局"是陈旧口径 |
| Q2 | 预算：每个背景读取点最多 **2 轮**，每轮最多展开 **2 条**（配置 `loop.memory_expansion_max_rounds`、`loop.memory_expansion_max_ids`）；**没有字符预算** |
| Q3 | 检索单元的模型：配置位置 `models.retrieve`，缺省沿用 `models.plan` |
| Q4 | task 的 `facts` 很大时：不截断，原样返回 |
| Q5 | 空章在目录里标 `has_detail=false`（713a 已做），不因此被展开 |
| Q6 | task 层 `index` 在正常路径上**有值**（摘要器的 `index` 经 `TaskMemory` 组装带入）；机械兜底与空章为空 `MemoryIndex()`，因此目录里这类行没有 `headline` |
| Q7 | 标题质量：`headline`、`keys` 写得差时检索会失败——由消融测出，不先假设 |

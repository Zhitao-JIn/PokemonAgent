# 交接：记忆读取路径的分层精简（待讨论，未决策）

> **已被取代（2026-10-29）**：讨论已完成，结论见 `docs/memory_read_unify/intent.md`；本文留作讨论前的事实记录。


> 给接手讨论的会话。目标：把节点流程里的记忆读取**一层一层**精简，每层先讨论、定决策，再动代码。当前**没有任何代码改动**，只有讨论。
> 决策人：用户。讨论语言：中文。讨论时请先给结论，再给依据，控制篇幅（用户在手机上看）。
> 相关文档：`docs/memory_view/spec.md`（711，读取视图接口，待派发）、`docs/progressive_memory/intent.md` 与 `spec.md`（渐进记忆，待派发）、`docs/step_observation/spec.md`（记录结构的依据，D9、D10、D18、D19）。

## 一、已核实的事实

### 1. 节点与读取函数

**run 图**：
- `perceive` → `read_plan_context`：`_read_details`（`run_id`，全部 episode 记录）、`_read_run_index`（`runs=all`，全部 run 记录）；另有 `retrieve_run_knowledge`（知识，按问题）。
- `store_run_memory`：先 `recall(runs=all)` 查是否已有本 run，再 `memorize` 写 run 记录。
- `plan_run`：只消费 `plan_ctx`，不查库。

**episode 图**：
- `perceive`：`retrieve_task_memories`（`episode_id`，装入 `ep_ctx.task_memories`）→ `retrieve_episode_index`（`run_id` + `goal_id`，去掉本局）→ `retrieve_knowledge_semantic_memory`（知识）→ `merge_retrieval`。
- `act` → `dispatch_task` → `_task_index`：**不查库**，只过滤 `ep_ctx.task_memories`。
- `episode_done`：`leave_chapter` 先 `recall(episode_id)` 查本局是否已有记录（若无则写空章），`summarize_episode` 写 episode 记录。

**task 图**：
- `perceive`：`store_step_episode_memory`（写 act 记录，不读）→ `retrieve_act_memories`（`episode_id`，ActMemory）。
- `plan_task`：只消费 `state.task_index`，不查库。
- `task_done`：`summarize_task` 或 `mechanical` 写 task 记录，不读。

### 2. 记录结构（已定，见 step_observation spec D9、D10、D18）

- **task**：`facts`（机械，从观察序列摘出，不截断）+ 解读（LLM）+ `index`（LLM：headline、keys、evidence）+ `pointers`（步号区间）。
- **episode**：解读（LLM）+ `index`（LLM，基于本局各 task 的 headline 与 keys 写）+ `pointers`（指向 task）。**无 facts**。
- **run**：解读 + `index` + `pointers`（指向 episode）。**无 facts**。
- 上层**不带原始观察**，只带下层的 headline、keys 与 goal。

### 3. 对外接口（MCP）

- `recall(query, conditions, limit)`：融合排序；`conditions` 只放 `episode_id`、`run_id`、`goal_id`、`runs=all`。
- `memorize(records)`：按 kind 写入。**只对 knowledge 做判重**（topic 加正文逐字相同），run、episode、task、act 不判重。
- `health`：HTTP 探活。

### 4. 疑似遗留（待核实）

`pokemon_agent/schemas/harness/communication/` 下的 `FromHarnessToMemoryToolQuery*`（5 个）与 `Store*`（4 个）：MCP 服务端没有对应的 tool。各有一处非信封文件引用，**是导出还是调用，待核实**。

## 二、待核实（讨论前先查清）

1. `begin`、`review_and_judge`（run、episode、task 三层）、`plan_episode`、`run_done`：是否读库，未逐行确认。
2. `summarize_run`、`summarize_episode`、`summarize_task`：素材是否全部来自 state，未确认。
3. `retrieve_task_memories` 装入的 `ep_ctx.task_memories`，除了 `_task_index`，还被哪些节点用（这决定它能不能删）。
4. 上面"疑似遗留"的 9 个 Query、Store 信封是否真的没有调用方。

## 三、分层精简的思路（待讨论，未决策）

按层做，每层先定决策再动代码。顺序：**run 层 → episode 层 → task 层 → 知识（不在本次范围）**。

### 第一层：run（`read_plan_context`、`store_run_memory`）

问题：
- `_read_details` 读本 run 的全部 episode 正文，规划时真的需要全文吗？还是只需要 episode 索引行？
- `store_run_memory` 的去重检查（`recall`）是否可以移到 `memorize` 里，做成按 `run_id` 的幂等写入？这样写路径就不用读库。**注意**：`memorize` 目前只对 knowledge 判重，要改它的规则，需要决定。
- `_read_run_index` 读全部过往 run，在渐进记忆之前是否要保留？

### 第二层：episode（`retrieve_task_memories`、`retrieve_episode_index`、`leave_chapter`）

问题：
- `retrieve_task_memories` 装的 task 记录，`_task_index` 只用于派发。派发时真正需要的是 task 的索引行还是全文？
- `retrieve_episode_index` 与 `_read_details` 读的是同一批 episode 记录，只是条件不同（`goal_id` 与 `run_id`）。能否合并成一个读取，由调用方决定展示什么？
- `leave_chapter` 的存在性检查，能否由 `memorize` 的幂等写入替代？

### 第三层：task（`retrieve_act_memories`）

问题：
- act 记录只在本 task 的决策上下文里用，是否需要单独的读取函数，还是并入 task 层？
- 逐步观察（ActMemory）的上下文窗口如何控制？

### 公共问题（贯穿三层）

- **K 局规则**：B8 的 L0 规则是"保留最近 K 局详情"，现在的读取没有 K 局限制。精简时要不要引入它？（这关系到渐进记忆的 Q1，见 `docs/progressive_memory/intent.md` 第七节。）
- **读取条件的种类**：现在有 `run_id`、`episode_id`、`goal_id`、`runs=all` 四种，能不能收敛？
- **命名**：`*_index` 指的是"放在 index 槽里的完整记录"，`*_memories` 也是记录。建议按数据角色命名（run 记录、episode 记录、task 记录、act 记录），不再用 "index" 指代记录列表；"index" 只留给 MCP 目录行与 `MemoryIndex` 字段。

## 四、已有的约束（不要违反）

- AGENTS.md：memory 只存取，不做语义判断；记录写入格式不随意改动（种子依赖它）。
- 710（执行方玩任务一造种子）要用 `FullIndexView`，即"全读"行为，所以精简不能改变全读的结果，除非先确认对种子生成没有影响。
- 评测放在最后，精简阶段不跑评测。

## 五、讨论的产出

每层结束时，产出四件事：
1. 决策（每个问题的答案）；
2. 对应的 spec 修改（只改文字，不改代码）；
3. 允许范围（哪些文件会动）；
4. 验收方式（金标测试：改动前后同一份数据的读取结果逐条相同）。

全部层讨论完之后，再把结果合并回 711 的 spec 和渐进记忆的 spec。

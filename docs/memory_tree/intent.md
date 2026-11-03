# intent —— 背景记忆：三层统一读"同级单元树"，逐层展开，部分展开地渲染

> 流程位置：**intent.md**（待确认）→ spec → plan → 落码
> 配套：`docs/memory_tree/spec.md`
> 关联：`pokemon_agent/harness/memory_reads.py`、
> `pokemon_agent/harness/task/perceive/retrieve_task_background.py`、
> `pokemon_agent/harness/episode/perceive/retrieve_episode_index.py`、
> `pokemon_agent/harness/run/perceive/read_plan_context.py`、
> `pokemon_agent/schemas/memory/datastore/index_row.py`、
> `pokemon_agent/prompt/tasks/fragments/memory_records/`、
> `pokemon_agent/prompt/tasks/decide_action/`（`Block.INDEX`）、`pokemon_agent/prompt/tasks/judge_success/`、
> `docs/brain_scope/intent.md`（本文取代其中 L1、L2 背景索引两行）
> 本文只写最终意图；字段、函数、数值与实施顺序归 spec。

---

## 一、一句话意图

每一层调用开局，拿到一棵**排除了当前单元的记忆树**：根是同一父单元下此前全部同级单元，
不再按目标身份（goal id）过滤。树逐层展开：**只有被选中的节点完全展开，它的子节点仍以索引行呈现**。
三层使用同一种读法、同一种渲染，生成者与 judge 读同一棵树。本文要定的是"部分展开程度因分支而异的树"怎么渲染。

| 层 | 当前单元 | 树的根（此前全部同级） | 根的子节点 | 现状 |
|---|---|---|---|---|
| task（choose / judge·L2） | task | 本 episode 内此前全部 task | 无（act 不入树） | 按 `task_goal_id` 相同过滤 → **去掉** |
| episode（decompose / judge·L1） | episode | 本 run 内此前全部 episode | task | 按 `episode_goal_id` 相同过滤 → **去掉** |
| run（plan·L0 / judge·L0） | run | 本 campaign 内此前全部 run | episode，再下是 task | 本来就不按目标过滤，不变 |

## 二、为什么这样改

现场（`mid_buy_and_cure_poison`，v13，trace 目录 `.tmp/mid_smoke_20261103_desc_v13_run2`）：

1. choose 在同一格对同一个人反复按 `a`，每次只得到同一句 "No! POTIONs are all sold out."，12 步预算耗尽；
   重规划后的 task2、task3 又回到同一格、对同一个人按 `a`。
2. task1 结束时落下的 TaskMemory 是准确的：一行索引写明"对话只得到售罄台词，买卖菜单未出现，
   叠加层在 dialog 与 none 之间循环，预算耗尽"；`failure_points` 与 `reusable_patterns` 也都写对了。
3. 这些记忆**只有 decompose 读得到**（episode 层按 `episode_id` 取本局全部 TaskMemory）。
   choose 的背景按 `task_goal_id` 相等过滤，而重规划会生成新目标、编新 id（t1 → t9 → t10 → t12），
   task1 在 task2 眼里是"别的目标"，被过滤掉，背景为空。
4. 按目标身份过滤的假设是"同一个目标之下才会有此前几次尝试"。planner 失败后几乎总是改写目标
   （prompt 也规定内容变更须放弃旧条目并新增），该假设不成立；episode 层的 L1 目标同理。
5. 渲染这一环也是断的：记忆本来就是树（索引行带 `kind`、`parent_id`、`child_count`），
   但现在展开项被拉成平铺列表，层级与父子关系丢失；task 层另附一份只含根的目录，episode 与 run 层没有目录。
   "某些分支展开、某些不展开"没有地方表达。

## 三、树与渲染

**树**：根为此前全部同级单元，不含当前单元自己；子节点为其下一级（task 的子节点 act 不入树）。
范围只由父单元身份界定（task：`episode_id`；episode：`run_id`；run：`campaign_id`），不看目标文本与目标 id。
成功、失败、异常终止的单元一律纳入；成败只认来源章，不认正文。

**节点两种状态**：
- **折叠**（默认）：一行。内容为单元身份、目标、**成败、终止类别、规模（步数等）**、headline / keys / evidence。
  有子节点时在行尾标明子节点个数。
- **展开**（被选中）：该节点的一行之后，加上它的**正文**（摘要及蒸馏要点，如 `failure_points`、`reusable_patterns`），
  再缩进列出它的**直接子节点，全部以折叠行呈现**。子节点本身不自动展开。

**展开如何发生**：
- 配置模式为渐进展开（progressive）：由选择器逐轮从"当前可展开的节点"中挑选，整棵树展开的节点总数不超过该层的上限（`max_expanded`），至多 `max_rounds` 轮；
  上限**按层设置**，在 `config.json` 的 `loop` 节：task 层 `max_expanded=3`、`max_rounds=2`；episode 层 4、3；run 层 5、4。
- 只有被选中的节点展开；父节点未展开时，其子节点不可见，必须先展开父节点，才能在后续轮次选它的子节点。
- 每个单元开局读一次，单元内保持不变。

**渲染**：
- 一个共享的渲染片段负责整棵树：缩进表示深度，同级沿用服务端 `index` 返回的固定顺序（task 按 `total_acts`，episode / run 按 id 的自然序）。
- 三层、以及同一层的生成者与 judge 共用该片段，prompt 里只有一个树块；
  不再并存"展开项"与"目录"两条通道。
- 树不含当前单元自己；也不附图、不读 ActMemory。

## 四、读口与配置

- 合并为一个读口，建议名 `read_prior_siblings`：返回上述部分展开的树（节点：索引行、是否展开、正文、子节点）。
  取代 `read_background` 与 `read_background_with_directory`，旧名全部删除，调用点与测试同步。
- choose / judge 等请求里的 `task_background` 保留字段名、类型改为树节点列表；`task_directory` 删除（并入树，不再单列一路）。
- `loop.memory_expansion` 改为渐进展开，并删除 `fixed` 分支与该开关；
  展开参数改为按层：每层 `max_expanded`（展开节点总数上限）与 `max_rounds`；原 `memory_expansion_max_ids` 删除，
  每轮可选的个数 = 该层剩余额度。
- `purpose` 字符串（`task.background` 等）、trace 账名、`task_ctx.background` 等字段名**不动**，
  避免牵动 trace 与 checkpoint 契约。新名字是建议名，spec 阶段可调整。
- episode 层读取后的"背景必须同 run、同 goal"断言随之去掉，只保留"同 run"；
  `EpisodeMemory` 的 `goal_id` 字段不再参与过滤（字段本身不动）。

## 五、记忆侧改动

折叠行需要成败、终止类别与规模，而索引行目前没有这些字段：

- 索引行增加来源章中的终止类别与规模字段（成败由终止类别推出，不另存）；
  各级具体字段由 spec 定。
- 新增字段为必填、不给默认值。索引行由服务端按已存记忆**现算**，新字段全部取自已有记忆字段，
  不改任何已存记忆文件，所以无需删除或迁移旧记忆。

## 六、与 brain_scope 的关系

`docs/brain_scope/intent.md` 把 L1 的背景定义为"本 run 内同一个 L1 goal 的其他 episode，按 `(run_id, goal_id)` 绑定"，
把 L2 的背景定义为"本 episode 内目标文本与当前 task 相同的此前 task"。
本文将两者都改为"同一父单元下此前全部同级单元"，三层同构。L0 范围不变，渲染并入同一棵树。
落码前，brain_scope 的 intent 与 spec 中相应表格行、细则按最终版同步修改，不留修订历史。

## 七、明确不做

- **不改任何机械判定**：`detect_stall`、`act_stall_limit`、预算、终止语义均不动。
- **不新增"已尝试台账"**或任何新的统计 / 提示块。
- **不改 decompose**：不要求它复用 goal id，不改状态表的 `updates` / `new_items` 语义。
- **不改 TaskMemory / EpisodeMemory / RunMemory 的正文字段**，不改摘要的写法。
- **不跨父单元**放宽范围：task 不读别的 episode 的 task，episode 不读别的 run 的 episode。
- 不让 act 进入树，不为展开节点附图。
- 不对记忆内容做归因，不加"应换一个"之类的建议文字。

## 八、风险与边界

- **token**：折叠行数量受父单元内此前同级单元数约束；展开节点至多该层的 `max_expanded` 个（task 3、episode 4、run 5），
  每个展开节点另带其子节点折叠行。
- **选择器调用**：每个单元开局，在有可展开节点时最多 `max_rounds` 次选择器调用；
  从原来 task 层的 `fixed` 模式变为 `progressive` 后，调用数与每次候选规模会变化，需实测。
- **缓存**：树在单元开局读取一次，单元内不变，历史前缀的追加性质不受影响；
  各使用方的 prompt 各升一版，经 `prompt_layout` 保持块顺序。
- **子节点的取法（已核对）**：memory 服务的 `index(scope)` 只返回**直接子级**
  （`campaign_id → run`、`run_id → episode`、`episode_id → task`、`task_id → act`），
  所以按 `run_id` / `episode_id` 取子行得到的就是 episode / task，父子关系正确。
  现有 `_child_rows` 里 `kind != "act"` 的过滤多余，随读口合并删除。
- **子节点个数的来源**：episode / run 行的 `child_count` 是 `len(pointers)`，task 行不填；
  折叠行上的"子项 n 个"取哪个数，spec 阶段定（以实际子行数为准，不用 pointers 长度代替）。
- episode 层放宽对 mid 样本无可见变化（一个 run 只有一个 episode），只影响多 episode 的长期任务，需在那里单独观察。
- 同目标重试与不同目标的先前单元不再区分，以同一方式呈现。

## 九、验收要点

1. **task 层范围。** 同一 episode 内，task A 失败、task B 目标文本与 id 均不同：
   B 的 choose 与 judge 请求里应带有 A 的折叠行，含"未成功""12 键""预算耗尽"；不含 B 自己；不含其他 episode 的 task。
2. **episode 层范围。** 同一 run 内，episode 甲、乙目标不同：乙的 decompose 与 judge·L1 带有甲；
   不含乙自己；不含其他 run 的 episode。
3. **run 层不变。** 现有范围与测试保持。
4. **展开语义。** 被选中的节点展开：有正文，子节点以折叠行缩进列出；未被选中的节点只有一行；
   父节点未展开时看不到子节点；被选中的子节点在后续轮次可展开。
5. **渲染确定。** 同样的树和展开集合，渲染文字逐字节相同；同级顺序固定；单元内多步之间该块内容不变。
6. **单通道。** prompt 里只有一个树块，不再出现并存的"展开项"与"目录"；其余块与旧版逐字节一致。
7. **清理。** 仓库内不再出现 `read_background_with_directory`，`read_background` 按新名替换，`fixed` 分支与开关已删（含测试）。
8. **回放。** 取 `v13_run2` 的 trace：task2 第 1 步的 choose 请求带有 task1 的折叠行。
9. **真实模型对照**（可选）：在商店起点上对比放宽前后，choose 是否仍对同一人反复按 `a`。
   会产生真实调用费用，按 20 元一次确认的约定先问用户。

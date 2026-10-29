# spec —— 渐进记忆：目录接口、检索单元、渐进视图（700 落码，711 前置）

> 编号：711（前置，见 `docs/memory_view/spec.md`）、700（实现）。intent 见 `docs/progressive_memory/intent.md`。
> 每个任务一个 worktree；执行方不提交；删除由用户做。

## 一、决定表

| 编号 | 决定 |
|---|---|
| D1 | 读取经由 `PlanningMemoryView` 接口（711）。两个实现：`FullIndexView`（全读，行为与现在一致，用于造种子与基线）、`ProgressiveView`（渐进，本 spec 定义）。运行时选择由配置项决定，默认 `FullIndexView` |
| D2 | MCP 新增 `index(scope, cursor)`：`scope` 为 `{"runs": "all"}`、`{"run_id": …}` 或 `{"episode_id": …}`；返回目录行列表与 `next_cursor`。每行字段：`id`、`kind`（run、episode、task）、`parent_id`、`headline`（来自记录的 `index.headline`，空则为空串）、`keys`（来自 `index.keys`，最多 12 个）、`child_count`、`has_detail`（空章为 false）、`created_order`（稳定排序）。**不返回正文** |
| D3 | MCP 新增 `expand(ids, max_chars)`：返回每个 id 的正文（episode 返回本局摘要与解读；run 返回 run 摘要与解读；task 返回解读与 `facts`）。字符超过 `max_chars` 时截断，返回 `truncated` 标志与未返回的 id 列表。`ids` 最多 4 个 |
| D4 | `recall` 与 `memorize` 不变。服务端不做任何选择或排序以外的语义判断（符合 AGENTS.md 的分层原则） |
| D5 | 检索单元是 brain 的第 9 个方法 `select_expansion(req)`，走 `LLMProvider.complete`，输出经 Pydantic 校验。**不新建进程，不用 pydantic-ai** |
| D6 | `select_expansion` 输入：`goal`（本次读取的目的）、`situation`（当前地图与坐标、队伍概要、钱、场景；**不含画面、不含路线**）、`index`（目录行，已排好序）、`expanded`（已展开的 id）、`budget`（剩余轮数与字符数） |
| D7 | `select_expansion` 输出：`expand`（最多 2 个 id，允许空列表）、`reason`（一行，只用于审计）。id 不在目录里、已展开过、或与该读取点不相关的 kind，算一次失败 |
| D8 | 展开粒度：episode 与 run 的目录行可以展开（得到解读与索引）；episode 展开后，它的 task 指针可以再选择展开；task 展开后返回 facts。**不展开到原始观察** |
| D9 | 预算（默认值，Q2 待实测）：每个读取点最多 **2 轮**；每轮 `expand` 字符上限 **6000**；一个读取点的展开字符总上限 **20000**；连续一轮返回空列表即停；两次失败即停。超限或停止时**不报错**，带着已展开的内容继续规划 |
| D10 | 读取点替换（渐进版）：`read_plan_context` 的 `_read_run_index`（过往 run）改为"取 run 目录 → 选择 → 展开"；`_read_details`（本 run 的 episode）改为"取 episode 目录 → 选择 → 展开"（Q1 的结论落地前，默认不受 K 局限制，见 intent 第七节）；`retrieve_episode_index` 与 `dispatch_task._task_index` 同理。`retrieve_act_memories` 与 `retrieve_task_memories` **不改**（它们是当前 episode 的即时上下文，不属于渐进范围） |
| D11 | 写入格式不变（不增加字段，不改 `MemoryIndex`）。种子生成继续用 `FullIndexView`（710） |
| D12 | trace 新增两个账名：`retrieve_call`（每次 `select_expansion`：读取点、轮次、输入目录行数、选中的 id、理由）与 `expand_call`（每次 `expand`：id 列表、返回字符数、是否截断）。两个账记入对应读取点的 episode 或 run 的 trace |
| D13 | 失败处理：`select_expansion` 的 JSON 解析失败走 brain 现有的重试与失败归类；超时视为本轮空选择并停止展开；`expand` 返回缺失的 id 记录后跳过，不计失败 |
| D14 | 评测口径（执行放在 700 之后，由用户决定时间）：消融对照 `FullIndexView` 与 `ProgressiveView`，在同一份种子、同一个样本（709 的任务二）上比较。指标：成败、到研究所的步数、检索命中（展开结果是否包含"研究所位置"相关 facts，按机械判据）、每个读取点的展开轮数与字符数、token、错误展开率（展开了不相关节点的比例） |
| D15 | 检索单元的模型：配置槽 `retrieve_model`，默认与 `plan_model` 相同。评测时若用 DeepSeek，计量仍只允许一件事占用（696） |

## 二、分阶段（每阶段独立可验收）

| 阶段 | 内容 | 验收 |
|---|---|---|
| **711** | 读取视图接口（`PlanningMemoryView`、`FullIndexView`），五个读取点改为经视图取数据；金标测试（改动前后 `recall` 请求与返回逐条相同）；审计遗留的 `Query*`、`Store*` 信封；核实 Q6 | 全量测试通过，金标相同，无断言改动 |
| **700a** | MCP 服务端 `index` 与 `expand` 两个 tool，schema，服务端合成测试；默认工具列表变为 `recall`、`memorize`、`index`、`expand` | 服务端测试通过；工具列表输出 |
| **700b** | brain 第 9 个方法 `select_expansion`（接口、提示词新版本、Pydantic 模型、校验与重试）；桥（`executor`）与各 provider 能调用它；合成测试 | 合成测试通过；`provider_for` 角色识别正确 |
| **700c** | `ProgressiveView` 实现（D6 到 D10）；trace 账（D12）；配置项与运行时选择；合成测试覆盖预算、终止、失败、截断 | 合成测试通过；`FullIndexView` 的金标仍相同 |
| 评测 | 按 D14 做消融 | **不在本 spec 范围**，由用户定时间 |

## 三、允许范围（按阶段）

- 711：`pokemon_agent/harness/memory_view/`（新）、五个读取点、`pokemon_agent/build.py` 与 runtime 装配、依赖的测试与夹具、`tests/harness/memory_view/`（新）、`CHANGELOG.md`。
- 700a：`pokemon_agent/mcp_servers/memory_server.py`、`pokemon_agent/memory/recall.py`（只新增目录与展开函数，不改已有语义）、`pokemon_agent/mcpclient/memory_tool.py` 门面、`pokemon_agent/schemas/harness/communication/`（新信封）及导出、测试。
- 700b：`pokemon_agent/brain/`（接口、实现、校验）、`pokemon_agent/prompt/`（新版本，旧版本不动）、`pokemon_agent/brain/providers.py`（如需）、测试。
- 700c：`pokemon_agent/harness/memory_view/progressive.py`（新）、五个读取点的装配、`pokemon_agent/direct/trace/`（新账名的渲染，按 692b 的规则）、`evals/config.json`（`retrieve_model` 与配置项）、测试、`CHANGELOG.md`。
- 任何阶段都**不改**：数据集、冻结种子、评分规则、`docs/`（除本 spec 与 intent）、`pokemon_agent/memory/` 的写入路径。

## 四、验收（每阶段）

- 全量基线（实测）；最终同口径；现有断言一条不改；守卫四条 `[ OK ]`；ruff 三项；两种 `git diff --stat` 逐行一致；`CHANGELOG.md` 新增对应条目（五段）。
- 700c 额外：`FullIndexView` 的金标仍相同；`ProgressiveView` 在合成数据上，预算耗尽、连续空选择、非法 id、超时四种情况都能停止并继续规划。

## 五、不做

- 独立的 memoryer 进程；pydantic-ai；展开到原始观察或画面；改写入格式；改 `decide_action`；知识库的渐进展开；本期跑评测。

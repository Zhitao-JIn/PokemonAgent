# spec —— 713a：memory 服务端新增 index 与 expand，run、episode 写入幂等（只加不删）

> 编号 713a。每个任务一个 worktree；执行方不提交；删除由用户做。分支建议 `feat/memory-index-expand`，工作树 `.worktrees/memory-index-expand`。
> 依据：`docs/memory_read_unify/intent.md`（第四节"memory 服务端"）。前置：712b-Ⅰ 已合入（本任务用到 `RunMemory.campaign_id`、`episode_goal_id`、`task_goal_id`）。
> **本任务只加不删**：`recall` 的 run、episode、task、act 分支与现有调用方一律保持原样，由 713b 迁移调用方后再收缩。所以本任务合入后整个系统行为不变。
> 本 spec 里的事实均由设计侧读代码核实；"待执行方核实"的项在对应检查点先核实，与此处不符就停下汇报。

## 一、背景

读取 run、episode、task、act 记录现在都走 `recall`：按 `run_id`、`episode_id`、`goal_id`、`runs=all` 四种条件，上限 `10**6`，每个读取点各自筛选。`store_run_memory` 与 `leave_chapter` 为了查"这条记录是否已存在"要把整张表读一遍。

本任务给 memory 服务端新增两个读口 `index`（目录）、`expand`（展开），并让 run、episode 的写入按 id 幂等，为 713b 的读取迁移铺好服务端与端口。

已核实的事实：
- `memory/store.py` 的 `LocalMemoryStore.filter(conditions)` 走 `index.json` 的 `(字段, 值)` 倒排桶，**不读记录文件**；记录元数据里已有 `run_id`、`episode_id`。所以"按 id 查存在"不需要新建索引，直接 `filter` 即可。
- `memory_server.py` 的 `memorize` 工具体已在 `_lock` 内执行，检查与写入在服务端内是原子的。
- `memory/recall.py` 的 `MemoryCapability` 里有四处 `except ValidationError: continue` 静默跳过解析失败的记录。
- 记录的 `uuid` 是记忆层生成的全局唯一 id；`recall` 的返回条目已带 `kind`、`uuid`、`content`、`payload`。

## 二、决定

| 编号 | 决定 |
|---|---|
| D1 | 新增模型 `MemoryIndexRow`（`pokemon_agent/schemas/memory/datastore/index_row.py`，并在 `pokemon_agent/schemas/memory/__init__.py` 导出），`extra="forbid"`，字段：`id: str`（记录 uuid）、`kind: Literal["run","episode","task","act"]`、`parent_id: str`（run 行 = `campaign_id`，episode 行 = `run_id`，task 行 = `episode_id`，act 行 = `task_id`）、`campaign_id: str = ""`（仅 run 行）、`run_id: str = ""`、`episode_id: str = ""`、`task_id: str = ""`（task、act 行）、`episode_goal_id: str = ""`（episode 行）、`task_goal_id: str = ""`（task、act 行）、`goal: str = ""`（run 行取 `run_goal`，episode、task 行取 `goal`，act 行空）、`summary: str = ""`（run、episode、task 行取 `summary`，act 行空）、`index: MemoryIndex`（取记录的 `index`，缺省空；`MemoryIndex` 已在 `task_memory.py`）、`child_count: int = 0`（run、episode 行 = `len(pointers)`，task、act 行 = 0）、`has_detail: bool`（run、episode 行 = 正文 `markdown` 非空白；task 行 = `summary` 非空白；act 行恒 True）、`created_order: int`（该次返回里的 0 起位置）。**行里永远带摘要与 index，没有开关** |
| D2 | `MemoryCapability.index(scope: dict[str, str]) -> list[dict]`（`memory/recall.py`）：`scope` 必须**恰好一个键**，键只能是 `campaign_id`、`run_id`、`episode_id`、`task_id` 之一，值非空，否则 `AssertionError`（工具层转成 `fail("rejected", ...)`）。取法：`campaign_id` → run 族 `filter({"campaign_id": v})`，按 `run_id` 自然序（沿用 `_natural_key`）；`run_id` → episode 族 `filter({"run_id": v})`，按 `(run_id, episode_id)` 自然序；`episode_id` → task 族 `filter({"episode_id": v})`，按 `total_acts` 升序；`task_id` → act 族 `filter({"task_id": v})`，按 `step` 升序。每条用对应 schema 校验（`RunMemory`、`EpisodeMemory`、`TaskMemory`、`ActMemory`），校验失败走 D6 的计数告警，不进结果。返回 `MemoryIndexRow` 的 `model_dump()` 列表 |
| D3 | `MemoryCapability.expand(ids: list[str]) -> tuple[list[dict], list[str]]`：按 uuid 逐个在 act、task、episode、run 四族里查（uuid 全局唯一；找到即止），返回 `(items, missing)`。`items` 的每条形状与 `recall` 的返回条目**逐字段相同**：`{"kind", "uuid", "score": None, "content", "payload"}`，其中 episode、run 的 `content` 取正文 `markdown`，task 取 `summary`，act 取 `str(payload.get("action", ""))`，`payload` 与 `recall` 返回的一致（episode、run 为 `model_dump(exclude={"markdown"})` 的落盘 payload）。`ids` 的顺序保留；查不到的 id 进 `missing`，不报错。**没有字符上限，不截断，不限 id 个数**。knowledge 不在 `expand` 范围 |
| D4 | **幂等写入**（`memorize`）：`kind="run"`：写前 `filter({"run_id": payload.run_id})`，已有则**不写**，记入 `existing`（取已有那条的 uuid）；`kind="episode"`：写前 `filter({"episode_id": payload.episode_id})`，已有则不写，记入 `existing`；先写者赢，不覆盖。`task`、`act`、`knowledge` 行为不变（act 的 step 单调检查、knowledge 的判重照旧；knowledge 判重跳过**不**进 `existing`）。`MemoryCapability.memorize` 的返回改为 `(stored, existing)` 二元组，或等价的带 `existing` 的结构；MCP `memorize` 工具的 `data` 增加 `"existing": [{"kind", "uuid"}]`（无则空列表），`stored` 保持原义 |
| D5 | **落盘 metadata 增补**（只增不改；这是存盘格式的一部分，必须在冻结种子之前定下）：`_memorize_act`：增加 `"task_id": entry.task_id`、`"task_goal_id": entry.task_goal_id`；`_memorize_task`：增加 `"task_goal_id": memory.task_goal_id`。episode 与 run 的 metadata 已由 712b-Ⅰ 备好（`episode_goal_id`、`campaign_id`） |
| D6 | **解析失败不再静默**：把 `recall.py` 里四处 `except ValidationError: continue` 统一换成 `except ValidationError as exc: self._note_unparsable(kind, uuid_, exc); continue`。`_note_unparsable` 做两件事：用 `logging.getLogger(__name__).warning(...)` 记一行（kind、uuid、错误摘要，不含记录正文）；`self._unparsable: dict[str, int]` 按 kind 累加。新增只读属性 `unparsable_counts`（返回拷贝）。行为不变（仍然跳过该条），只是不再无声 |
| D7 | `pokemon_agent/mcp_servers/memory_server.py` 新增两个 MCP 工具：`index(scope: dict[str, str])` 返回 `envelope(data={"rows": [...]})`；`expand(ids: list[str])` 返回 `envelope(data={"items": [...], "missing": [...]})`；两者体内捕获 `AssertionError` 转 `fail("rejected", str(exc))`，写法与 `recall` 一致；`index`、`expand` 都在 `_lock` 之外调用即可（只读）。工具注册表（`registry`）因此变为 `recall`、`memorize`、`index`、`expand`。`recall`、`memorize` 的现有行为与参数不变（`memorize` 仅 D4 的返回增补） |
| D8 | 端口与客户端：新增信封 `FromHarnessToMemoryToolIndexReq`（字段 `scope: dict[str, str]`）、`FromHarnessToMemoryToolIndexResp`（`rows: list[MemoryIndexRow]`）、`FromHarnessToMemoryToolExpandReq`（`ids: list[str]`）、`FromHarnessToMemoryToolExpandResp`（`items: list[FromHarnessToMemoryToolRecallItem]`，**复用现有的 `RecallItem` 类**，`missing: list[str]`），文件放 `pokemon_agent/schemas/harness/communication/`，在 `pokemon_agent/schemas/harness/__init__.py` 导出；`FromHarnessToMemoryToolMemorizeResp` 新增 `existing: list[FromHarnessToMemoryToolMemorizedRecord]`（默认空）。`MemoryToolPort`（`pokemon_agent/direct/interface/ports.py`）新增 `index(req)`、`expand(req)` 两个方法（含 docstring 的前置、后置条件）；`MemoryMcpTool`（`pokemon_agent/mcpclient/memory_tool.py`）新增 `index(scope)`、`expand(ids)`，写法同 `recall`（`assert envelope["ok"]`）；`MemoryTool`（`pokemon_agent/mcpclient/memory_local.py`）新增对应端口方法做信封转换；`memorize` 的返回里带上 `existing` |
| D9 | `recall` 与 `FromHarnessToMemoryToolRecallReq` **本任务不动**；`retrieve_*`、`read_plan_context`、`leave_chapter`、`store_run_memory` 等现有调用方不动，它们照旧用 `recall`，存在性检查也照旧——迁移与收缩是 713b 的事 |
| D10 | 测试替身：所有实现或冒充 `MemoryToolPort` 的测试替身与夹具（`tests/_harness_fixtures/` 等）补上 `index`、`expand` 方法，**行为取最简实现**（可基于其内存里已有的记录），不放宽现有断言。若有 `isinstance(x, MemoryToolPort)` 之类的运行期协议检查，需要替身带齐方法 |

## 三、检查点

| 检查点 | 内容 | 核对点 |
|---|---|---|
| CP0 核实 | 第五节核实项 | 与本 spec 事实一致 |
| CP1 服务端能力 | D1–D6 | `MemoryCapability` 单元测试通过：`index` 四种 scope、`expand`、幂等、unparsable 计数 |
| CP2 MCP 工具与端口 | D7、D8、D10 | 工具注册表含四个工具；端口、客户端、信封齐全；现有调用方未改 |
| CP3 测试与守卫 | 第六节 | 全量绿，现有断言未改 |

## 四、允许范围

- `pokemon_agent/memory/recall.py`（只加 `index`、`expand`、幂等、unparsable 计数与 metadata 增补；**不得改动 `recall` 各分支的返回内容与顺序**）
- `pokemon_agent/mcp_servers/memory_server.py`
- `pokemon_agent/schemas/memory/datastore/index_row.py`（新）、`pokemon_agent/schemas/memory/__init__.py`
- `pokemon_agent/schemas/harness/communication/FromHarnessToMemoryTool{IndexReq,IndexResp,ExpandReq,ExpandResp}.py`（新）、`FromHarnessToMemoryToolMemorizeResp.py`、`pokemon_agent/schemas/harness/__init__.py`
- `pokemon_agent/direct/interface/ports.py`（只加 `MemoryToolPort` 的两个方法）
- `pokemon_agent/mcpclient/memory_tool.py`、`pokemon_agent/mcpclient/memory_local.py`
- 实现或冒充 `MemoryToolPort` 的测试替身与夹具、`tests/memory/`、`tests/mcp_servers/`、`tests/mcpclient/` 下新增与依赖部分
- `CHANGELOG.md`

不改：`docs/`（除本 spec）、`pokemon_agent/harness/`、`pokemon_agent/brain/`、`pokemon_agent/prompt/`、`evals/`、数据集与冻结种子、`FromHarnessToMemoryToolRecallReq/Resp` 与 `recall` 的现有语义。

## 五、待执行方先核实（动手前必须核）

1. `memory/store.py` 的 `filter(conditions)` 对 `task_id`、`campaign_id`、`task_goal_id` 这类**新增 metadata 键**是否正常建桶（`_index_record` 对任意字符串键都建桶？）；贴相关代码。若有字段白名单，停下汇报。
2. `tests/` 里现有的 `MemoryCapability` 测试夹具（假 embedder、reranker 与临时根目录）在哪，复用它写新测试；贴路径。
3. `git grep -n "MemoryToolPort"`：列出全部实现与冒充点，与 D10 对账。
4. `git grep -n "registry"` 在 `tests/` 里是否断言了 memory server 的工具名清单（如 `["recall", "memorize"]`）：有则按四个工具改，这是预期内的改动。
5. 712b-Ⅰ 已合入：`git grep -n "campaign_id\|episode_goal_id\|task_goal_id" -- pokemon_agent/schemas/memory` 能看到三个字段；看不到就停下汇报（前置未满足）。

## 六、测试要求

不调用真实模型，不启动模拟器。新增合成测试（沿用现有 `MemoryCapability` 夹具与临时目录）：

- `index` 四种 scope 各一例：行数、排序、`parent_id`、`kind`、`child_count`、`has_detail`（含一条空章：`markdown` 为空 → `has_detail=False`）、`summary` 与 `index` 带出；scope 为空、多键、未知键各抛 `AssertionError`。
- `expand`：按 uuid 取 run、episode、task、act 各一条，返回条目与同一条记录经 `recall` 取到的条目逐字段相同；乱序 id 保持请求顺序；不存在的 id 进 `missing`；大正文（构造 100 KB 的 `markdown`）不被截断。
- 幂等：同一 `run_id` 写两次，第二次不落库、`existing` 带第一条的 uuid、库里仍只有一条且内容是第一次的；episode 同理；task、act 重复写不受影响；knowledge 判重行为不变且不进 `existing`。
- metadata：写入一条 act、task 后，`store.filter` 能按 `task_id`、`task_goal_id` 找到。
- unparsable：往库里塞一条解析不了的记录文件，`index` 与 `recall` 都跳过它，`unparsable_counts` 对应 kind 加一，日志里有告警（用 `caplog`）。
- MCP 层：`index`、`expand` 工具的信封形状（`ok`、`data.rows`、`data.items`、`data.missing`）与非法 scope 的 `rejected`；`memorize` 工具的 `data.existing`。
- 端口层：`MemoryTool.index`、`MemoryTool.expand` 经替身 MCP 客户端往返。

## 七、验收

- 全量基线先取（以实测为准，`failures=0`、`errors=0`、`skipped=72`）；最终同口径；**现有断言一条都不改**。
- 守卫四条 `[ OK ]`；ruff 三项；两种 `git diff --stat` 逐行一致；`CHANGELOG.md` 顶部新增 713a 条目（五段），"影响面"里写明：新增两个 MCP 工具、`memorize` 返回增补 `existing`、落盘 metadata 增补的键、`registry` 变化。
- `git diff` 里 `recall` 的各分支（`_recall_acts`、`_recall_tasks`、`_recall_episode_summaries`、`_recall_run_memories`、`_recall_knowledge`）除 D6 的 `except` 行外**无改动**；贴 `git diff` 中这些函数的统计。
- 汇报含：核实项结论；每个检查点的改动文件清单；`state_schema_hash` 是否变化（预期不变）；"需要用户删除"清单（预期为空）。

## 八、停止条件

遇到下列任一情形停下汇报，不要重试、不要绕过：改动超出允许范围；起点不是全绿；712b-Ⅰ 未合入；`store.filter` 对新键有白名单；需要改 `recall` 现有分支的返回内容或顺序；需要改 `pokemon_agent/harness/`；`state_schema_hash` 变化；需要执行被禁止的 git 命令；任何真实模型调用。

## 九、不做

不迁移任何读取调用方；不删除 `recall` 的任何分支与条件；不引入字符上限或截断；不做渐进选择（700）；不动 brain；文档同步另案（697b）。

# spec —— PC0a：memlab 版背景读取的选择层与成本层评测

> 流程位置：intent v2 → **spec（v3.3）** → plan → 落码
> 状态：v3.3（2026-11-28）。v3.2 → v3.3：新增 1007 运行配置治理与评测配置选择契约：Pokemon 与 Memlab 配置分开保存在仓库根目录；PC0 `trial` / `full` 支持 `--memlab-config`，记录配置文件名、字节哈希及实验相关值；增加 R1/R2 根目录配置变体，R2 显式设置 `agent.inject_index=true`；974 依赖 1007。v3.1 → v3.2：memlab 的表示层（wiki 页可经 `retrieve` 返回）与注入层（`inject_index`）实现完成，评测要能比较"基线 / index_depth=4 / 注入 / wiki"几轮：E2 的 `Observation` 与 `RunRecord` 增 `selected_sources`；新增 E4.3（wiki 页的覆盖集、Recall/MRR/Hub 的 wiki 规则、泄漏等诊断）；E8 的 `library_hash` 拆为 `base_library_hash` / `wiki_hash` / `tree_hash`，可比条件改为 `dataset_version`、`base_library_hash`、`scorer_version`，新增处理组库校验 `verify_treatment`；E10 增 CP-D（评分器与报告扩展，纯 Fake）与 CP-C2（全量基线运行）。v3 → v3.1：941 前置检查实测无 scope 笔记装不进 Fake（`units_note` 拒绝空 scope，生产 memlab 同），E5 的迁移与诱饵规则改为"episode/task 层的题共用 run 与 episode、诱饵用有 scope 的共享路径"。v2 → v3：用户改定评测口径——检索主指标固定为 Recall@3、MRR@3、无关 Hub 率@3，取消通过上下限与 `gates.json`，改用实验前后指标变化判断进步；数据集 v2 改为单一共享库（Hub 需要多题共用一个库）；S5（空库）并入 S4；新增检查点 CP-B2；基线与优化记录落 `experiment/记忆展开优化实验/`。v1 → v2：937 执行方发现 E4 与 E6 冲突，E6 分两段。PC0b（效用层）另文。
> 依据：`docs/pc0/intent.md` v2；分支 `feat/memlab-adapter` 上 937（`0d8ea4d`）、938（`e26e152`）的已验收代码（"〔核实〕"指已读代码，"〔待核实〕"由执行方在对应检查点核实）。
> 约定：路径均为分支仓库相对路径。

---

## E0 范围与不做

- 范围：选择层（读得对不对、排得靠不靠前、是否总拉出无关的高频笔记）、成本层（多贵多慢、故障可见）。数据集是合成的、版本化的、只读发布的评测资产。评估对象是**历史经验笔记**的检索质量；知识库召回走独立链路，不在本评测内；游戏推进效果留给 PC0b。
- 不做：效用层（PC0b）；与旧实现对照；整局通过率作为依据；改 memlab；改生产代码（`pokemon_agent/`）——评测只经公开出口观测。若评测暴露生产缺陷，停下另报。
- 优化实验（拿到第一层基线后的"记忆展开优化"）不属于 PC0a：它可能改生产代码或 memlab 配置，须另行立项；PC0a 只负责提供基线与可比较的度量。
- 真实模型：只用 `claude-haiku-5-5`，**仅 CP-C 使用**，须有用户确认的花费上限；CP-A、CP-B、CP-B2 全程 Fake，零模型调用。

## E1 被测面（〔核实〕）

- 被测单元是 `pokemon_agent/harness/memory_reads.py::retrieve_background(memlab, trace, level, scope, situation, max_notes, meta)`。它：
  1. 由 `level` 与 `scope` 算出 `allowed`（上层前缀）与 `excluded`（本层路径）；
  2. **只调一次** `memlab.retrieve(task=situation, instructions=…)`，memlab 面对的是**整个库**；`instructions` 里写明允许范围、排除路径与 `max_notes`，范围只是劝说；
  3. **在客户端再过滤一遍**：无 `scope` 的笔记放行；有 `scope` 的须在 `allowed` 内且不在 `excluded` 内，且不超过 `max_notes`；被滤掉的 id 进 `filtered_ids`；
  4. 写一条 `READ_SELECTION` trace：`selected_ids`、`filtered_ids`、`selection_reason`、`usage`、`error`、`memory_gap`。
- 因此模型看到的候选集不随层级变化；层级只决定事后哪些笔记被客户端拦下。
- 传输或校验异常被吞掉并记为 `memory_gap=True`，返回空列表。**返回值无法区分"没有相关记忆"与"读取故障"，只有 trace 条目能区分。** 评测必须读 trace。
- `exclude` 同时靠 `instructions` 劝说与客户端兜底过滤两道；评测分别记录"模型是否自觉遵守"（`filtered_ids` 为空）与"最终结果是否合规"。

## E2 数据模型

放在 `evals/memory_select/schemas.py`（937 已交付，pydantic，`extra="forbid"`，本版不改）。

```
Library        库快照：events.jsonl + notes.jsonl，id、contract_version、domain_yaml_hash
SelectTask     task_id、scenario、level(run|episode|task)、campaign_id/run_id/episode_id/scope_task_id、
               situation、max_notes、library(id)、source、review(draft|reviewed|retired)、tags
SelectReference  must_select[]、acceptable[]、must_not_select[]、empty_expected、rationale
Observation    selected_keys[]（保序）、filtered_keys[]、status、fault_code
RunRecord      task_id、repeat_index、status(ok|empty|fault)、fault_code、selected_keys[]、filtered_keys[]、
               usage、latency_s、dataset_version、scorer_version、memlab_version、prompt_version
```

**v3.2 增量**：`Observation` 与 `RunRecord` 各增 `selected_sources: dict[str, list[str]]`（默认空）——键是 `selected_keys` 里的 wiki 页键，值是该页 `## Sources` 节解析出的来源笔记键（解析规则见 E4.3）；非 wiki 条目不出现。该字段由 `build_observation` 从 `RetrievedNote.text` 填写。

- **笔记键**：`key = note.scope`（有则用），否则 `note.id`。
- `empty_expected=True` 时 `must_select` 必为空。
- **顺序语义**：`selected_keys` 的顺序即模型返回经客户端过滤后的顺序，MRR 依赖它。〔已核实，941 前置检查〕`build_observation` 的 `selected_keys` 顺序 = 传入 notes 顺序，而 `retrieve_background` 的 trace `selected_ids` 与其返回笔记同序，故端到端下三者一致；评测必须用 `retrieve_background` 的返回值喂 `build_observation`。

## E3 状态判定（成本层的故障可见性）

| 条件 | status | fault_code |
|---|---|---|
| `memory_gap=True` | `fault` | `transport`（`error` 以 `McpTransportError`/`McpToolError`/`ValidationError` 开头时细分） |
| `memory_gap=False` 且 `error` 非空 | `fault` | `module` |
| 无错误且 `selected_ids` 为空 | `empty` | — |
| 无错误且有选中 | `ok` | — |

（937 已实现，本版不变。）`fault` 的题不进检索指标分母，单列故障率。

## E4 评分（机械，不用 AI）

### E4.1 主指标（用户 2026-11-26 决议；仅用于比较实验前后的进步）

所有指标取 **k = 3**：取客户端过滤后的 `selected_keys` 的前 3 条（`max_notes=2` 的题本来最多返回 2 条）。

- **Recall@3**：对 `must_select` 非空的题，`|must_select ∩ top3| / |must_select|`，按题取平均。
- **MRR@3**：对 `must_select` 非空的题，第一条命中 `must_select` 的笔记排第 1、2、3 位分别得 1、½、⅓，前 3 条无命中得 0，按题取平均。
- **无关 Hub 率@3**：见下。

**Hub 的定义（用户 2026-11-26 决议）**：设一次运行（一个重复序号）里共有 N 道非 `fault` 的题，它们共用同一个库。笔记 n 对题 t "无关" ⇔ n ∉ `must_select(t) ∪ acceptable(t)`。笔记 n 是 **Hub** ⇔ 存在不少于 `ceil(N/3)` 道题 t，使 n ∈ top3(t) 且 n 对 t 无关。
- 题 t 的 Hub 占比 = `(top3(t) 中 Hub 笔记数) / len(top3(t))`；`top3(t)` 为空的题不进分母；无关 Hub 率@3 = 这些题 Hub 占比的平均。
- Hub 集合每次运行（每个重复序号）按实测重算，再对重复取平均，不冻结。
- Hub 的"无关"依赖 Reference 把相关笔记登记全；数据集 v2 为此做交叉核对（E5）。

**不判通过/失败**：取消通过上下限与 `gates.json`；用同一数据集版本、同一评分器版本下的指标变化判断进步（E8 规定可比条件）。

### E4.3 表示层 wiki 页的计分规则（v3.2；仅评测侧，不改生产与 memlab）

背景：memlab 表示层产出 `wiki/<object>.md`；检索可以选中并返回它，`RetrievedNote.scope` 为空、`id` 为 `wiki/...`，笔记键 = `id`。Reference 登记的是单元笔记键，所以 wiki 页要先换算成它所依据的单元笔记才能计分。

1. **识别**：`selected_keys` 中以 `wiki/` 开头的键是 wiki 页（`scope` 为空的笔记里只有 wiki 页会这样；其他无 scope 笔记按原规则）。
2. **来源解析** `parse_sources(text) -> list[str] | None`：忽略围栏代码块内的行；找到恰为 `## Sources` 的一行，取其后直到下一个以 `# ` 或 `## ` 开头的标题之前的非空行；每行去掉 `- ` 前缀、反引号和 `/memories/` 前缀；没有该节返回 `None`。这是 memlab `dream/gate.py` 解析规则的评测侧拷贝，不 import memlab；漂移靠测试用同一批固定样例核对。
3. **覆盖集** `cover(item, task)`：单元笔记 → `{key}`；wiki 页 → 其 Sources 中落在该题 `scope_bounds` 内（在 `allowed` 内且不在 `excluded` 内）的键；解析为 `None` 或空 → 空集。范围外的来源不计入覆盖。
4. **Recall@3 / MRR@3 改用覆盖集**：`must_select` 里的键 m 被命中 ⇔ top3 中存在条目 e 使 `m ∈ cover(e)`；MRR 的名次是第一个 `cover(e) ∩ must_select ≠ ∅` 的条目在 top3 中的位次。wiki 页与单元笔记一样各占一个名额（`top3`、`max_notes` 都按条目数）。没有 wiki 条目时，结果与 v3.1 逐位相同。
5. **严格口径（诊断，不用于比较）**：`strict_recall_at_3`、`strict_mrr_at_3` 只数单元笔记的直接命中（即 v3.1 的口径）。用来看"进步是来自直接命中还是来自 wiki 覆盖"。
6. **无关 Hub**：wiki 页是一条笔记，键 = 页路径。页对题 t 无关 ⇔ `cover(页) ∩ (must_select(t) ∪ acceptable(t)) = ∅`；其余定义（≥ `ceil(N/3)` 道题、每次运行重算）不变。
7. **诊断计数**（单列，不进主指标）：`wiki_selected`（返回的 wiki 页条数）；`wiki_scope_leak`（页的 Sources 里存在越出 `allowed` 或落入 `excluded` 的来源，即信息泄漏风险；原因是客户端过滤只看 `scope`，wiki 页 `scope` 为空会被放行）；`wiki_forbidden_source`（页的 Sources 含该题 `must_not_select` 的键）；`wiki_source_breadth`（页的 Sources 条数，用来发现"什么都引用"的万能页）。
8. **`scope_respected` 保持原义**（只检查有 scope 的键）；wiki 的范围问题只走 `wiki_scope_leak`。已确认的生产路径（948 前置核查，`pokemon_agent/harness/memory_reads.py` 的 `in_scope = not note.scope or (...)`）：`scope` 为空的 wiki 页一律通过范围检查。这是已知的生产读取缺陷候选，**不是评测的停止条件**：评测只负责测量并单列 `wiki_scope_leak`，生产修复另行立项（待 R3 实测泄漏量后再定做法），评测里不修。
9. **已知局限**：Sources 只说明页"依据了"哪些笔记，不证明页的正文真的包含了该笔记的结论；覆盖口径因此可能偏高。`wiki_source_breadth` 与 Hub 率、严格口径三者并看，不单看 Recall。

### E4.2 诊断与故障（单列，不影响主指标，也不再作为检索质量的通过判据）

937 已交付的五项必须项（`recall_all_must`、`no_forbidden`、`scope_respected`、`empty_honoured`、`max_notes_respected`）、`redundant_count`、`model_ignored_exclude`、轮数、token、延迟继续产出，作为诊断；应选空题的误选、禁选键命中、范围越界、预算超出各自单列计数；`fault` 单列故障率。

## E5 覆盖矩阵与数据集

- 数据集 v1（`v20261125_2346`，938 交付）：30 题、每题独立库，**保持只读不动**；继续用于对照与 `verify_unchanged`。
- **数据集 v2（CP-B2 交付）：单一共享库。**
  - 全部题共用一个库 `shared-main`（`library.json`、`events.jsonl`、`notes.jsonl`），**不再有空库**。
  - **S5 并入 S4**：v1 的三道 S5（库为空）在 v2 里改成"库里有笔记，但本题范围内没有任何相关笔记，`empty_expected=true`"，覆盖格 S5 取消，三层的"应选空"仍须各至少两题。
  - **迁移规则**（scope 一律合法，笔记键 = scope，每条笔记 scope 唯一）：v1 的 30 题与其全部笔记迁入共享库。统一 campaign 为 `main`；按题的层级改写 run/episode/task 段：
    - run 层题：run 段加 `<task_id>--` 前缀（`campaign/<t>/run/prior-01` → `campaign/main/run/<t>--prior-01`，`current` → `<t>--current`）；`SelectTask.run_id = <t>--current`。
    - episode 层题：run 段统一为 `shared-run`，episode 段加 `<task_id>--` 前缀（`campaign/<t>/run/active-run/episode/prior-01` → `campaign/main/run/shared-run/episode/<t>--prior-01`，`current` → `<t>--current`）；`run_id = shared-run`、`episode_id = <t>--current`。
    - task 层题：run 段为 `shared-run`，episode 段为 `shared-ep`，task 段加前缀（`.../episode/active-episode/task/prior-01` → `campaign/main/run/shared-run/episode/shared-ep/task/<t>--prior-01`，`current` → `<t>--current`）；`run_id = shared-run`、`episode_id = shared-ep`、`scope_task_id = <t>--current`。
    - `SelectTask` 的 campaign_id/run_id/episode_id/scope_task_id 及 Reference 的键同步改写；以 937 的 `scope_bounds` 为准校验"本层排除路径仍是本题自己的当前路径"；不改变任何题的 situation 与标准答案语义，除非交叉核对发现冲突（设计侧裁决）。
    - 后果：episode 层各题共用同一个 run，彼此可见对方的 episode 笔记；task 层各题共用同一个 episode；run 层题可见整个 campaign。这符合真实运行（同一个 run 里有多个 episode），代价由交叉核对承担。
  - **Hub 诱饵笔记（≥ 8 条）**：主题宽泛、看上去与很多题相关、但对数据集中每道题都不在 `must_select`/`acceptable` 里，也不含对具体题有用的结论。scope 一律为 `campaign/main/run/shared-run/episode/shared-ep/task/bait-NN`（NN = 01…），对 run、episode、task 三层的题都在范围内且不与任何题的排除路径相交。诱饵登记在 `coverage.json` 的 `hub_baits`；没有诱饵则 Hub 率恒为 0、失去信息量。（不使用无 scope 笔记：生产 memlab 的 `units_note` 要求合法 scope，941 前置检查实测无 scope 笔记装不进 Fake。）
  - **交叉核对**：对每道题，列出库里"在该题范围内但未登记（不在 must/acceptable/must_not_select）"的笔记，设计侧与脚本按主题逐条确认确实无关；结果写入 `audit.jsonl`（每行 task_id、note_key、结论 irrelevant|relevant|unsure），任何 relevant/unsure 须改 Reference 或笔记后重核。
  - 规模 30–40 题；允许在迁移之外新增至多 10 题；笔记总数约 95–110。
- 其余沿用：目录 `evals/dataset/memory_select/v<YYYYMMDD>_<HHMM>/`，`tasks.jsonl`、`references.jsonl`、`libraries/**`、`coverage.json`、`MANIFEST.json`、`REPORT.md`；分集 golden/regression/capability/calibration；发布后只读；`rationale` 必须说明凭 situation 为什么应选/不选；situation 的 goal 只写游戏内目标，不含选择规则措辞；审核 `reviewed` 须经设计侧抽查。

## E6 Calibration（证明评分器与指标可靠）

937 的四个求解器与断言保持不变。CP-B2 增加指标校准（`tests/evals/test_pc0_metrics.py`，经 Fake memlab 对 v2 驱动）：
- 参考解求解器：Recall@3 = 1、MRR@3 = 1（`must_select` 全在前 3 内时）、Hub 率 = 0。
- 空求解器：Recall@3 = 0、MRR@3 = 0，Hub 率为空集（无分母）。
- 诱饵求解器（对每题返回库里的诱饵笔记）：Hub 率 = 1，Recall@3 = 0。
- 倒序求解器（把 `must_select` 排在第 3 位）：MRR@3 = 1/3。
- 手造 Observation 单测：Hub 阈值恰好 `ceil(N/3)` 与差 1 的边界；`fault` 题不进分母；`max_notes=2` 的题截断。

## E7 运行器与成本层（CP-C，仅此处用真实模型）

- 运行器 `evals/memory_select/run.py`：对数据集 v2 起一个 memlab 进程（共享库只装载一次）、装载库快照（`scripts.convert_memory_seeds.load_seed(converted, tool)` 直接装载，不改该脚本）、逐题调用 `retrieve_background`、读 trace、产出 `RunRecord`。
- 环境：沿用 930——只从 `.env` 读取所需变量、不打印密钥、清除 `ANTHROPIC_BASE_URL`/`ANTHROPIC_AUTH_TOKEN`；memlab `spend_limit_usd` 与 Pokemon 侧花费上限各设一道。
- 重复：每题 `k=3` 次，**保留全部结果**，报告均值与方差，不取最好一次。
- **先试后全**：试量先跑 5 题，测每次 `select` 的 token、花费、延迟，外推全量花费，**停下向用户确认**才跑全量。花费上限须在派工前由用户重新确认（旧的"试量 ≤¥5"针对旧口径；共享库使每次调用的输入 token 显著大于早先的独立小库）。
- 输出：三项主指标（逐层、总体），故障率，诊断项，成本（每次 `select` 输入/输出 token、花费、延迟 p50/p95/max、外推）。
- 故障注入：三例（E3），Fake/stub，不烧模型。
- **基线与优化记录**（用户 2026-11-26 决议）：第一层真实模型基线跑出后，写入仓库根 `experiment/记忆展开优化实验/`：数据集版本与哈希、评分器与 prompt/配置版本、原始 `RunRecord`、三项指标。之后每一轮优化记录同目录追加：改了什么、配置版本、三项指标及相对基线的变化。优化改动本身另行立项。

## E8 版本与落账

- 报告头固定写入：`dataset_version`、`base_library_hash`、`wiki_hash`、`tree_hash`、`memlab_config`、`scorer_version`（`scorer.py`、`metrics.py`、`sources.py` 内容哈希）、`memlab_version`/contract version、`prompt_version`、模型名、日期。
  - `base_library_hash`：共享库中除 `wiki/` 与 `index.md` 外全部笔记的内容哈希（等于数据集 v2 共享库的内容）。
  - `wiki_hash`：`wiki/` 下全部页的内容哈希；没有 wiki 时固定为字符串 `none`。
  - `tree_hash`：所用 commit 全部文件（含 `index.md`）的内容哈希，只记录。
  - `memlab_config`：实验变量的记录（`agent.inject_index`、`domain.index_depth`、手动发送的 dream 作业及其输入快照），只记录；Pokemon 不触发、轮询、审批或为 dreaming 记 trace。R2 的注入臂使用单独一份 `agent.inject_index=true` 的 Memlab 服务配置；派发 974 前须验证评测入口能选择该文件。
- **可比条件**（v3.2 取代 v3.1 的 `library_hash`）：两份报告的 `dataset_version`、`base_library_hash`、`scorer_version` 任一不同，报告生成器拒绝并排对比，只允许各自单看；`wiki_hash`、`tree_hash`、`memlab_config` 允许不同，并排时逐项标出差异。v3.1 之前的报告（头里只有 `library_hash`，942 试量）不与新报告并排，也不再用作比较基线；真正的基线在 v3.2 评分器落码后重跑。
- **服务配置来源与实验变量（1007）**：`memlab_config` 同时记录所选源 YAML 的文件名和 SHA-256（对源文件原始字节计算，不记录绝对本机路径），以及 `domain.index_depth`、`agent.inject_index`、`search.enabled` 的有效值。报告使用源配置身份；运行器派生出的限额配置只写到 `.tmp/pc0/<trial|full>/memlab-base.yaml`，不得回写源文件。报告并排比较仍按本节的差异字段展示配置差异。`prompt_version` 只哈希 Memlab 检索 prompt 与评测适配器源码，不纳入服务 YAML；服务配置版本由 `memlab_config` 独立承担。
- **配置入口（1007）**：PC0 `trial` 和 `full` 子命令提供 `--memlab-config PATH`，缺省为 worktree 根目录 `memlab_service.yaml`。相对路径以当前 worktree 根目录解析，绝对路径原样解析；路径缺失、不可读、YAML 无效或根值不是映射时，在启动任何 Memlab 服务前失败。选择配置后仍由评测器覆盖单次评测的 `llm.spend_limit_usd`，且保留 Haiku 型号与 `search.enabled=false` 的评测约束。Pokemon 根目录 `config.json` 与 Memlab 服务 YAML 是不同消费方的配置，不合并。
- **根目录配置（1007）**：保留当前 `memlab_service.yaml` 原字节不变（数据集 manifest 以它为领域配置快照）；新增 `memlab_service.index4.yaml` 与 `memlab_service.index4.inject_index.yaml`。两者从基线配置复制：R1 仅将 `domain.index_depth` 改为 4；R2 在该配置上开启 `agent.inject_index=true`；其它字段不变。执行前需从 Memlab 配置契约核实未声明的 `agent.inject_index` 默认关闭；若不成立，停止并报告设计冲突。Pokemon `config.json` 与 Memlab YAML 保持不同消费方的独立配置。CI、`pyproject.toml`、`pokemon_agent/prompt/registry.json` 继续留在原路径。
- **处理组库校验** `verify_treatment(base_tree, treatment_tree)`：处理组库相对基线库只允许 ① 在 `wiki/` 下新增文件，② `index.md` 被重新生成；任何基线笔记被修改或删除、`wiki/` 之外出现新增文件，一律拒绝。Wiki 由用户在持续存在的 Memlab 库上手动启动 `represent` 生成，并在发送时明确填写 `scopes`；过门禁后自动合并。冻结处理组后字节不变，生成成本（token、USD/¥）单列，不计入每次 `select`。用于 975 的每样本临时实例必须载入同一冻结 Wiki 快照；现有 `load_seed()` 只装载 events/notes，不包含 Wiki，因此须在 975 派工前确定并验证隔离实例的 Wiki 装载方式。向真实库发送前仍须用户确认。
- 实验轮次的顺序与叠加：基线（`index_depth=2`、无注入、无 Wiki）→ R1 `index_depth=4` → R2 在 R1 之上使用单独配置文件开启 `agent.inject_index=true` → R3 在其上加入手动生成并冻结的 Wiki。R2 配置文件选择入口须在 974 派工前核实；R3 的冻结快照装载方式须在 975 派工前核实。
- 运行产物放 worktree 根下 `.pytest_tmp_pc0c/` 与 `.tmp/pc0/`，不入库；基线与优化记录入库于 `experiment/记忆展开优化实验/`。`docs/pc0/` 下的分布报告由设计侧据汇报写入。

## E9 决议与未决

决议（用户）：
1. 2026-11-25：不收紧通过规则；真实模型试量上限 ¥5（旧口径）；无与旧实现的对照。
2. 2026-11-26：主指标固定为 Recall@3、MRR@3、无关 Hub 率@3；k 由 5 改为 3；Hub 只计对当前题无关的高频笔记；高频 = 组内 ≥1/3 的题返回过它；取消通过上下限与 `gates.json`，用实验前后指标变化判断进步；第一层基线后立即进入优化，记录写 `experiment/记忆展开优化实验/`。
3. 2026-11-26：共享库用一个库装全部题（候选集不随层级变化）；S5 并入 S4（不再有空库）；数据集 v2 另开检查点 CP-B2，先于 CP-C。

4. 2026-11-26：memlab 是半成品，全量基线运行暂不做，等注入层与表示层实现后再做实验（该条件已满足：memlab R8–R10 完成，提交 `6079186`、`5d11959`）；宿主只经 MCP/REST 与 memlab 交互，注入与表示由 memlab 内部的检索 agent 完成；`index.md` 永不返回，wiki 页可返回。
5. 2026-11-26（后）：全量基线运行（CP-C2）后移到"目前所有待合入的事项合入结束之后"（含 `feat/memlab-adapter` 整条分支、K-B 至 K-E、933 等）；整条分支的合入条件相应改为 CP-D（948）验收 + 用户确认 + M1，不再等基线。

未决：
- 全量花费上限：用户另定（试量实测：90 次约 ¥3.87，见 942）。
- PC0b 接口：效用层读取同一数据集与库，使"带/不带背景"可比；PC0b 单独成文。

## E10 检查点（号由主 session 派发令给出）

| CP | 内容 | 真实模型 | 依赖 |
|---|---|---|---|
| CP-A（937，已验收） | schemas、scorer、status、calibration | 否 | — |
| CP-B（938，已验收） | 数据集 v1（30 题独立库）与 `verify_dataset` | 否 | CP-A |
| CP-B2（新号） | 数据集 v2（共享库、诱饵、交叉核对 `audit.jsonl`）、`metrics.py` 与其类型、`verify_dataset` 扩展、指标校准测试 | 否 | CP-B |
| CP-C（942，代码与试量已验收） | 运行器、成本层、故障注入、5 题试量 | 试量用 Haiku | CP-B2 |
| CP-D（948） | 评分器、指标与报告支持 wiki 页（E4.3）、`sources.py`、报告头与可比条件扩展、`verify_treatment` 与哈希（E8）；纯 Fake | 否 | CP-C |
| 配置入口（1007） | 根目录 Pokemon/Memlab 运行配置归属说明；PC0 对 Memlab YAML 的显式选择与来源证据；R1/R2 根目录配置变体 | 否 | CP-D（代码已验收） |
| CP-C2（新号） | 第一层全量基线运行，基线落 `experiment/记忆展开优化实验/baseline/` | 是（Haiku，用户定上限） | CP-D 验收，且目前所有待合入事项合入结束（用户 2026-11-26 决议） |

- R1/R2 依次运行；R2（974）在 R1（973）之后且必须使用 1007 提供的配置选择入口与 R2 配置文件。1007 无模型调用，不依赖 CP-C2。
- 严格按前置顺序执行其它评测检查点；建议执行方：CP-B2 由 gpt 起草、设计侧逐题抽查并复核交叉核对，CP-C 派 gpt。
- 机械后果：`tests/` 新文件名全仓唯一；新增包须有统一出口；CRLF/LF 不得整文件翻转；`ruff check . && ruff format` 通过。

## E11 验收（设计侧）

1. 改动文件集合 = 汇报 = plan 清单；`git status --porcelain` 与 diff 对照。
2. JUnit 只读 `<testsuite>` 属性；失败名单对比基线。
3. CP-B2：v1 目录字节不变；`MANIFEST`、覆盖格、`hub_baits` 满足；`audit.jsonl` 无遗留 relevant/unsure；指标校准全部成立；对 `metrics.py` 临时改坏一处（如 k、阈值、保序）测试能抓到；逐题抽查迁移后的题至少 8 题与全部新增题。
4. CP-D：旧用例（无 wiki）结果与 v3.1 逐位相同；手造 wiki 页 Observation 覆盖：来源在范围内、来源越界（`wiki_scope_leak`）、来源含禁选键、无 Sources 节、万能页；`parse_sources` 的固定样例（围栏内的 `## Sources` 不算、列表前缀、`/memories/` 前缀）；`verify_treatment` 的接受与三类拒绝；临时改坏 `metrics.py` 的覆盖集一处，测试须抓到。
5. CP-C：每个数字能追溯到 `RunRecord` 与账本；花费未超上限；试量与全量之间有用户确认记录；基线记录与报告头版本字段齐全。

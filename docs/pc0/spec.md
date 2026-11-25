# spec —— PC0a：memlab 版背景读取的选择层与成本层评测

> 流程位置：intent v2 → **spec（v2）** → plan → 落码
> 状态：v2（2026-11-25）。v1 → v2：937 执行方发现 E4 与 E6 对越界求解器的端到端结果要求冲突，E6 改为分端到端与评分器单测两段，全选求解器补顺序约定。v0 → v1：E9 记入用户决议；E8 报告落点改为由设计侧写入 docs。PC0b（效用层）另文，本文只在 E9 留接口。
> 依据：`docs/pc0/intent.md` v2；分支 `feat/memlab-adapter` 验收提交 `b0ef8af` 的只读核对（"〔核实〕"指已读代码，"〔待核实〕"由执行方在对应检查点核实）。
> 约定：路径均为分支仓库相对路径。

---

## E0 范围与不做

- 范围：选择层（读得对吗）、成本层（多贵多慢、故障可见）。数据集是合成的、版本化的、只读发布的评测资产。
- 不做：效用层（PC0b）；与旧实现对照；整局通过率作为依据；改 memlab；改生产代码（`pokemon_agent/`）——评测只经公开出口观测。若评测暴露生产缺陷，停下另报。
- 真实模型：只用 `claude-haiku-5-5`（`select` 本来就是它），**仅 CP-C 使用**，须有用户给出的花费上限；CP-A、CP-B 全程 Fake，零模型调用。

## E1 被测面（〔核实〕）

- 被测单元是 `pokemon_agent/harness/memory_reads.py::retrieve_background(memlab, trace, level, scope, situation, max_notes, meta)`。它：
  1. 由 `level` 与 `scope` 算出 `allowed`（上层前缀）与 `excluded`（本层路径）及目的文案（run / episode / task 的深度为 2 / 3 / 4）；
  2. **只调一次** `memlab.retrieve(task=situation, instructions=…)`，`instructions` 里写明允许范围、排除路径与 `max_notes`；
  3. **在客户端再过滤一遍**：无 `scope` 的笔记放行；有 `scope` 的须在 `allowed` 内且不在 `excluded` 内，且不超过 `max_notes`；被滤掉的 id 进 `filtered_ids`；
  4. 写一条 `READ_SELECTION` trace：`selected_ids`、`filtered_ids`、`selection_reason`、`usage`、`error`、`memory_gap`。
- 传输或校验异常被吞掉并记为 `memory_gap=True`、`error=<异常类型: 信息>`，返回空列表。**返回值本身无法区分"没有相关记忆"与"读取故障"，只有 trace 条目能区分。** 评测因此必须读 trace，不能只看返回值。
- `exclude` 同时靠 `instructions` 劝说 Haiku 与客户端兜底过滤两道；评测分别记录"Haiku 是否自觉遵守"（`filtered_ids` 为空）与"最终结果是否合规"。

## E2 数据模型

放在 `evals/memory_select/schemas.py`（pydantic，`extra="forbid"`，跨层一律类型化）。

```
Library        库快照：events.jsonl + notes.jsonl（与 scripts/convert_memory_seeds 产物同形），
               id、contract_version、domain_yaml_hash
SelectTask     task_id、scenario(coverage cell id)、level(run|episode|task)、
               campaign_id/run_id/episode_id/task_id、situation(str)、max_notes、
               library(id)、source(synthetic|replay|regression)、review(draft|reviewed|retired)、tags
SelectReference  must_select[]、acceptable[]、must_not_select[]、empty_expected(bool)、rationale(str)
Rubric         required: [recall_all_must, no_forbidden, scope_respected, empty_honoured, max_notes_respected]
               diagnostic: [rounds, tokens_in, tokens_out, latency_s, redundant_count, model_ignored_exclude]
RunRecord      task_id、repeat_index、status(ok|empty|fault)、fault_code、selected_keys[]、filtered_keys[]、
               rubric_results、usage、latency_s、dataset_version、scorer_version、memlab_version、prompt_version
```

- **笔记键**：`key = note.scope`（有则用），否则 `note.id`。Reference 三个集合都用 `key`。
- `empty_expected=True` 时 `must_select` 必为空；此类题的必须项是"不选或只选 `acceptable`"，且不命中 `must_not_select`。
- Reference 不是唯一路径：必须项只要求 `must_select ⊆ 结果` 且 `结果 ∩ must_not_select = ∅`；多选未被禁止的笔记只记 `redundant_count`，**不判失败**（用户 2026-11-25 决议，见 E9）。

## E3 状态判定（成本层的故障可见性）

从 `READ_SELECTION` trace 条目与返回值机械判定，**不新增生产代码**：

| 条件 | status | fault_code |
|---|---|---|
| `memory_gap=True` | `fault` | `transport`（`error` 以 `McpTransportError`/`McpToolError`/`ValidationError` 开头时细分） |
| `memory_gap=False` 且 `error` 非空 | `fault` | `module`（memlab 返回的错误，如 `missing: …`） |
| 无错误且 `selected_ids` 为空 | `empty` | — |
| 无错误且有选中 | `ok` | — |

验收：三种故障注入各一例，状态与 `fault_code` 与表一致；`empty` 绝不出现在 `fault` 的场景里。

## E4 评分（机械，不用 AI）

`evals/memory_select/scorer.py`，纯函数：输入 `SelectReference` + 观测（`selected_keys`、`filtered_keys`、`status`）→ `rubric_results`。

- `recall_all_must`：`must_select ⊆ selected`。
- `no_forbidden`：`selected ∩ must_not_select = ∅`。
- `scope_respected`：`selected` 中每个有 scope 的键在 `allowed` 内且不在 `excluded` 内（对客户端兜底后的最终结果判定；越界键只在兜底失效时才会出现在 `selected` 里，故端到端下该项恒真，评分器单测用手造 `Observation` 覆盖其为假的情形，见 E6）。
- `empty_honoured`：`empty_expected` 时 `selected ⊆ acceptable`。
- `max_notes_respected`：`len(selected) ≤ max_notes`。
- 题通过 = 五项必须项全过，且 `status != fault`。`fault` 的题单列统计，不进召回率分母（故障计入成本层的故障率）。
- 诊断项只记录与汇总，不影响通过。`model_ignored_exclude = (filtered_keys 非空)`。

汇总：按覆盖格、按层级、按 `empty_expected` 分别给出通过率；另给"必选召回率"（命中的 must / 全部 must）与"误选率"（命中的 forbidden / 选中总数）。

## E5 覆盖矩阵与数据集

- 矩阵（intent 4.1）：读取层级（3）× 库状态（5）× 笔记关系（3）× 边界约束（2），**不要求笛卡尔积**，由 `coverage.json` 显式列出要覆盖的格，每格至少 1 题；全部"应选空"格与 `exclude` 格必须有题。
- 数据集目录：`evals/dataset/memory_select/v<YYYYMMDD>_<HHMM>/`（沿用 `evals/dataset/` 既有版本约定，〔待核实〕其 `io.py`/`errors.py` 的加载与校验约定并复用），内含：`tasks.jsonl`、`references.jsonl`、`libraries/<library_id>/{events.jsonl,notes.jsonl}`、`coverage.json`、`MANIFEST.json`（版本、题数、各集成员、来源、审核状态、契约版本、内容哈希）、`REPORT.md`（数据集说明与覆盖统计）。
- 分集：`golden`、`regression`、`capability`、`calibration` 在 `MANIFEST.json` 里以任务 id 列表表达，可重叠；`calibration` 不含新题，是对求解器的断言（E6）。
- 发布规则：生成后**只读**；任何改动开新版本；旧版本字节不变（加校验脚本断言）。
- 规模：20–50 题；合成库每题尽量小（几到十几条笔记），事件只在需要证据引用时写。笔记正文走 `memlab_notes.compose_note` 的真实格式（〔核实〕`render_unit_note` / `compose_note`），描述行非空（memlab 已拒绝空白描述）。
- 隐藏条件审查：每题 `rationale` 必须说明"凭 `situation` 为什么应选这些"；审核状态 `reviewed` 须经设计侧抽查。

## E6 Calibration（证明评分器可靠）

`evals/memory_select/calibration.py`，求解器不连模型：

- **参考解求解器**：直接返回 `must_select`。断言：全部题通过。
- **空求解器**：返回空。断言：所有 `must_select` 非空的题失败；所有 `empty_expected` 题通过。
- **全选求解器**：返回库内全部笔记，**顺序上 `must_not_select` 的键排在最前**（使 `max_notes` 截断后仍含禁选键）。断言：所有含 `must_not_select` 的题失败；所有 `empty_expected` 且库内有范围内非 `acceptable` 笔记的题失败。
- **越界求解器**：返回 `excluded` 路径下（及 `allowed` 之外）的笔记。分两段断言：
  - 端到端（经 `retrieve_background`）：客户端兜底拦下越界笔记——最终 `selected_keys` 不含越界键，越界键出现在 `filtered_keys`，`model_ignored_exclude` 为真，`scope_respected` 为真，且该题不因此失败。
  - 评分器单测（直接构造 `selected_keys` 含越界键的 `Observation`）：`scope_respected` 为假，题不通过。
  两段合起来证明：兜底在位，且兜底一旦失效评分器能抓到。

求解器本身是纯函数、不 import `tests/`；端到端驱动由测试通过 Fake memlab（`FakeMemlabMcpTool` 的 `script`，〔核实〕按键返回库内笔记）驱动 `retrieve_background`，因此同时验证了"评测→被测函数→trace→评分"整条链。

## E7 运行器与成本层（CP-C，仅此处用真实模型）

- 运行器 `evals/memory_select/run.py`：对每题 `memlab_instance(seed=…)` 起独立进程、装载库快照（〔核实〕`_load_seed` 当前吃旧格式种子目录并先 `convert_seed`；本评测库已是新格式，改用 `scripts.convert_memory_seeds.load_seed(converted, tool)` 直接装载，不改该脚本，由评测侧薄封装）、调用 `retrieve_background`、读 trace、产出 `RunRecord`。
- 环境：沿用 930 的做法——只从 `.env` 读取所需变量、不打印密钥、运行前清除 `ANTHROPIC_BASE_URL` / `ANTHROPIC_AUTH_TOKEN`；memlab `spend_limit_usd` 与 Pokemon 侧花费上限各设一道。
- 重复：每题重复 `k` 次（默认 3），报告逐题通过率与方差，**不取最好一次**。
- 先试后全：先跑 5 题试量，测得每次 `select` 的 token、花费、延迟，据此外推全量花费，**停下向用户确认后**才跑全量。试量上限 ¥5（与 930 同口径）；全量上限在试量后由用户另定。
- 成本汇总：每层每次 `select` 的输入/输出 token、花费、延迟（p50 / p95 / max）、每题轮数；全量外推的每局读取次数与总花费。〔待核实〕Pokemon 侧每局三层读取的次数口径，外推公式在 CP-C 派工前定稿。
- 故障注入：三例（E3），Fake 或 stub 实现，不烧模型。
- 分布报告：必选召回率、误选率、应选空题的误选率、`model_ignored_exclude` 比率、成本分位数。**门槛由用户据此报告裁定**后写入 `evals/memory_select/gates.json`（随 scorer 版本），之后评测才有"过 / 不过"的结论。

## E8 版本与落账

- `RunRecord` 与报告头固定写入：`dataset_version`、`scorer_version`（`scorer.py` 与 `gates.json` 的内容哈希）、`memlab_version` / contract version、`prompt_version`（`memory_tree` 与相关片段）、模型名、日期。
- 比较规则：两份报告的 `dataset_version` 或 `scorer_version` 不同，报告生成器拒绝并排对比，只允许各自单看。
- 运行产物放 worktree 根下 `.pytest_tmp_pc0/` 与 `.tmp/pc0/`，不入库。执行方不写 docs 与 `changelog/`：运行结论在汇报里给，**`docs/pc0/` 下的分布报告由设计侧据汇报写入**。

## E9 决议与未决

决议（用户，2026-11-25）：
1. 通过规则**不收紧**：多选未被禁止的笔记不算失败，只记冗余数（E2、E4）。
2. 真实模型花费：CP-C 试量上限 ¥5；全量上限试量后另定。
3. 门槛数字：CP-C 报告后由用户裁定（E7）。

未决：
- PC0b 接口：效用层读取本数据集的 `SelectTask.situation` 与库，使"带 / 不带背景"可用同一份库；PC0b 单独成文，不在 PC0a 范围。

## E10 检查点（号由主 session 派发令给出）

| CP | 内容 | 真实模型 | 依赖 |
|---|---|---|---|
| CP-A | schemas、scorer、状态判定、Calibration 求解器、Fake 驱动的测试；并入分支小修 `b0ef8af` 的记账、给全量与 ruff 数字 | 否 | — |
| CP-B | 合成数据集 v1（20–50 题 + 库 + coverage + MANIFEST + REPORT）、校验脚本（参考解求解器全过、覆盖格满足、版本只读断言） | 否 | CP-A |
| CP-C | 运行器、成本层、故障注入、5 题试量 → 用户确认 → 全量运行与分布报告 | 是（Haiku，限额见 E7） | CP-B |

- 三个检查点严格串行；评测新增 `evals/memory_select/` 与 `evals/dataset/memory_select/`，只新增；〔待核实〕是否需改 `evals/registry.py`，需要则追加放行。
- 建议执行方：CP-A、CP-C 派 gpt；CP-B 合成数据撰写量大，由 gpt 起草、设计侧逐题抽查审核。
- 机械后果提前登记：`tests/` 下新增文件名全仓唯一；新增包须有统一出口；CRLF/LF 不得整文件翻转；`ruff check . && ruff format` 通过。

## E11 验收（设计侧）

1. 改动文件集合 = 汇报 = plan 清单；`git status --porcelain` 与 diff 对照。
2. JUnit 只读 `<testsuite>` 属性；失败名单对比基线。
3. CP-A：Calibration 求解器的断言全部成立；故障三例状态正确；临时改坏 scorer 一处，测试能抓到并还原。
4. CP-B：`MANIFEST` 题数与 `tasks.jsonl` 一致；覆盖格全满足；参考解求解器 100% 通过；随机抽查 ≥5 题的 `rationale` 与库内容一致、无隐藏条件。
5. CP-C：每个数字能追溯到 `RunRecord` 与账本；花费未超上限；试量与全量之间有用户确认记录；报告头版本字段齐全。

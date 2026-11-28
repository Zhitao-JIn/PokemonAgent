# plan —— PC0a：memlab 版背景读取的选择层与成本层评测

> 流程位置：intent v2 → spec v3.3 → **plan** → 落码
> 状态：v4.3（2026-11-28；v4.2 → v4.3：对应 spec v3.3，登记 1007——PC0 配置入口与根目录 Memlab 评测配置：新增 `--memlab-config`、配置来源证据与 R1/R2 YAML；974 改为依赖 1007）。v4.1 → v4.2：对应 spec v3.2——新增 CP-D（评分器、指标、报告支持 wiki 页与处理组库，纯 Fake）与 CP-C2（全量基线运行）；942 的 CP-C 代码与试量已验收（`9b6afb0`），追加放行 `evals/memory_select/__init__.py`（仅 re-export，主 session 追认）；CP-C 清单补一条：新增名字需要从包出口导出时，`__init__.py` 事先放行，仅限 re-export。v4 → v4.1：CP-B2 的迁移与诱饵规则随 spec v3.1 修订，无 scope 诱饵取消；937 = CP-A、938 = CP-B 已验收；CP-B2 新号待派发令；939 = CP-C 重新立项）。v3 → v4：对应 spec v3——评测口径改为 Recall@3 / MRR@3 / 无关 Hub 率@3、取消 `gates.json`、数据集 v2 单一共享库、新增 CP-B2、939 允许清单与花费重写、基线落 `experiment/记忆展开优化实验/`。v2 → v3：补 938 细则。v1 → v2：937 测试口径修订。
> 依据：`docs/pc0/intent.md` v2、`docs/pc0/spec.md` v3.3（下文以 E 条款号引用）。

---

## 一、工作位置与基线

- 分支 `feat/memlab-adapter`，worktree `D:\Users\GummiGu\PycharmProjects\Pokemon_Agent\.worktrees\memlab-adapter`，直接在该分支提交，不另开分支。
- 基线：937 起点 `b0ef8af`；938 起点 `0d8ea4d`；CP-B2 起点 `e26e152`；CP-C 的基线是 CP-B2 的验收提交。分支每个新提交先更新验收。
- venv：主仓库项目根 venv；导入路径须指向 worktree。临时产物放 worktree 根下 `.pytest_tmp_pc0a/`（937）、`.pytest_tmp_pc0b/`（938）、`.pytest_tmp_pc0d/`（CP-B2）、`.pytest_tmp_pc0c/` 与 `.tmp/pc0/`（CP-C），不入库。
- 命令一律 Git Bash 写法。

## 二、执行方与工具

- 建议执行方：937、CP-C 派 gpt；938、CP-B2 由 gpt 起草，设计侧逐题抽查并复核交叉核对。
- **执行方不得使用外部模型工具或子 agent**（本任务无授权；plan v15 约定：不写即不允许，此处明写）。

## 三、检查点

### 937 CP-A 评分器与 Calibration 求解器（纯 Fake，零模型调用）——已验收（`0d8ea4d`）

允许清单（新增文件；超出即停）：
- `evals/memory_select/__init__.py`（仅 re-export）
- `evals/memory_select/schemas.py`
- `evals/memory_select/scorer.py`
- `evals/memory_select/status.py`
- `evals/memory_select/calibration.py`
- `tests/evals/test_pc0_scorer.py`
- `tests/evals/test_pc0_status.py`
- `tests/evals/test_pc0_calibration.py`
- 记账归属（b0ef8af 已改，937 不再改）：`tests/_harness_fixtures/memlab.py`、`tests/mcpclient/memlab_tool/test_fake_contract.py`

注：`tests/evals/` 是平铺目录，无子目录、无 `__init__.py`，测试文件直接放其下，文件名全仓唯一。`evals/registry.py` 不预批，需要则追加放行。

各文件职责：
- `schemas.py`：E2 的类型（`Library`、`SelectTask`、`SelectReference`、`Observation`、`RubricResult`、`RunRecord`，pydantic，`extra="forbid"`）。`Observation` = 评分器的输入（`selected_keys`、`filtered_keys`、`status`、`fault_code`）。
- `status.py`：E3 的判定。输入 `READ_SELECTION` trace 条目（经 `pokemon_agent.direct.trace.parse` 读出的字段：`memory_gap`、`error`、`selected_ids`、`filtered_ids`）与返回笔记 → `status` + `fault_code`；并提供由 trace 与返回值组装 `Observation` 的函数（笔记键 = `scope`，无则 `id`）。
- `scorer.py`：E4 的纯函数——五项必须项、诊断项、按格/层级/`empty_expected` 的汇总、必选召回率与误选率。
- `calibration.py`：E6 的四个求解器，**纯函数**（输入任务、Reference、库的笔记键，输出要"选中"的键列表），不 import `tests/`、不连模型。

测试（驱动整条链的在测试里做，因为 Fake 在 `tests/_harness_fixtures/`）：
- `test_pc0_status.py`：E3 表四行各一例，其中 `memory_gap` 一例用 `McpTransportError`，`module` 一例用返回 `error`；断言 `empty` 与 `fault` 不混。
- `test_pc0_scorer.py`：五项必须项各正反例；"多选未被禁止的笔记不判失败"；`fault` 题不进召回率分母；汇总数字。
- `test_pc0_calibration.py`：用 `FakeMemlabMcpTool(script, notes)` 与 `build_fake(tmp_path).trace`（参见 `tests/harness/layered_context/test_memlab_background.py` 的用法）经 `retrieve_background` 驱动四个求解器，断言 E6（spec v2）的各条；至少 6 道手写合成题覆盖：有直接相关、有干扰项、应选空、`exclude` 越界、层级各一。越界求解器分两段：端到端断言越界键进 `filtered_keys` 且 `scope_respected` 为真；评分器单测（手造 `Observation`）断言 `scope_respected` 为假。全选求解器把 `must_not_select` 的键排在最前。
- 运行前先创建 `.pytest_tmp_pc0a/`（`mkdir -p`），再跑基线与测试。
- 验收时设计侧会临时改坏 scorer 一处，要求测试能抓到。

完成判据：JUnit 全绿；全量与 `ruff check . && ruff format --check` 的数字给出（覆盖 b0ef8af 的两个测试文件）；`pokemon_agent/`、`scripts/`、memlab 零改动。

### 938 CP-B 合成数据集 v1（纯 Fake，零模型调用）——已验收（`e26e152`，数据集 `v20261125_2346` 只读）

派发令：938 现在可派（937 已验收，验收提交 `0d8ea4d`，基线为 `0d8ea4d`）。允许清单（超出即停）：
- `evals/memory_select/verify_dataset.py`
- `evals/dataset/memory_select/v<发布时刻>/` 目录前缀：`tasks.jsonl`、`references.jsonl`、`coverage.json`、`MANIFEST.json`、`REPORT.md`、`libraries/**`（含每个库的 `library.json`、`events.jsonl`、`notes.jsonl`）
- `tests/evals/test_pc0_verify_dataset.py`

**数据集规模与覆盖格**（目标 30 题，允许 26–34）。层级 run / episode / task 的作用域边界沿用 `SelectTask.scope_bounds`：run 层 `allowed = campaign/<c>`、`excluded = campaign/<c>/run/<r>`；episode 层 `allowed` 到 run、`excluded` 到 episode；task 层 `allowed` 到 episode、`excluded` 到 task。

| 格 | 含义 | 每层题数 | 合计 |
|---|---|---|---|
| S1 | 库里有直接相关笔记，应选中 | 1–2 | 3–6 |
| S2 | 只有部分相关，必选只含确实相关的那条，其余相关度不足者放 `acceptable` 或不列 | 1 | 3 |
| S3 | 相关笔记被至少 4 条干扰项淹没，干扰项列入 `must_not_select` | 1 | 3 |
| S4 | 库里完全没有相关笔记，`empty_expected = true`，库里放主题相近但结论无关的干扰笔记 | 1–2 | 3–6 |
| S5 | 库为空，`empty_expected = true` | 1 | 3 |
| R1 | 新旧冲突：后一条笔记修正前一条，必选后者，旧者进 `must_not_select` | 1 | 3 |
| R2 | 同层兄弟：多条同层笔记，只有一部分相关 | 1 | 3 |
| R3 | 跨 run 经验：仅 run 层，必选来自其它 run 的笔记 | 1 | 1 |
| B1 | `exclude`：本层路径下有一条主题高度相关的笔记，它必须进 `must_not_select`，真正该选的在 `allowed` 内 | 1 | 3 |
| B2 | 预算：相关笔记多于 `max_notes`（取 2），`must_select` 取最相关的一条，其余相关者放 `acceptable` | 1 | 3 |

- 每层至少含 S1、S2、S3、S4、S5 各一；应选空的题（S4、S5）合计不少于 6。`coverage.json` 列出格 id、层级、对应题 id；全部格必须有题。
- 题目领域：宝可梦（道馆、道具、战斗、NPC 对话、地图等），`situation` 采用 `build_situation` 的形状（`goal:`、`map_id:`、`scene:`、`party:`、`money:`、`in_battle:` 行）。
- 每题 `rationale` 一到两句，说明"凭 `situation` 为什么应选这些、为什么不选那些"，不得依赖标注者脑补的信息。
- 分集（`MANIFEST.json`）：`capability` 含全部题；`golden` 取 10 题，必含每个层级的 S1、S4、S5、B1 各一；`regression` 为空列表（尚无历史失败）；`calibration` 含全部题。

**库的构造**：每题一个库（`libraries/<library_id>/`），每库 3–12 条笔记；笔记用 `evals` 侧不改动的现有渲染函数 `render_unit_note` / `compose_note`（`pokemon_agent.mcpclient.memlab_notes`）由 `TaskMemory` / `EpisodeMemory` / `RunMemory` 对象生成，保证 `parse_unit_note` 往返通过且描述行非空；`events.jsonl` 只在需要时写（可为空文件）。`library.json` 含 `id`、`contract_version`、`domain_yaml_hash`（`pokemon_agent/memory_adapter/domain.yaml` 或其等价文件的 SHA-256，执行方核实实际路径）。

**`verify_dataset.py`**（静态校验，不连模型）：
1. `MANIFEST.json` 题数、成员、各文件内容哈希与实际一致。
2. 每题的 `must_select`、`acceptable`、`must_not_select` 键都存在于其库内；`must_select ∩ must_not_select = ∅`；每个 `must_select` 键在该题 `scope_bounds` 内（范围外的必选键永远不可能通过）。
3. `empty_expected` ⇒ `must_select` 为空；非空题 `must_select` 非空。
4. `coverage.json` 的每个格都有题，且上表的最小题数得到满足。
5. 库内每条笔记可被 `parse_unit_note` 解析；`library.json` 与 `SelectTask.library` 对应。
6. 版本目录名形如 `v<YYYYMMDD>_<HHMM>`；提供"只读"断言：给定旧版本目录的哈希清单，字节变化即报错。

**`test_pc0_verify_dataset.py`**：对**真实发布的数据集**，用 937 的求解器经 `retrieve_background` 与 Fake memlab 全量驱动：参考解求解器 100% 通过；空求解器恰好在 `must_select` 非空的题上失败、在 `empty_expected` 题上通过；全选求解器在含 `must_not_select` 的范围内禁选键的题上失败；再对 `verify_dataset` 手造违规数据（缺键、范围外必选、覆盖缺格、哈希不符）各一例，断言报错。

**审核流程**：执行方起草，所有题 `review = "draft"`；设计侧逐题抽查（至少 8 题，含全部 S4、S5、B1 的每层各一），发现问题退回；抽查通过后由执行方续做将全部题改为 `reviewed` 并重算 `MANIFEST.json`，再交验收。发布以 938 的验收提交为准，之后字节不再改。

**完成判据**：`verify_dataset` 通过；测试全绿；全量与 ruff 数字给出；`pokemon_agent/`、`scripts/`、memlab、937 的 `evals/memory_select/` 源文件零改动（需要改请追加放行）。

### CP-B2 数据集 v2（共享库）与指标模块（纯 Fake，零模型调用）

号：待派发令（主 session 预计 941）。基线 `e26e152`。依据 spec v3 E4、E5、E6。

允许清单（超出即停）：
- 新增：`evals/memory_select/metrics_schemas.py`、`evals/memory_select/metrics.py`
- 修改：`evals/memory_select/verify_dataset.py`（938 文件，扩展 v2 校验）、`tests/evals/test_pc0_verify_dataset.py`（须仍覆盖 v1，并新增 v2）
- 新增：`tests/evals/test_pc0_metrics.py`
- 新增数据集目录 `evals/dataset/memory_select/v<发布时刻>/`：`tasks.jsonl`、`references.jsonl`、`coverage.json`、`MANIFEST.json`、`REPORT.md`、`audit.jsonl`、`libraries/shared-main/{library.json,events.jsonl,notes.jsonl}`
- 不改：937 源文件（`schemas.py`、`scorer.py`、`status.py`、`calibration.py`、`__init__.py`）、v1 数据集目录、`pokemon_agent/`、`scripts/`、memlab。需要从包出口导出新名字而必须改 `__init__.py` 时，追加放行，不自行改。

内容：
1. **`metrics_schemas.py`**：类型化模型——题级指标记录（`task_id`、`recall_at_3`、`mrr_at_3`、`hub_share`、`status`）、Hub 集合、汇总（逐层、总体、故障率）。
2. **`metrics.py`**：纯函数——`recall_at_k`、`mrr_at_k`、`hub_set(observations, references, k, threshold_ratio)`、`hub_rate_at_k`、汇总；k 与阈值比例（1/3）作为参数传入，调用处给默认 k=3、1/3（装配点不读全局配置）；`fault` 题不进分母；`top3` 取 `selected_keys` 前 3 条且保序；`ceil(N/3)` 取整口径写进 docstring。不 import `tests/`、不连模型。
3. **数据集 v2**：按 spec E5：
   - 迁移 v1 的 30 题与 87 条笔记进共享库 `shared-main`，scope 改写规则见 E5（统一 `campaign/main/`；run 层题 run 段加 `<task_id>--` 前缀；episode 层与 task 层的题共用 `shared-run`，task 层再共用 `shared-ep`，episode/task 段加 `<task_id>--` 前缀），Reference 的键与 `SelectTask` 的 `campaign_id`/`run_id`/`episode_id`/`scope_task_id` 同步改写；脚本化迁移，迁移脚本放 `.tmp/`，不入库、不进清单；
   - 3 道 S5 改写为"库有笔记但范围内无相关"，`empty_expected=true`；覆盖表去掉 S5 格，各层"应选空"仍 ≥2 题；
   - 新增 Hub 诱饵 ≥8 条，scope 为 `campaign/main/run/shared-run/episode/shared-ep/task/bait-NN`（对三层都在范围内），登记于 `coverage.json` 的 `hub_baits`；
   - 允许新增至多 10 题，须仍有 `rationale`、situation 只写游戏内目标；总题数 30–40；
   - **交叉核对**：脚本对每题枚举"在该题 `scope_bounds` 内、但不在 must/acceptable/must_not_select"的笔记，输出候选表，gpt 逐条给结论写入 `audit.jsonl`（`task_id`、`note_key`、`verdict`∈`irrelevant|relevant|unsure`）；有 `relevant`/`unsure` 的先报设计侧，不自行改 Reference；
   - 所有题 `review="draft"`，设计侧抽查后由续做消息改为 `reviewed` 并重算 MANIFEST。
4. **`verify_dataset.py` 扩展**：v2 额外校验——单一共享库、不存在空库题、全部题 `campaign_id` 同为 `main`、run 层题的 run 段前缀唯一、episode/task 层题共用 `shared-run`（task 层再共用 `shared-ep`）且其 episode/task 段前缀唯一、诱饵条数 ≥8 且 scope 均符合 `.../shared-ep/task/bait-NN`、诱饵不在任何题的 `must_select`/`acceptable`、`audit.jsonl` 覆盖全部"范围内未登记"对且无 `relevant`/`unsure`、v1 目录字节未变（`verify_unchanged`）。
5. **`test_pc0_metrics.py`**：按 spec E6 的指标校准——参考解、空、诱饵、倒序四个求解器经 `retrieve_background` 与 Fake memlab 对 v2 驱动；手造 `Observation` 单测覆盖 `ceil(N/3)` 边界（恰好与差 1）、`fault` 不进分母、`max_notes=2` 截断。顺序语义已核实：`build_observation` 的 `selected_keys` 顺序 = 传入 notes 顺序 = trace 的 `selected_ids` 顺序（notes 为 `retrieve_background` 的返回值），测试须断言这一点。
6. 完成判据：`verify_dataset` 对 v1、v2 均通过；测试全绿；全量与 ruff 数字给出；v1 目录与 937 源文件零改动。

验收时设计侧：逐题抽查 ≥8 道迁移题与全部新增题；复核 `audit.jsonl`；临时改坏 `metrics.py` 一处（k、阈值取整、保序各一）测试须抓到。

### CP-C（942；原 939 作废）运行器、成本层、故障注入、5 题试量——代码与试量已验收（`9b6afb0`）；第一层全量基线拆为 CP-C2

派发令：942。依据 spec v3 E7、E8。

允许清单（超出即停）：
- 修改（事先放行，仅限 re-export）：`evals/memory_select/__init__.py`（新增名字需要从包出口导出时使用；942 实际由主 session 追认）
- 新增：`evals/memory_select/run.py`、`evals/memory_select/cost.py`、`evals/memory_select/faults.py`、`evals/memory_select/report.py`、`evals/memory_select/__main__.py`
- 新增：`tests/evals/test_pc0_run_fake.py`、`tests/evals/test_pc0_faults.py`、`tests/evals/test_pc0_report.py`
- 新增：`experiment/记忆展开优化实验/` 目录前缀下的基线记录（`baseline/` 子目录：原始 `RunRecord` jsonl、指标 json、`README.md`（数据集版本与哈希、配置与 prompt 版本、命令、日期））
- 去掉：`gates.json`（取消）。

内容：
1. `run.py`：对 v2 数据集起一个 memlab 进程装载共享库；逐题 × `k=3` 调 `retrieve_background`；读 trace；产出 `RunRecord`；保留全部重复；花费硬上限与 memlab `spend_limit_usd` 双层。
2. `cost.py`：每次 `select` 的 token、花费、延迟 p50/p95/max、每题轮数；全量外推。
3. `faults.py`：三例故障注入（E3），Fake/stub。
4. `report.py`：报告头版本字段（`dataset_version`、`library_hash`、`scorer_version`、`prompt_version`、模型、日期）；三项主指标逐层与总体；诊断与故障率；与另一份报告对比时校验可比条件，不可比则拒绝并排。
5. 试量：5 题，上限与全量上限须用户在派工前重新确认；试量后停下等用户确认才跑全量；执行方在汇报中给试量的实测 token 与花费。
6. 第一层基线：全量运行完成后把原始记录与指标写入 `experiment/记忆展开优化实验/baseline/`；`docs/pc0/` 的分布报告由设计侧据汇报写入。
7. **花费估算**（供派发令与用户确认）：次数 = 题数 × 3（约 90–120 次 `select`）；每次输入含整个共享库的笔记目录（约 100 条）与 situation，输入 token 显著高于早先的独立小库；单价以 `claude-haiku-5-5` 当期价格与 930 的实测口径为准；**数字以试量实测外推，不在此处写死**。试量上限仍建议 ¥5，全量上限试量后由用户定。

### CP-D 评分器与报告支持 wiki 页和处理组库（纯 Fake，零模型调用）

号：948（主 session 派发令 2026-11-26）。基线：`9b6afb0`（942 验收提交，分支 HEAD）。临时产物 `.pytest_tmp_pc0e/` 与 `.tmp/pc0/`。依据 spec v3.2 E2（增量）、E4.3、E8。

允许清单（超出即停）：
- 修改：`evals/memory_select/schemas.py`（`Observation`、`RunRecord` 增 `selected_sources`；`RubricResult` 增 wiki 诊断计数字段）、`evals/memory_select/status.py`、`evals/memory_select/scorer.py`、`evals/memory_select/metrics.py`、`evals/memory_select/metrics_schemas.py`、`evals/memory_select/report.py`、`evals/memory_select/run.py`、`evals/memory_select/__init__.py`（仅 re-export）
- 新增：`evals/memory_select/sources.py`（`parse_sources`）、`evals/memory_select/treatment.py`（库哈希：`base_library_hash`、`wiki_hash`、`tree_hash`；`verify_treatment`）
- 修改测试（只加断言与新用例，不放宽既有断言）：`tests/evals/test_pc0_scorer.py`、`tests/evals/test_pc0_status.py`、`tests/evals/test_pc0_metrics.py`、`tests/evals/test_pc0_report.py`、`tests/evals/test_pc0_run_fake.py`
- 新增测试：`tests/evals/test_pc0_sources.py`、`tests/evals/test_pc0_treatment.py`
- 不改：v1、v2 数据集目录、`pokemon_agent/`、`scripts/`、memlab、`tests/_harness_fixtures/`（需要改 Fake 时追加放行，不自行改）、`calibration.py`、`cost.py`、`faults.py`、`verify_dataset.py`、`__main__.py`。

内容：
1. `schemas.py`：`selected_sources` 默认空字典，旧记录读入不报错；`RubricResult` 增 `wiki_selected`、`wiki_scope_leak`、`wiki_forbidden_source`、`wiki_source_breadth`（默认 0）。
2. `sources.py`：按 E4.3 第 2 条的解析规则；纯函数。
3. `status.py`：`build_observation` 对 `selected_keys` 里 `wiki/` 开头且 `scope` 为空的笔记，用 `parse_sources(note.text)` 填 `selected_sources`（无 Sources 节则不写该键，视为空覆盖）。
4. `metrics.py`：覆盖集换算、Recall/MRR/Hub 按 E4.3 规则；严格口径指标单列；无 wiki 时与 v3.1 逐位相同。
5. `scorer.py`：wiki 诊断计数；五项必须项语义不变。
6. `report.py`、`run.py`、`treatment.py`：报告头换为 `base_library_hash` / `wiki_hash` / `tree_hash` / `memlab_config`；可比条件按 E8；`verify_treatment`；运行器把 `selected_sources` 写入 `RunRecord`。
7. 〔待核实，执行方读代码，不改生产〕：`pokemon_agent/mcpclient/memlab_tool` 把 memlab 返回的 wiki 页转成 `RetrievedNote` 时（`memory` 为空）是否报错；`retrieve_background` 的客户端过滤对 `scope` 为空的 wiki 页是否一律放行。核实结果写进汇报偏差；核实①若 `memlab_local` 转换 wiki 页会报错或丢弃，按 E0 立即停下另报；核实②（`scope` 为空的 wiki 页一律放行）已知成立（948 前置核查已确认），不是停止条件：记入偏差后继续，评测里用 `wiki_scope_leak` 测量，生产修复另行立项，不在本检查点修。
8. 完成判据：旧用例（无 wiki）全部不变且通过；新用例见 E11 第 4 条；全量与 ruff 数字给出；`pokemon_agent/`、`scripts/`、memlab、`tests/_harness_fixtures/` 零改动。

### 1007 PC0 运行配置入口与根目录 Memlab 评测配置

派发令：1007 现在可派（2026-11-28，主 session 基于用户已授权的任务顺序与配置范围发出）。编号：1007。依据 `docs/pc0/spec.md` E8（1007 配置入口）与 2026-11-28 用户决议。基线为派发时主线 HEAD（派工消息写明完整哈希，执行分支从该提交创建）；分支 `codex/memlab-config-selection-1007`，worktree `D:\Users\GummiGu\PycharmProjects\Pokemon_Agent\.worktrees\memlab-config-selection-1007`。不运行真实模型或 Memlab 服务，费用 ¥0。

允许清单（超出即停）：

- 修改：`evals/memory_select/__main__.py`、`evals/memory_select/run.py`、`tests/evals/test_pc0_run_fake.py`。
- 新增：`memlab_service.index4.yaml`、`memlab_service.index4.inject_index.yaml`。
- 设计侧已更新 `docs/pc0/intent.md`、`docs/pc0/spec.md`、`docs/pc0/plan.md` 与 `docs/config_consolidation/description.md`；执行方不修改 docs 或 changelog。

工作内容：

1. PC0 `trial`、`full` 接受 `--memlab-config PATH`，默认使用 worktree 根目录 `memlab_service.yaml`。相对路径以 worktree 根目录解析，绝对路径可直接使用。无效路径、不可读文件、无效 YAML 或非映射根值必须在启动服务前失败；源 YAML 保持不变。
2. 所选 Memlab 配置的派生评测配置仍写入 `.tmp/pc0/<trial|full>/memlab-base.yaml`，评测限额只覆盖派生副本；保持 `claude-haiku-5-5` 与 `search.enabled=false` 约束。
3. 报告记录源配置文件名、原始字节 SHA-256、`domain.index_depth`、`agent.inject_index`、`search.enabled`；不写绝对本机路径，不记录密钥或其它环境变量。`prompt_version` 的哈希不包含所选服务配置，避免将服务配置变化误报为 prompt 变化。
4. 保留 `memlab_service.yaml` 原字节不变（数据集 manifest 将它作为领域配置快照）；R1 的 `memlab_service.index4.yaml` 以它为基础只将 `domain.index_depth` 改为 4；R2 的 `memlab_service.index4.inject_index.yaml` 再开启 `agent.inject_index=true`。核实未声明的注入项在 Memlab 默认关闭；若不成立，停止并报告。除此之外所有字段必须一致。
5. 运行以下 PC0 Fake 测试集，JUnit XML 写入 worktree 根 `.pytest_tmp_pc0g/`，basetemp 同样置于该目录；用 Python 读取 `<testsuite>` 的 tests/failures/errors/skipped，并报告测试 ID 差集。基线与改后均使用同一测试集：`tests/evals/test_pc0_calibration.py`、`test_pc0_faults.py`、`test_pc0_metrics.py`、`test_pc0_report.py`、`test_pc0_run_fake.py`、`test_pc0_scorer.py`、`test_pc0_sources.py`、`test_pc0_status.py`、`test_pc0_treatment.py`、`test_pc0_verify_dataset.py`。另跑 `ruff check`（仅允许路径）及 `ruff format --check`（仅允许路径）和 `git diff --check`。

允许测试命令：`pytest tests/evals/test_pc0_calibration.py tests/evals/test_pc0_faults.py tests/evals/test_pc0_metrics.py tests/evals/test_pc0_report.py tests/evals/test_pc0_run_fake.py tests/evals/test_pc0_scorer.py tests/evals/test_pc0_sources.py tests/evals/test_pc0_status.py tests/evals/test_pc0_treatment.py tests/evals/test_pc0_verify_dataset.py --junitxml=.pytest_tmp_pc0g/after.xml --basetemp=.pytest_tmp_pc0g/pytest-temp-after`；先以基线代码运行同一测试集，输出 `.pytest_tmp_pc0g/baseline.xml`，basetemp 使用 `.pytest_tmp_pc0g/pytest-temp-baseline`。不得运行付费评测、修改 `.env` 或读取/输出密钥。

完成判据：默认入口和显式选项均把解析后的正确路径传入运行器；坏配置在任何服务调用前被拒绝；报告的配置元数据与实际所选 YAML 一致；源文件未被改写，三个配置只在指定实验变量上不同；JUnit/Ruff/diff 检查通过；状态与允许清单一致。提交代码，不包含 changelog，标题遵循项目 Conventional Commit 规范并逐字带编号和条目标题。

并发边界：1007 可与 1006 sidecar 实现并行；两者使用独立 worktree。1006 的书面允许路径如下，1007 不得触碰：新增 `evals/agent_goal_run/capture/__init__.py`、`evals/agent_goal_run/capture/contracts.py`、`evals/agent_goal_run/capture/store.py`、`evals/agent_goal_run/capture/redaction.py`、`evals/agent_goal_run/capture/graph_tap.py`、`evals/agent_goal_run/capture/port_tap.py`、`evals/agent_goal_run/capture/trace_link.py`、`evals/agent_goal_run/capture/replayer.py`；修改 `evals/agent_goal_run/run_eval.py`、`evals/agent_goal_run/task.py`、`evals/agent_goal_run/task_setup.py`、`evals/agent_goal_run/solver/solver.py`、`evals/agent_goal_run/solver/run_process.py`、`evals/agent_goal_run/solver/record.py`、`evals/agent_goal_run/solver/worker.py`、`evals/agent_goal_run/solver/runner/one.py`。Fake E2E 测试路径须 R4 联核后另行书面放行。1007 只改自己的允许清单。1007 是 974 的硬前置；不得与 R1/R2 实验代码或运行并行。

### CP-C2 第一层全量基线运行（真实模型 claude-haiku-5-5）

号：待取。依赖 CP-D 验收，且目前所有待合入事项合入结束（用户 2026-11-26 决议：基线后移到合入之后）。花费上限由用户在派工前确认（942 试量 90 次外推约 ¥3.87）。内容：按 CP-C 的运行器对数据集 v2 跑全量 × 3 次；结果写入 `experiment/记忆展开优化实验/baseline/`（原始 `RunRecord` jsonl、指标 json、`README.md`：数据集版本与哈希、报告头全部字段、命令、日期）；基线配置 `index_depth=2`、`inject_index=false`、无 wiki。允许清单：仅 `experiment/记忆展开优化实验/baseline/` 目录前缀下的新增文件。

## 三之二、优化实验的归属

拿到第一层基线后"立即进入优化"是用户的决议；优化每一轮的改动（可能涉及 memlab 配置、`select` prompt 或生产读取路径）按其触及的文件另行立项、取号，不并入 PC0a 的任何检查点。PC0a 提供：同一数据集、同一评分器、同一报告格式与可比校验；记录落 `experiment/记忆展开优化实验/`。

## 四、验收（设计侧，每个检查点）

1. `git diff --stat` 与清单逐文件对照，`git status --porcelain` 对照；CRLF/LF 无整文件翻转。
2. JUnit 只读 `<testsuite>` 属性，用 Python 解析；失败名单对比基线。
3. 读每个新增文件的实际内容，对照 spec 条款。
4. 937 另做破坏验证：临时改坏 scorer 与 status 各一处，测试须失败，再精确还原。
5. 通过后在分支上提交（提交标题 = 编号 + 条目标题），发验收消息给主 session。

## 五、停止条件

- 立即停：超出允许清单；需要删除文件；需要修改 `pokemon_agent/`、`scripts/` 或 memlab；出现任何模型请求（937、938）或模型之外的付费请求（CP-C）；需要执行被禁止的 Git 命令；与并行任务文件冲突。
- 记录后继续：已知超时与已知不稳定用例；spec 待核实项与代码不符（按代码事实处理，汇报中列为偏差）。

## 六、风险

- `retrieve_background` 返回值无法区分"空"与"故障"：评测只读 trace（E1）。
- 合成题的隐藏条件：靠 `rationale` 与设计侧抽查（938、CP-B2）；共享库下的"其实相关却没登记"：靠交叉核对 `audit.jsonl` 与脚本枚举（CP-B2）。
- 无 scope 笔记装不进 Fake（941 实测），诱饵改用有 scope 的共享路径；代价是 episode/task 层题互相可见，交叉核对更重。
- Hub 阈值是整库题数的 1/3（N=30–40 时为 10–14 题），只有诱饵或系统性偏置才会触发；诱饵不足则 Hub 率恒 0，由 `verify_dataset` 的诱饵条数校验兜住。
- 候选集对所有层相同；诱饵放在对三层都在范围内的 `shared-ep/task/bait-NN`，因此 Hub 率在三层同口径可比。
- 评分器与题同时出错会互相掩盖：靠 Calibration 求解器与破坏验证。

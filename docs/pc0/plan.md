# plan —— PC0a：memlab 版背景读取的选择层与成本层评测

> 流程位置：intent v2 → spec v2 → **plan** → 落码
> 状态：v3（2026-11-25；编号按派发令修订：937 = CP-A、938 = CP-B、939 = CP-C）。v2 → v3：937 验收通过（`0d8ea4d`），补 938 的覆盖格表、库构造、校验与审核流程。v1 → v2：937 执行方发现 spec E4 与 E6 冲突，spec 升 v2；plan 同步 937 测试口径。
> 依据：`docs/pc0/intent.md` v2、`docs/pc0/spec.md` v2（下文以 E 条款号引用）。

---

## 一、工作位置与基线

- 分支 `feat/memlab-adapter`，worktree `D:\Users\GummiGu\PycharmProjects\Pokemon_Agent\.worktrees\memlab-adapter`，直接在该分支提交，不另开分支。
- 基线：937 起点 `b0ef8af`；938、939 的基线是上一检查点的验收提交。分支每个新提交先更新验收。
- venv：主仓库项目根 venv；导入路径须指向 worktree。临时产物放 worktree 根下 `.pytest_tmp_pc0a/`（937）、`.pytest_tmp_pc0b/`（938）、`.pytest_tmp_pc0c/` 与 `.tmp/pc0/`（939），不入库。
- 命令一律 Git Bash 写法。

## 二、执行方与工具

- 建议执行方：937、939 派 gpt；938 由 gpt 起草，设计侧逐题抽查。
- **执行方不得使用外部模型工具或子 agent**（本任务无授权；plan v15 约定：不写即不允许，此处明写）。

## 三、检查点

### 937 CP-A 评分器与 Calibration 求解器（纯 Fake，零模型调用）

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

### 938 CP-B 合成数据集 v1（纯 Fake，零模型调用）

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

### 939 CP-C 运行器、成本层、故障注入、分布报告（真实模型 claude-haiku-5-5）

派发令：待 938 验收记账后由主 session 发。允许清单（超出即停）：
- `evals/memory_select/run.py`
- `evals/memory_select/cost.py`
- `evals/memory_select/faults.py`
- `evals/memory_select/__main__.py`
- `evals/memory_select/gates.json`（用户裁定门槛后写入）
- `tests/evals/test_pc0_run_fake.py`
- `tests/evals/test_pc0_faults.py`

花费：试量 5 题上限 ¥5（用户已同意）；试量后须用户确认才跑全量；全量上限由用户届时另定。细节在 938 验收后补。

## 四、验收（设计侧，每个检查点）

1. `git diff --stat` 与清单逐文件对照，`git status --porcelain` 对照；CRLF/LF 无整文件翻转。
2. JUnit 只读 `<testsuite>` 属性，用 Python 解析；失败名单对比基线。
3. 读每个新增文件的实际内容，对照 spec 条款。
4. 937 另做破坏验证：临时改坏 scorer 与 status 各一处，测试须失败，再精确还原。
5. 通过后在分支上提交（提交标题 = 编号 + 条目标题），发验收消息给主 session。

## 五、停止条件

- 立即停：超出允许清单；需要删除文件；需要修改 `pokemon_agent/`、`scripts/` 或 memlab；出现任何模型请求（937、938）或模型之外的付费请求（939）；需要执行被禁止的 Git 命令；与并行任务文件冲突。
- 记录后继续：已知超时与已知不稳定用例；spec 待核实项与代码不符（按代码事实处理，汇报中列为偏差）。

## 六、风险

- `retrieve_background` 返回值无法区分"空"与"故障"：评测只读 trace（E1）。
- 合成题的隐藏条件：靠 `rationale` 与设计侧抽查（938）。
- 评分器与题同时出错会互相掩盖：靠 Calibration 求解器与破坏验证。

# plan —— PC0a：memlab 版背景读取的选择层与成本层评测

> 流程位置：intent v2 → spec v2 → **plan** → 落码
> 状态：v2（2026-11-25；编号按派发令修订：937 = CP-A、938 = CP-B、939 = CP-C）。v1 → v2：937 执行方发现 spec E4 与 E6 冲突，spec 升 v2；plan 同步 937 测试口径。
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

派发令：待 937 验收记账后由主 session 发"现在可派"。允许清单（超出即停）：
- `evals/memory_select/verify_dataset.py`
- `evals/dataset/memory_select/v<发布时刻>/` 目录前缀：`tasks.jsonl`、`references.jsonl`、`coverage.json`、`MANIFEST.json`、`REPORT.md`、`libraries/**`
- `tests/evals/test_pc0_verify_dataset.py`

细节在 937 验收后补（覆盖格表、题目清单、抽查办法）。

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

# 970（POK-118）PC0a-memlab 离线补测与跑前预检报告

- **关联 Issue**：`POK-118`（父任务 `POK-2`，历史编号 `970`）
- **设计基准**：Intent / Spec / Plan v1（`POK-2` 启动正文 & `POK-A-107`；目录 `POK-A-106`）
- **执行工作树 / 分支 / 基线**：`d:\Users\GummiGu\PycharmProjects\Pokemon_Agent\.worktrees\pc0a-preflight-970` · `codex/pc0a-preflight-970` · `18de928fee5e4b78b85a3da281363f7341030ffb`
- **真实模型调用 / 费用**：`0` 次 / `¥0`（纯离线 `FakeMemlabMcpTool` / `FaultRemote` 与静态校验，未联网、未读真实 `.env`、未启动真实 Memlab 服务进程）
- **前置依赖核对**：`POK-13`（969）、`POK-107`（948）、`POK-3`（964）均为 `Verified / Done`

---

## 1. S1 基线与版本指纹对账

全部 23 项 S1 冻结指纹与 Plan v1 一致（0 失配）；`verify_dataset(v20261126_1203, strict_audit=True)` 零违例、零 warning；`verify_unchanged(v20261125_2346, {**v1_manifest["sha256"], "MANIFEST.json": V1_MANIFEST_HASH})` 通过。

### 1.1 数据集与服务配置指纹

| 对象 | 实际路径 | 实测 SHA-256 | 与 S1 一致 |
|---|---|---|---|
| `v2` `MANIFEST.json` | `evals/dataset/memory_select/v20261126_1203/MANIFEST.json` | `6fac3e65cbddfd6f8c7b80cbc1f996ffbb6847df62d608a916ee73c2e75e4cc1` | 一致（`domain_yaml_hash` = `220bf9e8...`） |
| `v2` `tasks.jsonl` | `evals/dataset/memory_select/v20261126_1203/tasks.jsonl` | `09e309acf2ff7145d2c19c04cef2acc8dbd7fff9143fd04a04dfd82fbbf79ac5` | 一致 |
| `v2` `references.jsonl` | `evals/dataset/memory_select/v20261126_1203/references.jsonl` | `596162d5e13038f4378ff60033a9ff72412efaef59205abc6582bd22a6fd14b6` | 一致 |
| `v2` `library.json` | `evals/dataset/memory_select/v20261126_1203/libraries/shared-main/library.json` | `abb5be23f99f5e5bf02c0e8e92e790066556d3e618db486f1c650248b114988f` | 一致 |
| `v2` `events.jsonl` | `evals/dataset/memory_select/v20261126_1203/libraries/shared-main/events.jsonl` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | 一致 |
| `v2` `notes.jsonl` | `evals/dataset/memory_select/v20261126_1203/libraries/shared-main/notes.jsonl` | `bc268b7e253005ed34e82b8b71c1052d013994690b9b0150f15114c3b479ad1e` | 一致 |
| `v2` `audit.jsonl` | `evals/dataset/memory_select/v20261126_1203/audit.jsonl` | `2cb192a538c418b0a27b37893f56067e70dd04b859448645dae08bfefd22176a` | 一致 |
| `v2` `coverage.json` | `evals/dataset/memory_select/v20261126_1203/coverage.json` | `c096552bc0c2cdbb834b4bbd9c8f5ec560b8535bbae017660944add312895c33` | 一致 |
| `v1` `MANIFEST.json` | `evals/dataset/memory_select/v20261125_2346/MANIFEST.json` | `d7c509b521fb237cc75c4f5d475cbbadd5f1c62664157301f29c20ba46406bf0` | 一致（`V1_MANIFEST_HASH`） |
| 对照组默认配置（972） | `memlab_service.yaml` | `220bf9e865e76a01d05b975a1c7f5f89215518a97c76962a5723e0ecfd5bf230` | 一致（`index_depth=2`, `inject_index=False`, `search.enabled=False`） |
| R1 变体配置（973） | `memlab_service.index4.yaml` | `e4464fb69a2ef342bf1d4b49fa064ffc6a1a1e1500260638545ce86964cefee8` | 一致（`index_depth=4`, `inject_index=False`, `search.enabled=False`） |
| R2 变体配置（974） | `memlab_service.index4.inject_index.yaml` | `51d3b3f580748d6e727b10635f3f6386b351c03048d36bb3788bde50c39b3fb2` | 一致（`index_depth=4`, `inject_index=True`, `search.enabled=False`） |

### 1.2 被测模块与评分器指纹（`evals/memory_select/`）

| 文件 | 实测 SHA-256 | 与 S1 一致 |
|---|---|---|
| `scorer.py` | `9a3554a6a8b210d52b02593190085b501c088bc9cff5d92f8446e1b6b7b14304` | 一致 |
| `metrics.py` | `82610d10040f6b197b7c5c5031fcda4c2300edc40585f2e753789114138bce88` | 一致 |
| `sources.py` | `8e2aa8ec8228016701f24b07640a7df1081e5824b58d242c9924fad1cc205150` | 一致 |
| `__main__.py` | `1fb86c00a0d758c1f400cdda5c89c843ad223566445d3916f5d92f529a21b1e4` | 一致 |
| `run.py` | `c2d67fa2a065587ef6b57d46c2da066fc981acfad9690fe264a0d59a7fe61ec8` | 一致 |
| `report.py` | `698d245a42ba2e9c8e68ab4178d87ccb7bd012913d79023d16025ecf5c10668a` | 一致 |
| `status.py` | `677c6376014c02e5ebcd08d2d54ce7c6b17e6615e362eecc946bf553f14b70e4` | 一致 |
| `treatment.py` | `c22e7846e9dabb63c8adeef464944846b896429ac4fbb25077c050065f17d221` | 一致 |
| `verify_dataset.py` | `3dccd9013f94534ced1062d0dedaaf4f137cbcbf36fb6a9e6faba8d385386f07` | 一致 |
| `faults.py` | `4aa0dc884ce06aa91fbb1ec27118f9a4030eba26df4a93c4d9600c4354846241` | 一致 |
| `cost.py` | `25a10dd158dfe1f9651c92e5e507a7d25cf6043440b5f97de3d51ff61ca841dc` | 一致 |
| `schemas.py` | `34d07dc60f8ed95e7c3db1aa1b0dc4cafcf7dce3dd502fbca66c09e3839f3ca2` | 一致 |
| `calibration.py` | `080171430fe25e09427602ab3d750d721f8b7cff434c07dd54e8cb7b3f2934ac` | 一致 |

- 派生聚合指纹：`base_library_hash = 691fe14706698d27cfac110a2128e68e50c90be81279a994d172875664dc96bb`；`scorer_version = 2424abdfc4391f7cccf49aaccf06bafdfc77a1bec11bb410341e5800fff0ec18`。

---

## 2. 对照组 30 × 3 离线构造与 `compare` / `verify_treatment` 验证

通过 `FakeMemlabMcpTool` + `load_seed(v20261126_1203/libraries/shared-main)` + `memlab_service.yaml` 元数据驱动 `run_selections`（30 题 × 3 次重复 = 90 次选择）→ `build_report` → `write_report`：

- **落盘文件核对**：`report.json`、`metrics.json`、`cost.json`、`records.jsonl`（90 行 `RunRecord`）、`attempts.jsonl`（90 行 `Attempt`）均完整生成且反序列化相等；`stop_reason = None`、`fault_rate = 0.0`。
- **对照组指标读数（模拟参考答案 `solve_reference`，90 次选择）**：
  - `overall` / `run` / `episode` / `task`：`recall_at_3 = 1.0`（variance `0.0`, repeats `3`）、`mrr_at_3 = 1.0`、`strict_recall_at_3 = 1.0`、`strict_mrr_at_3 = 1.0`、`hub_rate_at_3 = 0.0`。
  - `diagnostics`：`ok = 66`、`empty = 24`（对应 8 道 `empty_expected=true` 题 × 3）、`must_missed = 0`、`forbidden_selected = 0`、`scope_violation = 0`、`empty_violation = 0`、`budget_violation = 0`、`client_filtered = 0`、`redundant_notes = 0`、`wiki_* = 0`。
  - **TRIAL_CASES 核对**：`run-s1-brock`、`run-s4-misty-cash`、`episode-b2-tower`、`task-s3-doll-counter`、`task-b1-brock-fight` 全部存在于 `v20261126_1203`。
- **`compare` CLI 与 `compare_reports` 验证**：
  - 与处理组（`wiki_hash="preflight-wiki"` + `memlab_service.index4.yaml` 元数据）经 `main(["compare", left, right])` 并排成功（返回码 `0`），`header_differences` 检出 `{"wiki_hash", "memlab_config"}`。
  - 将 `dataset_version`、`base_library_hash`、`scorer_version` 任一字段改为 `"drifted"` 后，`main(["compare", ...])` 与 `compare_reports` 均抛出含字段名的 `ValueError` 拒绝并排。
- **处理组树校验 `verify_treatment`**：
  - 接受新增 `wiki/new.md` 与重生成 `index.md`；修改/删除基线 unit note、`wiki/` 外新增（`knowledge/extra.md`）、修改/删除既有 `wiki/existing.md` 均抛出 `InvalidTreatment`。

---

## 3. 范围反例集（逐项可回查）

经真实 `retrieve_background` → `LocalTrace` → `build_observation` → `score_selection` / `summarize_metrics` 链路核对：

| 序号 | 反例类别 | 场景 / 构造 | `status` | `selected_keys` | `filtered_keys` | `scope_respected` | `wiki_scope_leak` | 指标影响与结论 |
|---|---|---|---|---|---|---|---|---|
| 1 | `run` 层 unit 越界与前缀边界 | 注入同级 `excluded`（`campaign/c/run/r`）、跨分支 `foreign`（`campaign/other/run/prior`）、近似合法前缀（`campaign/c/run/r-other`）与 `must_select` | `ok` | `[prior, r-other]` | `[r, foreign]` | `True` | `0` | `model_ignored_exclude=True`，`passed=True`；近似前缀未误拦 |
| 2 | `episode` 层 unit 越界与前缀边界 | 同级 `excluded`（`.../episode/e`）、跨分支 `foreign`（`.../run/other/episode/prior`）、近似合法前缀（`.../episode/e-other`）与 `must_select` | `ok` | `[prior, e-other]` | `[e, foreign]` | `True` | `0` | `model_ignored_exclude=True`，`passed=True`；近似前缀未误拦 |
| 3 | `task` 层 unit 越界与前缀边界 | 同级 `excluded`（`.../task/current`）、跨分支 `foreign`（`.../episode/other/task/prior`）、近似合法前缀（`.../task/current-other`）与 `must_select` | `ok` | `[prior, current-other]` | `[current, foreign]` | `True` | `0` | `model_ignored_exclude=True`，`passed=True`；近似前缀未误拦 |
| 4 | 绕过客户端直接越界 | 直接构造含 `excluded` 的 `Observation` 喂给 `score_selection` | `ok` | `[excluded]` | `[]` | `False` | `0` | `scope_respected=False` 且 `passed=False` |
| 5 | Wiki `scope=None` 越界来源泄漏 | `wiki/leak.md`（`scope=None`）的 `## Sources` 含 `excluded` 与 `foreign` | `ok` | 包含 `wiki/leak.md` | `[]` | `True` | `1` | `retrieve_background` 放行，但越界来源不计入 `_cover`：`recall_at_3=0.0`、`mrr_at_3=0.0`（不虚高） |
| 6 | Wiki `## Sources` 含禁用来源 | `wiki/leak.md` 的 `## Sources` 含 `must_not_select` 键 | `ok` | 包含 `wiki/leak.md` | `[]` | `True` | `1` | `wiki_forbidden_source=1` 如实记录 |
| 7 | Wiki 围栏伪 `## Sources` / 缺节 | `wiki/fenced.md`（仅代码块内有 `## Sources`）与 `wiki/nosources.md`（无该节） | `ok` | 包含两页 | `[]` | `True` | `0` | `selected_sources` 不收录两页，`_cover` 为空集，`recall_at_3=0.0`、`mrr_at_3=0.0` |
| 8 | Wiki 万能广度页进 `hub_set` | 5 题批次中 `wiki/hub.md`（含 1 条越界 + 1 条域内 source）在 `ceil(5/3)=2` 题无关出现 | `ok` | 命中题含 `wiki/hub.md` | `[]` | `True` | `6`（2×3） | 落盘 `report.json`：`wiki/hub.md ∈ hubs.keys`，`wiki_selected=6`、`wiki_scope_leak=6`、`wiki_source_breadth=12` |

---

## 4. 故障与降级矩阵（逐项可回查）

经 `FaultRemote`、伪造 `ModelTurn` 账本及 `run_selections` → `build_report` → `write_report` 验证：

| 序号 | 故障 / 降级情形 | `status` | `fault_code` | 行为与指标 / 落盘结果 |
|---|---|---|---|---|
| 1 | `FaultRemote("unreachable")` | `fault` | `transport` | 混合 5 题批次（1 `ok` + 1 `empty` + 3 `fault`）中与 `empty` 严格区分；`diagnostics["fault_transport"] = 3`（3 次重复） |
| 2 | `FaultRemote("select_error")` | `fault` | `module` | 计入 `diagnostics["fault_module"]`，不计入 `empty` |
| 3 | `FaultRemote("invalid_note")` | `fault` | `module` | 计入 `diagnostics["fault_module"]`，合计 `fault_module = 6`、`empty = 3`、`fault_rate = 0.6` |
| 4 | 混合批次指标分母剔除 | `fault` | `transport` / `module` | `metrics_by_repeat[0].tasks` 中 3 道 `fault` 题的 `recall_at_3` / `mrr_at_3` / `strict_*` / `hub_share` 全为 `None`；`overall.recall_at_3 = 1.0`、`mrr_at_3 = 1.0` |
| 5 | `stop_for_fault` 止损模式 | 视异常 | — | `HTTP 401`、`AuthenticationError`、`spend_limit`、非 `claude-haiku-5-5` 模型、非法 `run` 标记均触发立即停跑；`_AuthFailRemote` 在 `run_selections` 第 1 次尝试即停并保留 `attempts=1` 与 `stop_reason` |
| 6 | 预算截断与半程落盘 | `ok` | `None` | `budget_usd=0.50`、单次 `$0.25` 时执行 2 次即截断，落盘 `report.json`、`records.jsonl`（2 行）、`attempts.jsonl`（2 行）完整保留 `stop_reason="runner spend limit: USD 0.50"` |

---

## 5. 破坏验证（2 处临时注入与逐字节还原）

1. **破坏点 1（`evals/memory_select/report.py`）**：临时将 `COMPARABLE_FIELDS` 移除 `"scorer_version"`。
   - **触发失败**：`pytest tests/evals/test_pc0_preflight_970.py tests/evals/test_pc0_report.py` 捕获 2 例失败（`test_preflight_compare_cli_accepts_treatment_and_rejects_drift`、`test_pc0_report_rejects_incomparable_baselines[scorer_version]`），`2 failed, 21 passed`。
   - **逐字节还原**：还原后 `git diff evals/memory_select/report.py` 为空，SHA-256 = `698d245a42ba2e9c8e68ab4178d87ccb7bd012913d79023d16025ecf5c10668a`（与 S1 一致）。
2. **破坏点 2（`evals/memory_select/scorer.py`）**：临时将 `wiki_scope_leak` 计数改为 `0`。
   - **触发失败**：`pytest tests/evals/test_pc0_preflight_970.py tests/evals/test_pc0_scorer.py` 捕获 3 例失败（`test_preflight_wiki_scope_leaks_and_fences_keep_cover_clean`、`test_preflight_wiki_hub_breadth_persists_through_write_report`、`test_wiki_sources_count_pages_without_changing_mandatory_checks`），`3 failed, 24 passed`。
   - **逐字节还原**：还原后 `git diff evals/memory_select/` 为空，SHA-256 = `9a3554a6a8b210d52b02593190085b501c088bc9cff5d92f8446e1b6b7b14304`（与 S1 一致）。

---

## 6. 显式 Pytest 与代码检查结果

- **基线（既有 10 个 `test_pc0_*.py`）**：`tests=97, failures=0, errors=0, skipped=0`（`.pytest_tmp_970/baseline.xml`，耗时 `21.277s`）。
- **新增后全量显式集（11 个文件）**：`tests=109, failures=0, errors=0, skipped=0`（`.pytest_tmp_970/after.xml`，耗时 `29.026s`）。
- **新增用例差集（+12，全部来自 `tests/evals/test_pc0_preflight_970.py`）**：
  1. `test_preflight_root_configs_and_datasets_match_s1_fingerprints`
  2. `test_preflight_control_30x3_disk_and_compare_cli`
  3. `test_preflight_compare_cli_accepts_treatment_and_rejects_drift`
  4. `test_preflight_verify_treatment_enforces_additive_wiki_boundaries`
  5. `test_preflight_unit_scope_boundaries_across_all_levels[run-...]`
  6. `test_preflight_unit_scope_boundaries_across_all_levels[episode-...]`
  7. `test_preflight_unit_scope_boundaries_across_all_levels[task-...]`
  8. `test_preflight_wiki_scope_leaks_and_fences_keep_cover_clean`
  9. `test_preflight_wiki_hub_breadth_persists_through_write_report`
  10. `test_preflight_mixed_fault_batch_excludes_faults_and_counts_on_disk`
  11. `test_preflight_stop_for_fault_triggers_on_error_and_ledger`
  12. `test_preflight_budget_truncation_writes_partial_report`
- **静态与格式检查**：`ruff check tests/evals/test_pc0_preflight_970.py`、`ruff format --check tests/evals/test_pc0_preflight_970.py`、`git diff --check` 均通过（退出码 `0`）。

---

## 7. `972`（CP-C2）开跑前本机门禁待办清单（未在 970 内执行）

- [ ] **G1**：确认 `956`（`POK-69`）本机配置与常驻服务确认完成。
- [ ] **G2**：确认 `972`（`POK-47`）用户预算批文与显式命令参数 `--confirmed-by-user --budget-cny <金额>`。
- [ ] **G3**：核查仓库根 `.env` 存在有效 `ANTHROPIC_API_KEY`（运行时由 `_model_environment` 自动隔离清除 `ANTHROPIC_BASE_URL` / `ANTHROPIC_AUTH_TOKEN`）。
- [ ] **G4**：核查 `PROJECT.parent / "memlab/.venv/Scripts/memlab.exe"` 与 `PROJECT.parent / "memlab/src/memlab/retrieve/prompts/{retrieval_system.md,retrieval_task.md}"` 存在且可读。
- [ ] **G5**：先执行 `trial`（5 题 `TRIAL_CASES` × 3 = 15 次，默认 `memlab_service.yaml`，`index_depth=2`、`inject_index=false`、`search.enabled=false`），外推全量成本经用户确认后再启动 `full`。

---

## 8. 变更记录

- **改了什么**：在隔离分支 `codex/pc0a-preflight-970`（基线 `18de928fee5e4b78b85a3da281363f7341030ffb`）新增 `tests/evals/test_pc0_preflight_970.py`（12 条离线补测与预检用例）和本预检报告 `docs/experiment/memory_select/970-pc0a-preflight.md`。
- **为什么这么改**：填补既有 `test_pc0_*.py` 未端到端验证根目录 3 份 `memlab_service*.yaml`、30×3 离线对照组落盘与 `compare` CLI 序列化往返、三层 unit 越界与前缀边界、Wiki 无 scope 泄漏/围栏/Hub 落盘、以及混合故障与预算截断的空白，为 `972`（CP-C2）提供可回查的离线门禁结论。
- **取舍**：按 `POK-2` 用户裁决与 `POK-118` A1 锁定方案 A，将新测试放入 `tests/evals/test_pc0_preflight_970.py` 并以显式测试路径验收，不触发 R4 物理目录搬迁，也不重复纳入 `evals/memory_store_recall/`。
- **影响面**：仅新增 1 个离线测试文件与 1 份实验预检文档；`pokemon_agent/`、`evals/memory_select/` 源码、`memlab_service*.yaml`、冻结数据集与既有 10 个测试文件均零改动；未调用真实模型（¥0）。

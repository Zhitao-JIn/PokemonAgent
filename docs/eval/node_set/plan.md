# plan —— 节点集

> 流程位置：intent → spec → **plan** → 落码
> 依据：`docs/eval/node_set/intent.md`、`docs/eval/node_set/spec.md`、`evals/common/NODE_SAMPLES_SPEC.md`
> 分支：`feat/node-set`；worktree：`.worktrees/node-set/`（由用户在 Windows 本机创建）
> changelog 号：873（CP1）、874（CP2）、875（CP3）、877（CP3 补强二）、876（CP4）、879（收尾）。
> 真实模型调用：全程为零；runner 冒烟用录制输出的替身。

## 前置条件（派工前须满足）

1. 统筹把工作区里 `evals/judge_single_node/`、`evals/obstacle_single_node/`、`tests/evals/test_obstacle_single_node_*.py` 的未提交改动提交主线（这些是迁移的源头，基线必须一致）。
2. intent / spec / plan / `evals/common/NODE_SAMPLES_SPEC.md` 提交主线后再建 worktree。
3. **871 基线 trace 所在的 `.worktrees/prompt-cache/.tmp/prompt_cache_cp4/` 在 CP4 完成前不得清理**（它未入库，被清掉则无法重挖）。迁移样本的来源目录（`.tmp/mid_samples_20261104`、`.tmp/smoke_walk_to_pallet_mismatch_parallel3_retry_20261102_170417` 等）同理。
4. 执行方用主仓库 `.venv` 的解释器，不重装依赖。

worktree 命令（Git Bash，由用户执行）：

```bash
cd /d/Users/GummiGu/PycharmProjects/Pokemon_Agent
git worktree add .worktrees/node-set -b feat/node-set main
```

## CP1（873）：trace 读取与统计（只读核实）

**范围**
1. `evals/common/node_trace.py`：并发读取一个 run 的 trace、按 `(ended_at, seq)` 排序、按规范第三节配对 choose / judge 调用；带进度输出。
2. `evals/common/node_scan.py`：对 871 基线（Short 2026-11-07 全量；Mid composite 的组合来源，口径同 `mid_baseline_composite.json`）统计，输出到 `.tmp/node_set/`。
3. 核实规范里的 ❓ 项并写进汇报：图片的取数来源与数量 / 顺序是否与调用一致；trace 是否记录可重渲染的结构化入参；7 个旧样本的来源 trace 是否仍在。
4. 汇报里给：choose / judge 总调用数（按层、场景、run 结果）；choose 各规则 C1–C4 命中数；judge 各类型（false_achieved / missed_achieved / hard_positive / correct）候选数；与试点配额的缺口。

**完成标准**：统计可重复运行且结果逐项相同；只读，不写 trace 与基线；单元测试覆盖配对与排序。

## CP2（874）：平台（外壳、规则、loader、scorer、runner、登记）

**范围**
1. `evals/common/node_case.py`：`NodeCase` 外壳（必填无默认；泄漏断言；只加载 `confirmed`）。
2. `evals/choose_node/`：`forbid` / `allow_only` 规则、scorer（`rule_pass`、解析失败单列）、runner、`SPEC.md`。
3. `evals/judge_node/`：scorer（`decision_match`、`false_achieved_rate`、`missed_achieved_rate`，按型号与层汇总）、runner、`SPEC.md`。
4. runner 命令行沿用现 judge runner（`--model` 可重复、`--repeat`、`--thinking` / `--no-thinking`、`--thinking-model`、`--output`）；模型调用走生产路径，直接发冻结 prompt 与图片。
5. `evals/registry.py` 登记两个 deepeval 任务；同步 `AGENTS.md` 与 `CLAUDE.md`「测评任务收敛」一节（两份除镜像声明外逐字一致）。
6. 测试按 spec 第八节，只测平台。
7. 拆分 873 遗留的超长文件：`evals/common/node_scan.py` 保留为命令行入口（≤300 行），逻辑拆到同目录 `node_scan_*.py`；拆分前后扫描输出（`details.json` 去掉时间字段）必须逐项相同。

**完成标准**：用测试内联夹具跑通"loader → 替身模型 → scorer → 汇总"；相关目录 pytest 与 ruff 通过。

## CP3（875）：预标、重渲染与候选包

**范围**
1. `evals/common/node_prelabel.py`：choose 规则 C1–C4、judge L2 / L1 / L0 归类，产出带证据引文的候选。
2. `evals/common/node_rerender.py`：仅服务 m12——经生产 `BrainTool.choose` 路径按现行注册表渲染其自存的 observation / rejection；其余旧样本不重渲染，按 `legacy` 修正迁入（见 spec 第六节）。
3. `evals/choose_node/dataset/build/migrate.py`、`evals/judge_node/dataset/build/migrate.py`：把 7 个旧样本映射成 `NodeCase` 候选。
4. 产出候选包到 `.tmp/node_set/candidates/`：`choose.jsonl`、`judge.jsonl`、`review.md`（每条一节：定位、规则、预标标签、证据引文、`prompt_origin`），候选数按配额的 1.5 倍上限。

**完成标准**：候选包可复现；`review.md` 可直接给用户逐条确认。**到此停下，等用户复核**（`confirmed` / `rejected`），结果写入 `.tmp/node_set/review_result.json`。

## CP4（876）：冻结与收尾

**前置**：用户复核结果已落盘。

**范围**
1. 两个 `freeze.py`：只冻结 `confirmed` 的候选，写 `dataset/v20261107_pilot/cases/*.json` 与 `manifest.json`（含来源目录与文件数、规则命中数、排除原因分布、`prompt_version` 分布、`gaps`）。
2. runner 用录制输出的替身对全部冻结样本冒烟一遍。
3. 删除旧物（本检查点**明确授权**，仅限下列路径）：`evals/choose_single_node/`、`evals/judge_single_node/`、`evals/obstacle_single_node/`、`tests/evals/test_obstacle_single_node_cases.py`、`test_obstacle_single_node_loader.py`、`test_obstacle_single_node_runner.py`、`test_obstacle_single_node_scorer.py`、`docs/single_node_samples/intent.md`、`docs/single_node_samples/spec.md`。
4. 历史文档（`docs/failure_modes/`、`docs/pc_task_chain/` 里提到 `single_node` 的）不改。

**完成标准**：数据集可被两个 runner 加载并冒烟通过；旧物已删；相关目录 pytest 与 ruff 通过。

## 收尾（879）：拆除 legacy 迁移分支

**前置**：873–877 已合入 main（`08c0e30`）；冻结数据集 `v20261107_pilot` 为唯一真相。分支 `feat/node-cleanup`，基线 main `9ab8f5d`。

**范围**
1. 删除 `evals/{choose,judge}_node/dataset/build/migrate.py`、`tests/evals/test_node_migrate.py`；拆除 `node_prelabel*`、`node_scan*` 中只为 legacy 服务的分支、模型与字段（`node_scan_audit.py` 视拆后而定）。
2. 候选生成只保留从 871 基线 trace 挖掘一条路；产物格式、`NodeCase` 契约、冻结数据集不变（`prompt_origin` 的 `"legacy"` 字面量保留）。
3. 补候选生成入口示范测试（无任何 `*_single_node` 路径、最小合成 trace）。

**完成标准**：悬挂引用 grep 清理后为 0（豁免清单除外）；冻结目录 `git diff --stat` 为空；`tests/evals` 全量通过；零真实模型调用。

## 并发与契约

- 触及契约：`evals/registry.py` 的任务清单、`AGENTS.md` / `CLAUDE.md`「测评任务收敛」、`NodeCase` 外壳（新增）。
- 与 `docs/pc_task_chain`、`docs/layered_context` 等分支无代码交集；若其它分支改了 `evals/registry.py` 或 AGENTS.md / CLAUDE.md，以统筹的合入顺序为准。

## 风险

- 旧样本里仅 m12 可重渲染，其余走 `legacy`（873 已核实）。
- 基线某类样本不足时，配额出现缺口，按 manifest 的 `gaps` 记录，不放宽规则。
- 复核是人工关口，CP3 到 CP4 之间可能停顿较久。

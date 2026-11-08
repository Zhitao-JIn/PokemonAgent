# Prompt-cache 871 基线交接（2026-11-07）

> 状态：中期与短期的全 Scorer 基线已整理并核验；后续单节点样本工作尚未开始。

## 基线产物

- 工作簿：[`prompt_cache_baseline_mid_short_separate_20261107_final.xlsx`](prompt_cache_baseline_mid_short_separate_20261107_final.xlsx)
- 命名：`Mid 2026-11-07`、`Short 2026-11-07`；两档分别统计，均含全部 57 项注册 Scorer。
- Mid：13 个样本 × 3 次。7 个修复前出现分叉的样本采用 872 修复后的定向 trace；其余 6 个样本采用修复前 trace。因此这是组合基线，不代表同一版本、同一 epoch 的全量运行。
- Short：39 个样本 × 3 次。`script_pc_change_box_and_log_off` 的 t1–t3 已用 2026-11-07 睡眠恢复运行替换被 Windows 睡眠中断的旧尝试。
- 不含 11-03 基线。未完成的新 mid_e1 运行不参与统计，原始产物保留。

| 基线 | 样本 × 次数 | pass@3 | pass^3 | 机械通过 | E2E 可判定 | 本档估算费用 |
|---|---:|---:|---:|---:|---:|---:|
| Mid 2026-11-07 | 13 × 3 | 13/13 | 7/13 | 33/39 | 35/39 | ¥35.689 |
| Short 2026-11-07 | 39 × 3 | 39/39 | 35/39 | 111/117 | 113/117 | ¥14.519 |

费用来源为 estimate；CP4 累计估算 ¥84.680，不能当作账户实际扣款。

## Token 统计口径

统计单位是单次模型请求。某次请求缺少完整的 input / cached / output usage 时，只排除该请求；同一运行中其余有完整 usage 的请求仍计入。缺失值不补零、不估算，运行仍保留，并显示 token 完整性与缺失请求数。

全基线 trace 共 3,151 次模型请求：3,138 次计入 token 统计，13 次缺失 usage 的请求排除，分布于 9 次运行。所有 156 次样本运行的 trace 调用数均与记录的 model-call 数相符；13 次缺失数也与 scorer 元数据一致。带完整 input / cached / output usage 的请求中，没有缺少 reasoning token 记录的调用。

| 基线 / 样本 | time | 计入 / 总请求 | 排除 |
|---|---:|---:|---:|
| Mid `mid_capture_and_heal_party` | t3 | 114/116 | 2 |
| Mid `mid_clear_bag_and_buy` | t1 | 74/76 | 2 |
| Mid `mid_switch_escape_heal` | t2 | 181/182 | 1 |
| Mid `mid_switch_escape_heal` | t3 | 66/67 | 1 |
| Short `script_learn_forget` | t2 | 9/10 | 1 |
| Short `script_pc_deposit_item_and_log_off` | t1 | 23/25 | 2 |
| Short `script_pc_deposit_item_and_log_off` | t2 | 22/23 | 1 |
| Short `script_pc_deposit_item_and_log_off` | t3 | 24/25 | 1 |
| Short `script_pc_withdraw_item_and_log_off` | t1 | 10/12 | 2 |

样本运行详情、任务宏平均、分类及全档 Scorer 汇总均沿用该口径。未因单次请求缺 token 而整次剔除。

非 token Scorer 指标不从 trace 推断补写。源 e2e scorer 没有给出某项值时，工作簿保留空值；空值不代表 0，也不代表未运行。

## 核验与改动范围

- 工作簿有 8 张表、3,990 行 Scorer Metrics、156 行样本 × time 明细、60 个公式；构建器与重新打开检查均报告 0 公式错误，已抽查中期、短期、样本详情及 Scorer Metrics 预览。
- 本次收尾只读 trace 并重建工作簿，没有发起模型请求，也没有运行测试套件。
- 工作簿源数据和辅助构建脚本在 `.worktrees/prompt-cache/.tmp/prompt_cache_cp4/workbook_source_20261107/`；871 原始 trace 在 `.worktrees/prompt-cache/.tmp/prompt_cache_cp4/`。为后续节点集工作保留这些 trace。
- 主仓库中另有未提交的评测相关改动；本次没有修改它们。不要用 reset、清理或覆盖方式处理。

## 后续交接

下一项是按 `node_set/intent.md`、`node_set/spec.md`、`node_set/plan.md` 继续 873 CP1：只读扫描上述 871 基线 trace，整理 choose / judge 候选；不读 11-03 数据，不调用模型。进入 CP1 前先满足 `node_set/plan.md` 的前置条件：主仓库里现有 `evals/judge_single_node/`、`evals/obstacle_single_node/`、相关测试及配套文档改动须先由统筹处理并提交，然后再按计划创建 `.worktrees/node-set/`。目前该前置条件未确认完成，因此本交接不启动 CP1。

最终目标是从基线中挑出可由机械证据确认的 choose 错误，以及覆盖 short / mid、L0 / L1 / L2 的 judge 正负例；复核标签后再按 873–876 计划并入独立 DeepEval 数据集。模糊例不纳入。

## 执行口径补记

- Harness 已兜住的网络错误不作为整批停止信号；按 Harness 的最终结果记账，忽略错误描述文本本身作为停机依据。
- 401 不触发运行重置。
- 未捕获异常记为当前一次尝试失败，不因此停止或重置其他进程。
- 单次尝试失败不覆盖派工给出的模型、费用等其他护栏；后续执行仍按对应检查点的明确约束运行。

# spec —— 节点集（choose / judge 单节点 DeepEval 数据集）

> 流程位置：intent.md（`docs/eval/node_set/intent.md`）→ **spec.md**（待确认）→ plan → 落码
> 取代：`evals/choose_single_node/`、`evals/judge_single_node/`、`evals/obstacle_single_node/` 及其 tests，与 `docs/single_node_samples/`。

## 一、交付物

1. 两个 DeepEval 任务（B 类，指标不调模型）：`evals/choose_node/`、`evals/judge_node/`，入口 `python -m evals.choose_node` / `python -m evals.judge_node`；登记到 `evals/registry.py`（`kind="deepeval"`），同步 AGENTS.md / CLAUDE.md「测评任务收敛」一节里"九个"的数目与列表。
2. 数据集：各任务目录下 `dataset/v<日期>_pilot/`，一例一文件 `cases/<case_id>.json` + `manifest.json`（版本、来源基线、条数、`prompt_version` 分布）。数据版本紧邻加载代码。
3. 共享部分放 `evals/common/node_case.py`（统一 case 外壳）与现有 `evals/common/run.py` 的 DeepEval 运行器；两个任务只各写自己的标签类型与 scorer。
4. 挖掘与冻结脚本：共享的 trace 读取、统计、预标、重渲染放 `evals/common/`（`node_trace.py`、`node_scan.py`、`node_prelabel.py`、`node_rerender.py`）；各任务的迁移与冻结放 `evals/<任务>/dataset/build/`（`migrate.py`、`freeze.py`）。脚本只读 trace，不调模型。
   从 trace 到样本的规则（读法、配对键、候选规则、归类、复核、去重、重渲染、禁止事项）写在 `evals/common/NODE_SAMPLES_SPEC.md`，脚本按它实现。
5. 旧三个 `*_single_node` 目录、对应 tests、`docs/single_node_samples/` 删除（迁移完成并验收后）。

## 二、统一 case 外壳（Pydantic，必填字段无默认值）

`NodeCase`（choose / judge 共用）：

| 字段 | 说明 |
|---|---|
| `case_id` | 全仓唯一，`<tier>_<sample>_<t>_<node>_<要点>` |
| `node` | `choose` / `judge` |
| `tier` | `short` / `mid` |
| `layer` | choose 恒为 `task`；judge 为 `task`(L2) / `episode`(L1) / `run`(L0) |
| `source` | `baseline`、`sample_id`、`time_index`、`run_id`、`task_id`、`trace_uuid`、`trace_seq`、`trace_file` |
| `prompt` | `{task, version, hash, text}`：该次调用的最终 prompt 文本 |
| `prompt_origin` | `baseline_871`（871 基线原调用）/ `rebuilt_current`（按现行注册表版本重渲染）/ `legacy`（无法重渲染，保留原文本与原版本） |
| `images` | data URI 列表，原样发给模型 |
| `scene`、`keys` | choose 需要：动作空间所需场景与按键；judge 不需要 |
| `baseline_output` | 原始模型输出，**仅元数据**，不进 prompt |
| `label` | 见第三节，choose 与 judge 各一种 |
| `label_review` | `{status: pending|confirmed|rejected, reviewed_at, evidence: [{field, quote, phase}…], note}`；`phase` 为 `in_prompt`（取自调用当时已在 prompt 中的字段）或 `post_call`（调用之后才产生的证据，如工具拒绝返回）；只有 `confirmed` 的进数据集 |
| `tags` | 场景类别（行走/对话/菜单/战斗/商店/PC…）、错误类型 |

加载时断言：`prompt.text` 不含 `baseline_output` 全文与 `phase=post_call` 的证据引文（防泄漏，是契约断言，不是数据内容审计）。

## 三、标签

### choose：坏集合谓词

`label = {rule: forbid | allow_only, patterns: [...]}`，pattern 是闭集词表：脚本名（可带参数匹配：精确值、值列表、区间）、裸键、`walk_to` 坐标集合。判定：

- `forbid`：输出命中任一 pattern 即失败；
- `allow_only`：输出不命中任一 pattern 即失败（用来表达"必须是 exit_map / 必须落在这些坐标"）。

旧三种判据（`avoid_actions` / `script_in` / `not_bare_key`）与 m12 的 `walk_to ∈ visible_grass` 都能无损映射到这两种。metric：`rule_pass`（单次 0/1）；报告按 case 的重复通过率，按型号汇总。解析失败记为失败并单列计数，不静默。

**收样规则（只收确定错的）**：候选必须同时满足
1. 同节点后续有机械证据：工具返回明确的拒绝码（如 `exit_required`）并给出替代；或与上一步完全相同的脚本 + 参数且无状态进展（`check_stall` 计数 ≥ 2）；或对同一目标重复裸键而屏幕无变化；
2. 能写出一条不依赖主观判断的谓词；
3. 若有任一合理读法使原动作成立，则丢弃。

### judge：期望决策

`label = {expected_decision: achieved | continue | blocked, error_type, basis}`。`error_type` 取 `false_achieved`（原判过早）、`missed_achieved`（原判过晚）、`hard_positive`（易误判但原判对）、`correct`；`basis` 写机械依据（该帧 RAM / 场景字段与成功条件的比对）。

- L2（task）：对照该 task 的成功条件与**该调用所见的同帧证据**（RAM readout、场景、本层执行记录）定标。
- L1（episode）/ L0（run）：对照数据集该层的机械判据 `check_id` 在**该时点**的取值；终局时点可直接用 e2e 机械结果；中间时点只有 RAM 证据足以明确评估时才收。
- 一次调用在该时点无法机械判定的（含 run 状态为 error 的）一律不收。

metric：`decision_match`（0/1），另报告 `false_achieved_rate`、`missed_achieved_rate`，按型号、按层汇总。

## 四、挖掘与标注流水线

1. **统计（CP1，只读）**：扫描 871 基线 trace（Short 2026-11-07 全量；Mid composite 的组合来源，口径同 `mid_baseline_composite.json`），按节点 / 层 / 场景 / run 结果统计调用数，输出 choose 与 judge 的候选清单（不含 prompt 全文）。基线 trace 在 `.worktrees/prompt-cache/.tmp/prompt_cache_cp4/` 下；文件多，须并发读取并给进度。
2. **预标**：按第三节规则机械预标，LLM 只补证据引文，不改标签；每条候选附 trace 定位。
3. **复核**：用户逐条确认（只看标注与引文），确认后才冻结。
4. **冻结**：把确认过的候选写成 `NodeCase` 文件。

## 五、试点配额

choose 约 15 条（含迁入的 5 条）；judge 约 15 条（含迁入的 2 条）。judge 的 15 条里：三层各 ≥ 3；`false_achieved` ≥ 4；`hard_positive` ≥ 3；short 与 mid 各 ≥ 5。基线里某类不够时按实际收，在 manifest 里写明缺口，不为凑数放宽收样规则（choose 不满 15 条已获用户接受，2026-11-07）。

## 六、既有样本迁移

清单（7 条）：

- choose（5）：`m12_bounce_rejected_walk_to_grass`、`pallet_town_no_matching_exit_obstacle`（只迁 baseline prompt，`guidance` 对照组是干预不是节点调用，丢弃）、`mid_poison_counter_interaction`、`mid_poison_repeated_choose`、`short_knowledge_door_transition_t3_choose_exit_required`。
- judge（2）：`m08_task2_bag_still_open`、`mid_buy_and_cure_poison_t2_run_judge_still_in_shop`。

做法：
1. 映射成 `NodeCase`，标签按第三节词表重写，证据引文从原 `label_review` / SPEC 里取。
2. **873 核实：trace 未记录类型化入参，不能经 `PromptGateway.render` 重渲染**。因此按下面分两类处理（2026-11-07 用户定）：
   - `m12_bounce_rejected_walk_to_grass`：旧 case 自存结构化的 observation 与 rejection，经生产 `BrainTool.choose` 路径按现行注册表渲染，`prompt_origin=rebuilt_current`，存渲染所用的 `prompt_version`。它不依赖源 trace。
   - 其余 6 条（`pallet_town_no_matching_exit_obstacle` 只取 baseline prompt、`mid_poison_counter_interaction`、`mid_poison_repeated_choose`、`short_knowledge_door_transition_t3_choose_exit_required`、`m08_task2_bag_still_open`、`mid_buy_and_cure_poison_t2_run_judge_still_in_shop`）：**按新版规则修正**——外壳换成 `NodeCase`，标签按第三节词表与收样规则重新写定，证据引文按规范第六节重填；prompt 文本保持原冻结文本，`prompt_origin=legacy` 并标原 `prompt_version`；legacy 样本在报告里单列，不并入跨型号主汇总。某条按新规则无法写出确定标签的，不强行保留，在汇报里列出由设计 session 裁决。
3. 迁入样本同样要过标签复核（`label_review.status=confirmed`）。

## 七、运行

沿用现 judge runner 的命令行：`--model`（可重复）、`--repeat`、`--thinking` / `--no-thinking`、`--thinking-model`、`--output`。choose 的模型调用走生产 `BrainTool.choose` 路径，judge 的走生产 judge 调用路径，直接发送冻结 prompt 与图片，不启动模拟器、不推进 episode。任一调用失败记为错误样本并继续。缺省结果目录为唯一的 `.tmp/<任务>_<UTC>`。

## 八、测试

只测平台，不审数据内容（`docs/eval` 里的原则）：
- loader：外壳必填字段、泄漏断言、`confirmed` 才加载；
- scorer：choose 的 `forbid` / `allow_only` 命中与不命中各一例；judge 的 `decision_match` 与两个率的计算；
- runner：用替身模型跑通一个 case，结果结构正确。

## 九、不做

不改生产 prompt / 脚本 / 注册表中的现有任务；不动 `brain_choose`、`brain_judge` 的 Inspect 版与旧冻结数据；不跑真实模型（本检查点范围内只做数据与 runner，真实模型比较另立）；不兼容旧样本格式。

## 十、前置与风险

- 工作区里 `evals/judge_single_node/`、`evals/obstacle_single_node/` 当前有未提交改动（871 新增的案例和 SPEC 改动）。**派工前须先由统筹提交**，否则迁移基线不一致。
- 873 已核实 trace 无结构化入参，旧样本只有 m12 能重渲染，其余按 legacy 修正迁入（见第六节）。

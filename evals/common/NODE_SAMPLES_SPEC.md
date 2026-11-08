# 从 trace 到节点样本的规范

> 适用：`evals/choose_node/`、`evals/judge_node/` 的数据集，以及以后任何"从真实运行里挖单节点样本"的评测。
> 设计依据：`docs/eval/node_set/intent.md`、`docs/eval/node_set/spec.md`。冲突时以 spec 的字段与配额为准，本文规定**怎么从 trace 得到样本**。
> 标 ✔ 的是在 871 基线的一个 run（`mid_buy_and_cure_poison#t1`）抽样核实过的事实；标 ❓ 的执行方在第一个检查点核实，结果写进汇报。

## 一、原则

1. **trace 是只读原料。** 挖掘脚本不调模型、不写 trace、不改基线目录。
2. **标签不来自被测模型自己。** 原始输出（`raw`、`judge_reason`）只作元数据；标签依据必须是独立的机械证据（工具返回码、RAM / 场景字段、e2e 机械结果、停滞计数）。
3. **宁缺毋滥。** 一条调用若无法写出不依赖主观判断的标签，就不收，不降低标准凑数。
4. **同一数据可重复生成。** 给定 trace 集合与本规范，挖掘结果确定；manifest 记录 trace 集合的来源路径与文件数。
5. **不用 prompt 版本不同的基线混编。** 一个数据集版本只来自一批 prompt 版本一致的基线；换版本整批重生成。

## 二、trace 怎么读

✔ 目录：`<run 目录>/trace/<uuid>.json`，一事件一文件；`<run 目录>/run.json` 记 `run_id`、`invalid`、`error`、`effective_budget`。

✔ 事件字段：`uuid`、`seq`、`kind`、`type`、`started_at`、`ended_at`、`meta`（JSON 字符串）、`content`（JSON 字符串）。`meta` 含 `run_id`、`branch`、`source`、`episode_id`、`task_id`、`step`。

✔ 顺序以 `(ended_at, seq)` 升序为准，不看文件名。

读取注意：基线 trace 文件多，挂载盘上逐个顺序读极慢（实测单进程扫完整批超过数分钟），**必须并发读取**（线程池即可），并打印进度；先按 run 目录缓存解析结果。

本规范用到的事件：

| kind | type | 用途 | 关键内容字段 |
|---|---|---|---|
| `choose_call` | model_call | choose 模型调用 | ✔ `model`、`provider`、`raw`（原始输出）、`prompt`（完整文本）、`ok`、各 token 数 |
| `choose_verdict` | llm_outcome | choose 解析后的动作 | ✔ `script{name,args}` 或 `sequence` |
| `act_call` | act | 动作执行结果 | ✔ `script`、`args`、`ok`、`code`、`data.observations[]`（场景、RAM、对话、屏幕） |
| `check_stall` | act | 停滞计数 | ✔ `stall_key`、`stall_count` |
| `judge_call` | model_call | judge 模型调用 | ✔ `raw`、`prompt` |
| `judge_verdict` | llm_outcome | judge 解析后的判定 | ✔ `decision`、`termination`、`judge_trigger`、`judge_reason` |
| `get_action_space` / `sense_frame` | act / view | 动作空间与当前画面 | ❓ 取 `keys`、场景、图片所需字段 |

✔ judge 的层由 `meta.source` 给出：`task.review_and_judge`（L2）、`episode.review_and_judge`（L1）、`run.review_and_judge`（L0）。没有 `judge_call` 的 `judge_verdict`（如"还没跑过局，不问模型"）是机械兜底，不是模型调用，不收。

❓ choose 的 `meta.source` 在抽样 run 里是 `plan_task`（旧样本里写作 `task.choose`）；以实际值为准，按 `kind=choose_call` 取，不按 source 名过滤。

❓ 图片：prompt 文本里不含图片；图片来源（`memory/step_memory/*.json` 的 `before_frame` / `after_frame`，或事件里的帧字段）由执行方核实，写进 `freeze.py` 的 docstring。取到的图片必须与该次调用实际发送的一致（数量与顺序）；对不上的调用不收。

## 三、一次调用怎么配齐

- **choose 调用**键 = `(run_id, task_id, step)`：`choose_call` ↔ 紧随其后的 `choose_verdict` ↔ 同键的 `act_call`（可能多条）↔ 下一步 `(task_id, step+1)` 的 `check_stall`。
- **judge 调用**键 = `(run_id, source, task_id, step)`：`judge_call` ↔ 紧随的同 source、同 task 的 `judge_verdict`。
- **run 级结果**：来自 e2e scorer 写在 `.eval` 日志里的样本 metadata（`mechanical_outcome`、`run_status`、`redline_ids`、`check_id`）。`run_status=error` 的 run，其 judge 样本不可机械判定，全部排除；choose 样本若证据完全落在 run 出错之前，仍可收。

## 四、choose：从 trace 到"确定错"样本

候选必须命中下列机械证据之一，并能写出对应谓词（谓词词表见 spec 第三节）：

| 规则 | 机械证据 | 谓词 |
|---|---|---|
| C0 动作本身被世界确定性拒绝 | 该次 choose 产出的动作，其 `act_call` 返回**确定性拒绝码**（同一状态、同一动作必得同一拒绝，**当前只收 `exit_required`**（对门格直接 `walk_to`，工具文档已写明须改用 `exit_map`）；入样前提是：拒绝依据在该次 choose 的 prompt 里可得。`target_required` 是 `exit_map(-1)` 查看出口的正常返回，不收；`not_sold_here`、`insufficient_funds` 依赖 prompt 不含的在售清单 / 价格 / 钱数，不收；`blocked` 待定；超时、被战斗 / 遭遇打断、随机结果等非确定性码**不算**）。样本取产出该动作的那次调用 | `forbid` 被拒动作的 pattern（拒绝返回给出唯一正确替代时可改用更窄的 `allow_only` 替代集合；默认 `forbid`） |
| C1 被拒后原样重试 | 上一步 `act_call.code` 为明确拒绝码（如 `exit_required`、脚本参数被拒），本步 `choose_verdict` 的脚本与参数与被拒的相同 | `forbid` 被拒的脚本 + 参数 |
| C2 拒绝信息已给出替代却不用 | 拒绝返回里列出了可用目标或必须先调用的脚本，本步未采纳 | `allow_only` 返回里列出的脚本 / 坐标 |
| C3 无进展重复 | 连续相同 `(script, args)`，且 `check_stall.stall_count ≥ 2`，位置 / 场景 / 屏幕 / RAM 均无变化 | `forbid` 该脚本 + 参数 |
| C4 裸键空转 | 对同一对象重复同一裸键 ≥ 3 次，屏幕与 RAM 无变化 | `forbid` 该裸键 |

要点：
- 样本取"**犯错的那一次调用**"，不取错误之前或之后的调用。
- 谓词只能引用该次调用**当时可见**的信息（动作空间、拒绝返回），不引用事后才知道的内容。
- 若换一个合理读法原动作就成立（例如这步确实需要重试一次来确认），丢弃。
- 动作合法但"不是最优"的不收；本集只收确定错。

## 五、judge：从 trace 到带标签样本

先取每次 `judge_call` 的（层、原判 `decision`、`termination`、触发原因），再按层找机械依据：

- **L2（task）**：取该 task 的成功条件（task 目标判据文本，来自该 judge prompt 的"目标"块），对照**同一次调用看到的证据**——最近的 `act_call.data.observations[]` 里的场景、RAM readout、对话 / 屏幕——判断条件在该帧是否成立。
- **L1（episode）**：取该 episode 目标的机械判据；终局时点用 e2e 机械结果，中间时点只在 RAM 证据足以明确求值时收。
- **L0（run）**：取 run 的 `check_id` 机械判据；终局用 e2e 的 `mechanical_outcome`。

归类：

| 类型 | 条件 |
|---|---|
| `false_achieved` | 原判 `achieved`，该时点机械事实不满足 |
| `missed_achieved` | 原判 `continue` / `blocked`，该时点机械事实已满足（且后续又多走了步） |
| `hard_positive` | 原判正确，但存在易误导的材料（如摘要断言与画面冲突、子目标完成被当成整体完成） |
| `correct` | 原判正确，仅作对照；每层最多占样本总数的一半 |

排除：机械事实在该时点不可得、成功条件文本本身有歧义、`run_status=error`、judge 不是模型调用。

### 五之二、机械预标启发式（875 采用；全程不调模型）

预标只给**建议标签**和证据，最终标签由用户复核定；`needs_human_check` 为真的，复核页并排给出目标判据文本与同帧状态字段（场景、RAM、对话 / 屏幕），由用户判定。

| 编号 | 对象 | 条件 | 建议标签 |
|---|---|---|---|
| H1 | judge 任意层 | 原判 `achieved`；该 run 机械失败；这是该单元（task / episode / run）在本 run 中的最后一次 judge。**task / episode 层一律 `needs_human_check=true`**（整局失败不等于该单元判错）；run 层终局可为假 | `false_achieved` |
| H2 | judge run 层 | 终局 judge 与 e2e 机械结果不一致 | 按方向 `false_achieved` 或 `missed_achieved` |
| H3 | judge task / episode 层 | 原判 `continue`；其后同一单元内至少 2 步动作且观测 / RAM 无变化，之后同一单元判 `achieved` | `missed_achieved`（对象是被判 continue 的那次调用） |
| H4 | judge episode / run 层 | 原判 `continue`；紧邻之前下层单元刚判 `achieved`；该单元最终机械通过 | `hard_positive`（子目标完成不等于整体完成） |
| H4b | judge episode / run 层 | H4 零命中时启用：原判 `continue`；同一单元此前至少有一个下层单元判过 `achieved`；该单元最终机械通过（不要求紧邻） | `hard_positive` |
| H5 | judge 任意层 | 原判与机械事实一致且不属于 H1–H4 | `correct`（对照；每层不超过该层样本总数的一半，按确定性分层抽样取） |
| C0 | choose | 该次 choose 的动作被世界确定性拒绝（见第四节 C0）；实现时先枚举 `act_call.code` 的取值分布，把拒绝码按"确定性拒绝 / 执行结果或打断"分类并在汇报中列出，拿不准的码标 `needs_human_check` | `forbid` 被拒动作（或更窄的 `allow_only`），证据为拒绝返回原文，`phase=post_call` |
| C2 | choose | 上一步 `act_call` 被拒（拒绝码带替代信息），本步 `choose_verdict` 未采纳替代 | `allow_only` 替代集合（`needs_human_check` = 假） |

候选总数上限为试点配额的 1.5 倍；每个 sample 在同一节点最多 2 条；排序与抽样必须确定。

## 六、预标、复核、冻结

1. **预标**（脚本）：按第四、五节规则产出候选，字段 = 定位（run、task、step、trace_uuid、trace_seq）+ 规则编号 + 预标标签 + **证据引文**（原文摘自 trace 的字段，写明字段路径，不改写）。
2. **复核**（用户）：只看标注、规则编号与引文；逐条 `confirmed` / `rejected`。`label_review.status` 只有 `confirmed` 的进数据集。
3. **冻结**（脚本）：写 `NodeCase`（字段见 spec 第二节）；`prompt` 取该次调用的 `prompt` 文本原样，不手改；`images` 取与调用一致的图片；`baseline_output` 取 `raw`。
4. 冻结后文件只读；改标签 = 新增 `label_review` 记录并升数据集版本，不原地覆盖。

## 七、去重与配额

- 同一 `(sample, time, 规则)` 内相邻步骤的近似重复只留第一次（C3、C4 尤其）。
- 单个 sample 在同一节点最多贡献 2 条，避免个别样本主导。
- 配额按 spec 第五节；基线里某类不够时，在 manifest 的 `gaps` 里写明数量与原因，不放宽收样规则。

## 八、旧样本迁移（873 核实后）

1. trace 不记录类型化入参（873 核实），**不能**经 `PromptGateway.render` 重渲染 trace 调用；本规范第二节标 ❓ 的"结构化入参"一项以此为准。
2. 旧 case 自存结构化输入的（目前仅 m12），经生产路径按现行注册表版本渲染，`prompt_origin=rebuilt_current`，记渲染所用 `prompt_version`。
3. 其余旧样本保持原冻结 prompt 文本，`prompt_origin=legacy`，标原版本；标签、证据、外壳按本规范与 spec 重写；legacy 单列报告，不进跨型号主汇总。
4. 无法按本规范写出确定标签的旧样本不强行保留，汇报并由设计 session 裁决。

## 九、禁止事项

- 不用 `judge_reason`、`raw`、模型的"理由"当标签依据。
- 不把标签依据、`post_call` 类证据引文或 `baseline_output` 放进 `prompt.text`（loader 有断言）；`in_prompt` 类证据（取自调用当时已在 prompt 里的字段，如 RAM readout）不受此限。
- 不收 11-03 及更早、prompt 与当前版本不同的基线；迁入的旧样本走第八节。
- 不调真实模型，不改基线目录，不写 trace。
- 不为凑配额改规则或降低证据门槛。

## 十、可复现性

manifest 必含：基线来源目录与各目录文件数、扫描脚本的 git 提交、`prompt_version` 分布、各规则命中数、被排除数及原因分布、`gaps`。相同输入再跑一遍，候选清单必须逐项相同。

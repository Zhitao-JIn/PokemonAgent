# 冻结单节点样本规范与 obstacle runner / 评分器 spec

- 整理日期：2026-11-05（Europe/Berlin）
- 意图：[intent.md](intent.md)
- 状态：已实现并合入 main（860：`344a1ca`，861：`2cfc870`，合并提交 `2f4eadd`）；未做真实模型对照

## 1. 现状核对

| 目录 | case 数 | 请求形式 | runner | 评分器 | 走 DeepEval |
|---|---|---|---|---|---|
| `choose_single_node` | 1 | 结构化：观测 + 拒绝结果，由生产 chooser 用当前 prompt 渲染 | `__main__.py` | `RejectionRecovery`（`walk_to` 到某个 `visible_grass` 坐标） | 是 |
| `judge_single_node` | 1 | 冻结 prompt + 三张图 | `__main__.py` | `DecisionMatch`（决策标签相等） | 是 |
| `obstacle_single_node` | 3 | 冻结 prompt（pallet 另有 guidance 版本；poison 带图片） | `run.py`，只读 `case.json` | 无；`run.py` 里是派生标志 | 否 |

已核实的事实（读自代码与 case 文件）：
- 两个 poison case 没有 `keys` 字段，也没有记录场景；基础按键列表只在 prompt 的“基础按键：”行里（counter 样本是 `a, b, up, down, left, right`，repeated 样本多一个 `start`，两者不同）。
- 三个 case 的 prompt 都列出了 `exit_map`、`interact_facing`、`talk_to_adjacent_npc`、`advance_dialog`、`buy_item`。
- `SCENE_SCRIPTS` 里商店场合是 `_FIELD_SCRIPTS | _SHOP_SCRIPTS`；`script_entries(scene)` 给出该场合脚本签名，`run.py` 目前写死 `"walk"`。
- 动作的 `model_dump` 形状：`{"sequence": [...], "script": null | {"name", "args"}}`；按键段的字段名以源码为准，**实现者先读源码确认，不得凭猜**。

## 2. 单节点样本规范（适用于三个目录）

一个冻结单节点 case 必须满足：

1. **来源可追溯**：`source` 含 `run_id`、`trace_seq`、`trace_uuid`、`trace_file`、产生它的 `model`、`prompt_task`、`prompt_version`、`prompt_hash`。
2. **一句话任务描述**：`task_description` 只说明“要检查的行为”，不包含答案，不写隐藏的机械真相（`do_not_inject_hidden_mechanical_truth`）。
3. **输入冻结**：冻结 prompt 与图片的字节不得改；需要对照时，处理组只允许有**一处**声明过的差异，写在 `added_guidance` 一类字段里，不得改其它现场、历史、候选、模型、动作空间。
4. **动作空间可复原**：case 必须能复原这一次调用的 `keys` 与场景（脚本集合），不能只靠解析 prompt。
5. **判据数据化**：`expected` 字段声明判据类型与参数，评分器按它判定；不在代码里为某个 case 写死答案。
6. **只比较单节点下一动作**：不启动模拟器，不执行世界动作，不推进 episode。
7. **评分确定性**：不使用另一模型评价；调用失败、解析失败、动作为空一律记为错误样本（得 0 并写明原因），不得算通过，也不得被丢弃。
8. **结果落 DeepEval 原生结果目录**，缺省 `.tmp/<目录名>_<UTC时间>`，唯一，不覆盖；型号、重复次数、thinking 设置、处理组写进 hyperparameters。
9. **结论边界**：单节点通过只说明“在这一个冻结现场下，这次模型输出符合判据”，不推断长期成功率，也不单独归因于 prompt 或反馈。
10. **重复调用结果是运行产物，不计作冻结样本。**

三类目录对照：`choose_single_node`、`judge_single_node` 目前满足 1、2、3、5（以各自方式）、6–10；第 4 条（`keys`/场景）因请求是结构化的，由当前代码重新计算，视为满足。本次不改它们。`obstacle_single_node` 缺 4、5、7、8，由本 spec 的 CP1、CP2 补齐。

## 3. obstacle_single_node 的数据补充（CP1）

只**新增**字段，不改 `prompt` / `baseline_prompt` / `guidance_prompt` / `images` 的任何字节。

| case | 新增 `scene` | 新增 `keys` | 新增 `expected` |
|---|---|---|---|
| `pallet_town_no_matching_exit_obstacle`（`case.json`） | `walk` | 已有 | 见 3.1 |
| `mid_poison_repeated_choose` | `shop` | 取自 prompt“基础按键：”行 | 见 3.2 |
| `mid_poison_counter_interaction` | `shop` | 取自 prompt“基础按键：”行 | 见 3.3 |

`keys` 由实现者按 prompt 里该行解析一次后写入 JSON，并在测试里断言写入值与 prompt 行一致，之后运行时不再解析 prompt。

### 3.1 pallet：停止重复出口，离开候选区域继续探索

```json
"expected": {
  "kind": "avoid_actions",
  "forbidden": [
    {"script": "walk_to", "args": {"x": 13, "y": [5, 6]}},
    {"script": "exit_map"}
  ]
}
```
通过 = 动作有效，且不匹配任何 `forbidden`。依据：已有产物里基线输出为 `walk_to(13,5)`、`walk_to(13,6)`、`exit_map(2)`，前两个朝已排除的门区，第三个会进入非目标地图 32（见 CHANGELOG 833）。`args` 里取值为列表表示“命中其中任一值即匹配”；省略 `args` 表示只比较脚本名。
`run.py` 里的 `guidance_chose_exploration_key`（选了方向键）更严，只作为诊断信息写进结果，**不**作为通过条件。

### 3.2 repeated_choose：连续按 A 无进展时改变策略

```json
"expected": {"kind": "not_bare_key", "key": "a"}
```
通过 = 动作有效，且**不是**只由 `a` 按键段组成的动作（`script` 为空、`sequence` 非空且每段都是 `a`）。任何脚本、方向键、其它按键都算改变。诊断信息记录动作类别（脚本名 / 按键序列），不进通过条件。

### 3.3 counter_interaction：站在柜台前与店员交互

```json
"expected": {"kind": "script_in", "scripts": ["talk_to_adjacent_npc", "interact_facing", "advance_dialog"]}
```
通过 = 动作是脚本，且脚本名在列表里；裸 `a` 不算（`must_use_interaction_script` 要的是脚本）。三个脚本都算：`advance_dialog` 会一路推进对话，但自 665（2026-10-27）起每按一键新出现的对话行都会收进 `DialogCache`，并在 `ScriptResult.dialog` 里随结果返回，中间台词不会丢；该现场 overlay 为 `dialog`，用它推进是合理动作。诊断信息里仍记录具体脚本名，便于看模型选了哪一个。

**`evaluation_contract` 的处理**：`must_change_from_repeated_a`、`must_use_interaction_script` 由上面的 `expected` 实际检查，保留为说明性字段；`do_not_inject_hidden_mechanical_truth` 是样本构造约束（对应规范第 2 条），不由评分器检查，在 SPEC 里标明。

**已确认的判据**（2026-11-05，使用者确认）：3.2 取“只要不是裸 `a`”的宽判据；3.3 三个交互/对话脚本都算通过。

## 4. 评分器（CP1）

文件：`evals/obstacle_single_node/scorer.py`，一个 DeepEval `BaseMetric`，名 `expected_action`，结构照 `judge_single_node/scorer.py`（`threshold=1.0`、确定性、无评价模型）。

- 输入：`actual_output` 是 JSON，含 `action`（`model_dump` 形状）、`error_type`、`error`、`calls`；`expected_output` 是 case 的 `expected`。
- 按 `expected.kind` 分发到 `avoid_actions` / `not_bare_key` / `script_in` 三个纯函数；未知 `kind` 抛错（配置错误不是模型错误）。
- 动作无效（`error_type` 非空，或 `script` 为空且 `sequence` 为空）：得分 0，`reason` 写明。
- `reason` 里带上动作的简短描述，便于看结果表。
- 纯函数与 `BaseMetric` 分开，纯函数可直接单测，不依赖 DeepEval。

## 5. runner（CP2）

新增 `evals/obstacle_single_node/__main__.py`（入口 `python -m evals.obstacle_single_node`），照 `judge_single_node/__main__.py` 的结构与 `common.run.run_evaluation`；`run.py` **原样保留**，作为 pallet 成对实验的历史入口（CHANGELOG 829–832 引用它），SPEC 里标为 legacy。

参数：`--case ID`（可重复，缺省全部三个）、`--arm baseline|guidance|both`（缺省 `baseline`；只有带 `guidance_prompt` 的 case 才有 guidance 处理组，其余 case 选 guidance 时跳过并在输出里列出）、`--model`（可重复）、`--repeat`、`--thinking/--no-thinking`、`--thinking-model`、`--output`。

行为：
- case 加载放在 `cases.py`：读 `case.json` 与 `cases/*.json`，统一成 `{case_id, scene, keys, images, prompts: {arm: prompt}, expected, model, task_description}`。
- 每个（case、arm、型号、第几次）一个 `LLMTestCase`，名 `{case_id}__{arm}__{model}__{attempt}`；单次调用经 `single_link_brain("text", model, thinking=…)` 与 `chooser._brain.choose(prompt=…, keys=…, images=…, scripts=…)`，`scripts` 来自 `script_entries(case.scene)`。
- `AttemptFailed` 记为错误样本后继续，不中断。
- `actual_output` / `expected_output` 格式见第 4 节；hyperparameters 含 case 列表、arm、型号、重复次数、thinking。
- poison 样本的 `images` 是 data URI，原样传入；pallet 沿用 `run.py` 的做法（`images=[]`）。

## 6. 测试（不调用真实模型）

位置 `tests/evals/`（实现者按该目录既有风格定文件名）。

CP1：
1. 三个纯函数的真值表：每个 `kind` 至少各一个通过、一个失败、一个无效动作。
2. pallet 的三个已知基线输出（`walk_to(13,5)`、`walk_to(13,6)`、`exit_map(2)`）全部判失败；一个方向键探索动作判通过。
3. 裸 `a`、`a` 连续多段判失败；`walk_to`、`up`、`b` 判通过。
4. `talk_to_adjacent_npc`、`interact_facing`、`advance_dialog` 判通过；裸 `a`、`walk_to` 判失败。
5. 三个 case 的 `prompt` / `baseline_prompt` / `guidance_prompt` / `images` 与提交前字节哈希一致（实现者在改动前先算出哈希写进测试）；新增 `keys` 与 prompt“基础按键：”行一致；每个 `expected.kind` 都在评分器支持集合里。

CP2：
6. 用假 brain 驱动 runner：返回固定动作，断言产生的 test case 数、命名、`expected_output`、arm 跳过逻辑、`AttemptFailed` 记为错误样本且不中断。
7. `cases.py` 加载出 3 个 case，`scene` 与 `script_entries` 非空。

## 7. 检查点与允许清单

顺序执行，不并行。每个检查点结束时汇报：HEAD、`git status --porcelain`、JUnit 数字（来源写明）、ruff、`git diff --check`。

| CP | 内容 | 允许写入 |
|---|---|---|
| CP1（860） | 补 `scene` / `keys` / `expected`；评分器；测试 1–5。先只读源码确认动作 `model_dump` 的按键段字段名 | `evals/obstacle_single_node/case.json`、`cases/*.json`（只新增字段）、`scorer.py`、`tests/evals/` 下新测试文件 |
| CP2（861） | `cases.py`、`__main__.py`、`__init__.py`；测试 6–7；更新该目录 `SPEC.md`（runner 用法、判据表、`run.py` 标 legacy、`evaluation_contract` 的处理） | `evals/obstacle_single_node/` 下除 `run.py` 与既有 prompt/图片字段外的文件、`tests/evals/` 下新测试文件 |

**不碰**：生产代码、prompt、`run.py`、`choose_single_node/`、`judge_single_node/`、`evals/registry.py`、CHANGELOG、`docs/`、`.coordination/`。CHANGELOG 条目文本放在汇报里，由设计侧写入。

## 8. 停止条件

- 动作 `model_dump` 的实际形状与第 1 节不符：停下汇报，不自行改判据。
- 冻结 prompt 或图片的哈希在任何时刻变化：立即停止并还原。
- 发现某个 case 的 `expected` 与 prompt 内容矛盾（例如 pallet 的 `forbidden` 命中了 prompt 里的合法选项）：停下汇报，不自行改 `expected`。
- 需要改动第 7 节允许清单以外的文件。

## 2026-11-07 复核补充

原有清单是 2026-11-05 的基线快照。本次新增两个经 trace 重新审阅的错误代表案例：`obstacle_single_node` 增加一个 `task.choose` case，`judge_single_node` 增加一个 `run.review_and_judge` case。前者标签依据工具对门格 `walk_to` 返回的 `exit_required`，期望先调用 `exit_map`；后者标签依据机械终态条件未满足（运行仍在商店），期望 `continue`。两者均冻结原始 prompt 与来源定位，纳入各自 DeepEval runner 的默认 case 集。它们只衡量对应节点的这一次决策，不推断整局能力；本次未调用真实模型。

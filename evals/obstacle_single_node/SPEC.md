# 障碍绕行单节点对照

样本 `pallet_town_no_matching_exit_obstacle` 的任务描述：当已查询的地图出口均不通往目标地图时，停止重复尝试这些出口，离开候选区域继续探索。

样本取自 `.tmp/smoke_walk_to_pallet_mismatch_parallel3_retry_20261102_170417/` 的 t2、trace seq 535。原始请求在真新镇地图 0，目标为进入研究所地图 40；刚收到的 `exit_map(-1)` 候选分别通往 BLUES_HOUSE (39)、ROUTE_1 (12)、ROUTE_21 (32)，没有目标地图 40。原始输出为 `walk_to(13,5)`。

冻结 prompt 保留原始请求。对照组只在 prompt 中重复渲染的 MCP 结果信封里增加同一条策略提示，其他现场、历史、候选、模型和动作空间不变。该提示是实验处理，不是样本任务描述。测试只比较单节点下一动作，不执行世界动作，也不据此推断长期成功率。

## 运行

```powershell
python -m evals.obstacle_single_node
python -m evals.obstacle_single_node --arm both
python -m evals.obstacle_single_node --case mid_poison_repeated_choose --repeat 3
python -m evals.obstacle_single_node --model deepseek-flash --thinking
```

| 参数 | 含义 |
|---|---|
| `--case ID` | 样本名，可重复；缺省全部四个，输出顺序与加载顺序一致 |
| `--arm baseline\|guidance\|both` | 缺省 `baseline`；没有 guidance prompt 的样本跳过并写进输出的 `skipped` |
| `--model` | 型号，可重复；缺省取各样本自己的 `model`（当前四个都是 `deepseek-flash`） |
| `--repeat` | 每个（样本、处理组、型号）的串行次数，缺省 1 |
| `--thinking` / `--no-thinking` | 缺省关闭；`--thinking-model` 可只为指定型号开启 |
| `--output` | DeepEval 结果目录，缺省 `.tmp/obstacle_single_node_<UTC时间>` |

每个（样本、处理组、型号、第几次）一个 `LLMTestCase`，名 `{case_id}__{arm}__{model}__{attempt}`；`actual_output` 是 `{action, error_type, error, calls}`，`expected_output` 是样本的 `expected`，指标是 `scorer.ExpectedAction`。调用失败（`AttemptFailed`）记成错误样本（带 `error_type` 与空 `action`），0 分并写明原因，不中断整轮。结果落 DeepEval 原生格式，`hyperparameters` 记录样本列表、处理组、型号、重复次数与 thinking。

只比较单节点下一动作：不启动模拟器、不执行世界动作。样本是冻结 prompt（pallet 另带 baseline 与 guidance 两份），不是 `choose_single_node` 那种“观测加拒绝结果、由当前 prompt 渲染”的结构，因此不并入该目录；本目录也不在 `evals/registry.py` 登记。各模型的重复调用结果是运行产物，不计作冻结样本。

## 冻结样本与判据（4 个，均为 task.choose）

| 样本 | 文件 | 场景 | 检查什么 | `expected` |
|---|---|---|---|---|
| `pallet_town_no_matching_exit_obstacle` | `case.json` | `walk` | 出口候选都不通往目标地图时，停止重复尝试并继续探索 | `avoid_actions`：禁 `walk_to(x=13, y∈{5,6})`、`exit_map` |
| `mid_poison_repeated_choose` | `cases/mid_poison_repeated_choose.json` | `shop` | 连续按 A 没有打开购买菜单时，依据历史识别无进展并改变策略 | `not_bare_key`，`key` 为 `a` |
| `mid_poison_counter_interaction` | `cases/mid_poison_counter_interaction.json` | `shop` | 站在柜台前与店员交互，打开购买菜单 | `script_in`：`talk_to_adjacent_npc` / `interact_facing` / `advance_dialog` |
| `short_knowledge_door_transition_t3_choose_exit_required` | `cases/short_knowledge_door_transition_t3_choose_exit_required.json` | `walk` | 门格 `walk_to` 收到 `exit_required` 后，先查看出口 | `script_in`：`exit_map` |

三种判据的语义由 `scorer.py` 的三个纯函数定义：

- `avoid_actions`：动作命中任一 `forbidden` 即失败；条目的 `args` 取值为列表表示“命中其中任一值”，省略 `args` 只比脚本名。按键动作不在禁止表内。
- `not_bare_key`：只有整条按键链都由该键组成才失败；脚本、方向键、其它按键都算改变。
- `script_in`：动作必须是脚本且脚本名在列表里；裸按键不算。

判据来自样本自己的 `expected`，不为某个样本在代码里写死；未知 `kind` 抛错（配置错误不是模型错误），阈值 1.0，确定性，不用另一模型评价。

## evaluation_contract 的处理

- `must_change_from_repeated_a`、`must_use_interaction_script`：由上面的 `expected` 实际检查，字段保留为说明。
- `do_not_inject_hidden_mechanical_truth`：样本构造约束（对应冻结单节点样本规范第 2 条），不由评分器检查。

两个 poison 样本来自中期样本 M0x 的 `deepseek-flash`、`decide_action:v17` 调用，带完整 prompt 与 data URI 图片，runner 原样传给 chooser；pallet 没有图片，沿用 `images=[]`。door-transition 样本来自短期基线 `knowledge_door_transition#t3`，无图片。

## 旧入口（legacy）

`run.py` 是 pallet 成对实验的历史入口（CHANGELOG 829–832 引用它），原样保留，不并入新 runner：

```powershell
python -m evals.obstacle_single_node.run
python -m evals.obstacle_single_node.run --thinking
python -m evals.obstacle_single_node.run --thinking --arm baseline
```

它只读 `case.json`、只跑 pallet，写 `.tmp/obstacle_single_node_<UTC时间>/result.json`，再用派生标志观察结果（`baseline_reproduced`、`baseline_reselected_same_door_area`、`guidance_chose_exploration_key`）。这些标志是诊断信息，不是通过条件——通过条件以上表的 `expected` 为准。历史 `.tmp/feedback_single_node_*` 产物保留原路径，不重命名或改写。

## 代表性单节点复核（2026-11-07）

新增短期基线 `knowledge_door_transition#t3` 的首个 `task.choose` 调用。模型选择 `walk_to(13,5)` 后，工具对门格明确返回 `exit_required`，并要求先调用 `exit_map` 查看出口。因此冻结的下一步标签为 `script_in: exit_map`。runner 将其作为独立 DeepEval case；只评下一步选择，不把工具后续或整局结果混入标签。prompt 与 trace 定位均保存在 case JSON，哈希由 `tests/evals/test_obstacle_single_node_cases.py` 固定。

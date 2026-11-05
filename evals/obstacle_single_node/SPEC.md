# 障碍绕行单节点对照

样本 `pallet_town_no_matching_exit_obstacle` 的任务描述：当已查询的地图出口均不通往目标地图时，停止重复尝试这些出口，离开候选区域继续探索。

样本取自 `.tmp/smoke_walk_to_pallet_mismatch_parallel3_retry_20261102_170417/` 的 t2、trace seq 535。原始请求在真新镇地图 0，目标为进入研究所地图 40；刚收到的 `exit_map(-1)` 候选分别通往 BLUES_HOUSE (39)、ROUTE_1 (12)、ROUTE_21 (32)，没有目标地图 40。原始输出为 `walk_to(13,5)`。

冻结 prompt 保留原始请求。对照组只在 prompt 中重复渲染的 MCP 结果信封里增加同一条策略提示，其他现场、历史、候选、模型和动作空间不变。该提示是实验处理，不是样本任务描述。测试只比较单节点下一动作，不执行世界动作，也不据此推断长期成功率。

运行方式：

```powershell
python -m evals.obstacle_single_node.run
python -m evals.obstacle_single_node.run --thinking
python -m evals.obstacle_single_node.run --thinking --arm baseline
```

每次运行写入新的 `.tmp/obstacle_single_node_<UTC时间>/result.json`，保存模型调用账与动作。历史 `.tmp/feedback_single_node_*` 产物保留原路径，不重命名或改写。

## 冻结样本（共 3 个，均为 task.choose）

| 样本 | 文件 | 检查什么 | 评估约束 |
|---|---|---|---|
| `pallet_town_no_matching_exit_obstacle` | `case.json` | 出口候选都不通往目标地图时，停止重复尝试并继续探索 | 无声明；`run.py` 用派生标志观察（是否又选同一扇门、是否改走方向键） |
| `mid_poison_repeated_choose` | `cases/mid_poison_repeated_choose.json` | 连续按 A 没有打开购买菜单时，依据历史识别无进展并改变策略 | `must_change_from_repeated_a` |
| `mid_poison_counter_interaction` | `cases/mid_poison_counter_interaction.json` | 站在柜台前与店员交互，打开购买菜单 | `must_use_interaction_script` |

两个 poison 样本来自中期样本 M0x 的 `deepseek-flash`、`decide_action:v17` 调用，带完整 prompt 与图片；`evaluation_contract` 里三项都是**声明**，目前没有代码检查它们。

## 现状与限制

- `run.py` 只读 `case.json`，只跑 pallet 一个样本；`cases/` 下两个 poison 样本还没有 runner，也没有评分器。
- 本目录直接调用 `BrainTool` 的 chooser，不走 DeepEval，也不在 `evals/registry.py` 登记。
- 样本是冻结 prompt（pallet 另带 baseline 与 guidance 两份），不是 `choose_single_node` 那种“观测加拒绝结果、由当前 prompt 渲染”的结构，所以没有并入 `choose_single_node`。
- 各模型的重复调用结果是运行产物，不计作冻结样本。

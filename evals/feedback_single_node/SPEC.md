# 出口反馈单节点对照

该目录只含一个冻结样本 `pallet_town_no_matching_exit_feedback`，独立于 `mid_walk_to_pallet` run 级结果和其他 brain_choose 样本。

样本取自 `.tmp/smoke_walk_to_pallet_mismatch_parallel3_retry_20261102_170417/` 的 t2、trace seq 535。原始模型请求在真新镇地图 0，目标是进入研究所地图 40；刚收到的 `exit_map(-1)` 候选为 BLUES_HOUSE (39)、ROUTE_1 (12)、ROUTE_21 (32)，没有地图 40。该节点原始输出为 `walk_to(13,5)`。

`case.json` 保存完整原始 prompt。同一 MCP 返回在 prompt 的“本层历史”和“上一个 MCP 工具结果”中各出现一次；反馈组在这两处都给该信封增加同一条 `feedback` 字段，除此之外 prompt 字符、候选、历史、模型、动作空间不变。没有附加 run/episode 上下文，也不执行世界动作。此设计只比较同一模型单节点下一动作，不能判断长期成功率。

默认关闭 thinking；可以通过 `--thinking` 对同一对 prompt 启用 provider thinking，再分别比较输出。thinking 开启时，DeepSeek 若返回 `reasoning_content`，会和决策调用账一并写入结果；thinking 关闭时不保存该字段。

运行方式：

```powershell
python -m evals.feedback_single_node.run
# 或启用模型 thinking
python -m evals.feedback_single_node.run --thinking
# 只跑无 feedback 的基线节点
python -m evals.feedback_single_node.run --thinking --arm baseline
```

每次运行会新建独立 `.tmp/feedback_single_node_<UTC时间>/result.json`，记录基线与反馈组原始调用账及动作。该样本有意保持单例，不并入先前三次 run 冒烟或既有 brain_choose 评测集。

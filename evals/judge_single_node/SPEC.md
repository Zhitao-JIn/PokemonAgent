# 冻结 judge 单节点样本

`case.json` 冻结了 M08 task2 的单次 `judge_success` 调用：完整 prompt、三张原始图片、来源型号和 trace 定位。样本来自 `eval-mid_pc_withdraw_and_heal#t1` 的 seq 160，prompt 版本为 v14。`cases/` 另收录重新复核的 run judge 代表案例，runner 默认遍历主样本和目录里的 JSON case。

## 判定

期望决策是 `continue`。冻结的当前画面仍处于 bag 菜单，可见 `POKé BALL` 和 `CANCEL`；task summary 却错误地断言 `bag_use` 会自动退出，并把末帧说成 bag 已关闭。原始模型输出为 `achieved`，其理由复述了错误摘要，与当前帧冲突。

## 运行

从仓库根目录运行 `python -m evals.judge_single_node`。它不启动模拟器，也不推进 episode；DeepEval 的 `decision_match` 是确定性标签比较。可重复传入 `--model`、用 `--repeat` 固定每个型号的串行次数；`--thinking` / `--no-thinking` 设置全局开关，或用 `--thinking-model` 只为指定型号开启。任一调用失败会作为错误样本记录，随后继续。缺省结果写入唯一的 `.tmp/judge_single_node_<UTC>` 目录，可用 `--output` 指定结果目录。

例如，三家模型各串行 5 次，只给 DeepSeek 开启 thinking：

```powershell
python -m evals.judge_single_node --model claude-haiku-5-5 --model gpt-6-luna --model deepseek-flash --repeat 5 --thinking-model deepseek-flash
```

该样本用于冻结节点回归，不改变生产 prompt、脚本或正式评测数据集。2026-11-07 新增的 `mid_buy_and_cure_poison_t2_run_judge_still_in_shop` 来自 `run.review_and_judge`：机械终态要求回到可行走场景，但 trace 末态仍在商店，机械评分为 fail；原始 judge 输出 `achieved`，故标签复核为 `continue`。该 case 同样按单次 judge 调用运行，不以整局成功率替代节点标签。

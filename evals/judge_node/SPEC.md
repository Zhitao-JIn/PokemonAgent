# judge_node

冻结 judge 节点的单次调用样本，在给定 prompt 与图片下比较模型决策。每个确认样本属于
`cases/*.json`；runner 只把 `prompt.text` 与 `images` 交给模型，不把标签、证据或
`baseline_output` 放入调用。

## 数据与判分

数据外壳见 `evals/common/node_case.py`。loader 只返回 `label_review.status == "confirmed"`
的 judge 样本，并断言 prompt 不包含基线输出或复核引文。数据版本默认从
`dataset/v20261107_pilot/cases/` 读取。

`decision_match` 对照 `expected_decision` 返回单次 0 或 1。汇总按型号及型号/层统计
`false_achieved_rate`（期望非 achieved 的样本中输出 achieved 的比例）与
`missed_achieved_rate`（期望 achieved 的样本中输出非 achieved 的比例）；解析或调用失败
记 0 分，并在结果中单列解析失败数。

## 运行

```powershell
python -m evals.judge_node --model deepseek-flash --repeat 3 --no-thinking
```

可重复传入 `--model`，用 `--thinking` 全局开启 thinking，或用 `--thinking-model` 只为
指定型号开启；`--output` 指定 DeepEval 结果目录；`--parse-retries N`（默认 2）在解析失败时最多额外重调 N 次，
最终输出带 `attempts`，全部失败仍按解析失败计分。省略 `--output` 时写入唯一的
`.tmp/judge_node_<UTC>` 目录。运行会直接调用生产 Brain provider，不启动模拟器。

DeepEval 输出每次调用的决策匹配结果；同目录 `summary.json` 按型号及层汇总准确率、两类
错误率和解析失败数。

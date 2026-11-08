# choose_node

冻结 choose 节点的单次调用样本，在给定 prompt 与图片下比较模型动作。每个确认样本属于
`cases/*.json`；runner 只把 `prompt.text` 与 `images` 交给模型，不把标签、证据或
`baseline_output` 放入调用。

## 数据与判分

数据外壳见 `evals/common/node_case.py`。loader 只返回 `label_review.status == "confirmed"`
的 choose 样本，并断言 prompt 不包含基线输出或复核引文。数据版本默认从
`dataset/v20261107_pilot/cases/` 读取。

`forbid` 在动作命中任一闭集 pattern 时失败；`allow_only` 只有命中至少一个 pattern 才通过。
pattern 支持带参数约束的脚本、单个裸键及 `walk_to` 坐标集合。`rule_pass` 为每个
case/model/repeat 返回 0 或 1；调用或解析失败记 0，解析失败另外计数。

## 运行

```powershell
python -m evals.choose_node --model deepseek-flash --repeat 3 --no-thinking
```

可重复传入 `--model`，用 `--thinking` 全局开启 thinking，或用 `--thinking-model` 只为
指定型号开启；`--output` 指定 DeepEval 结果目录；`--parse-retries N`（默认 2）在解析失败时最多额外重调 N 次，
最终输出带 `attempts`，全部失败仍按解析失败计分。省略 `--output` 时写入唯一的
`.tmp/choose_node_<UTC>` 目录。运行会直接调用生产 Brain provider，不启动模拟器。

DeepEval 输出每次调用的通过结果；同目录 `summary.json` 按 case 重复次数、型号和层汇总
通过率与解析失败数。

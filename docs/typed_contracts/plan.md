# 类型化契约（L7）plan

补写说明（2026-11-14）：编号 901，已合入。

## CP1（901）
基线 `2957868`，功能提交 `baf5c96`，合入 `d11a0b1`（单次 `--no-ff`），分支 `feat/l7-typed-contracts`。
允许清单（类别授权，以提交的改动文件为准）：`pokemon_agent/brain/`（`brain.py`、`interface/domain/model_call.py`）、`pokemon_agent/direct/`（`brain_tool.py`、`interface/ports.py`、`planning_validation.py`、`trace/`）、`pokemon_agent/harness/` 各层中解析脚本结果、组装 trace 请求与模型调用账的文件、`pokemon_agent/mcpclient/world_tool.py`、`pokemon_agent/schemas/harness/`（含 `communication/` 下新增的请求与脚本类型）及对应测试。
验收：全量 JUnit 3340 / 2 / 0 / 77（相比基线少一项旧兼容测试），失败为既有 `tests/direct/trace/test_model_identity.py` 的两个参数用例；脚本核验相关 222 / 0 / 0 / 0；变更文件 Ruff 检查与格式检查通过。

## 顺序
L6 之后；其后 L9（902）、L8（903）。

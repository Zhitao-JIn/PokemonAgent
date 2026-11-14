# 模型输入措辞归位与异常隔离（L9）plan

补写说明（2026-11-14）：编号 902，已合入。

## CP1（902）
基线 `d11a0b1`，功能提交 `d8f7bf6`，合入 `70eac4d`（单次 `--no-ff`），分支 `codex/l9-prompt-boundaries`。
允许清单（类别授权，以提交的改动文件为准）：`pokemon_agent/prompt/`（`registry.json`、`budget.py`、`harness_text/`、`interfaces/`、`tasks/fragments/budget/`、`tasks/harness_text/` 及六个受接线影响的任务版本）、`pokemon_agent/harness/` 三层 runtime 与 fallback / 判定相关文件、`pokemon_agent/build.py`、`pokemon_agent/direct/prompt_tool.py`、`scripts/smoke_chain_fixed.py`、`tests/_harness_fixtures/harness.py` 及对应测试。
验收：全量 JUnit 3340 / 2 / 0 / 77，失败为既有 `test_model_identity` 的两个参数用例；harness 与 prompt 边界相关 371 / 0 / 0 / 0；变更文件 Ruff 检查与格式检查通过。

## 顺序
L7 之后；其后 L8（903）。

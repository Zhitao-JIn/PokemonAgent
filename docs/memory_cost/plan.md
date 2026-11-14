# 记忆读写代价收敛（L8）plan

补写说明（2026-11-14）：编号 903，已合入。

## CP1（903）
基线 `70eac4d`，功能提交 `d2e19d1`，合入 `2115a07`（单次 `--no-ff`），分支 `codex/l8-memory-cost`。
允许清单（以提交的改动文件为准）：`pokemon_agent/memory/`（`__init__.py`、`index_journal.py`、`index_metadata.py`、`ports.py`、`recall.py`、`store.py`）、`evals/common/eval_services.py`、`tests/evals/test_eval_services.py`、`tests/memory/store/test_store_sidecar.py`、`tests/reviewer/test_memory_view.py`。
验收：全量 JUnit 3340 / 2 / 0 / 77，失败为既有 `test_model_identity` 的两个参数用例；存储、评测与 reviewer 相关 204 / 0 / 0 / 0；100 条写入不逐条重写快照、损坏增量重建、重启后轻量读取、非法记录报具名错误的探针均通过；变更文件 Ruff 检查与格式检查通过。

## 顺序
L9 之后，本轮最后一条线。

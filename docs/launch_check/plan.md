# 上线验收 · plan

依据 `intent.md`、`spec.md`（2026-11-21）。S2 = 912（主 session 2026-11-26 取号；用户 12:08 确认 spec）。

| 阶段 | 内容 | 谁做 | 号 |
|---|---|---|---|
| S1 清旧数据 | 设计给出逐项忽略/跟踪状态与删除命令（Git Bash），用户逐项确认后本机执行 | 设计 + 用户 | 不取号 |
| S2 CP0 报告脚本 | `scripts/launch_check_report.py`（`--preflight` 与 `--root`）+ 示范测试 | 建议 workbuddy（只读脚本，读现有 trace 词表） | 912 |
| S3 真机运行 | short 3 条 ≤¥10、mid 2 条 ≤¥25，cost_guard 兜底，总 ≤¥50 | 用户本机 | 不取号 |
| S4 核对与结论 | 用户贴报告输出，设计按 P1–P8 判定；有基础设施失败则另立项 | 设计 | 不取号 |

## S2 允许清单
- `scripts/launch_check_report.py`（新增）
- `tests/scripts/test_launch_check_report.py`（新增，只走公开入口，用手造的小型输出目录演示）
超出即停。不改 harness、评测入口、`cost_guard.py`、`aggregate_rounds.py`、`round_rows.py`。不调用真实模型。

## 并发
S2 与 910（只新增 evals/memory_store_recall/ 与 scripts/build_knowledge_queries.py）无文件交集。

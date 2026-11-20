# 知识库全覆盖与检索金标 · plan

依据：`intent.md`、`spec.md`（2026-11-20）。编号待主 session 派发令给出，取号后回填本表。

## 检查点

| 检查点 | 内容 | 建议执行方 | 号 |
|---|---|---|---|
| CP0 | 基线：检索求解器 + 数据集 v20261120_knowledge（现有 15 原子能对上的 gold + 库缺口记录）+ 基线数字（K4/K5） | gpt | 待取 |
| CP1 | 现有 15 原子迁移新字段 + `scripts/check_knowledge_atoms.py`（K2/K6）；依赖 CP0 合入（基线须在未改库上跑） | workbuddy | 待取 |
| CP2+ | 内容批：覆盖地图一族一批（≤30 原子）；每批单独立项取号；gpt 起草→设计审→world 核实→用户抽检→合入 | gpt（起草）/ workbuddy（机械） | 逐批取号 |

CP0 完成并验收后先出覆盖地图 `coverage_map.md`（设计 session 与 gpt 迭代，不属执行方允许清单），再排 CP2+。

## CP0 允许清单
- `evals/memory_store_recall/knowledge_recall.py`（新增：检索求解器与度量）
- `evals/memory_store_recall/dataset/v20261120_knowledge/queries.jsonl`、`manifest.json`、`README.md`（新增）
- `scripts/build_knowledge_queries.py`（新增：用 `build_knowledge_query` 与脚本化按键取关键帧生成 query）
- 测试：`tests/evals/memory_store_recall/test_knowledge_recall.py`（新增，仅示范用法）
超出即停。不改 `solver.py`/`scorer.py`/`dataset.py`、不改知识库、不调 LLM。

## CP1 允许清单
- `memory/knowledge_memory/` 下现有 15 个原子文件（仅 frontmatter `metadata` 追加字段，正文不改）
- `scripts/check_knowledge_atoms.py`（新增）
- `tests/scripts/test_check_knowledge_atoms.py`（新增）
前置：用户先提交 `movement_and_obstacles` 的未提交改动。超出即停；`index.jsonl` 不入清单。

## 并发与契约
不触及 harness/契约；与 909（仅 `tests/mcpclient/world_tool/test_mcp_world_tool.py`）无文件交集。内容批合入前须用户抽检。

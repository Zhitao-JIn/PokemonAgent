# 964 查询数据集｜与实验对照臂一致的版本

964（POK-3）对照臂实际使用的数据集，用于在 `main` 上直接复现对照臂。

| 文件 | 来源 | SHA-256 |
|---|---|---|
| `queries.jsonl`（150 条） | 与 `v20261128_964_knowledge/` 逐字节相同 | `00d6476e730da91fff745fa6ce9275b720b9437a12d23fb418de13487beec27d` |
| `blacklist.json` | 与 `v20261128_964_knowledge/` 逐字节相同 | `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570` |
| `manifest.json` | 实验对照臂清单，逐字节拷贝 | `4a4860a13aa95ef53ca005dcd9d577cb74d16515b22b7d7a63cd787757ff1f6f` |

- 与 `v20261128_964_knowledge/` 的唯一数据差异：`975b2118…`、`b4e68608…` 两个原子的哈希（两者的 sidecar `verified` / `origin` 已更新，正文未改）。
- 清单的 `head`、`built_at` 沿用 946 来源值，不表示本次重算时间。
- 查询的来源、标注与划分说明见 `../v20261128_964_knowledge/README.md`；该目录保持冻结。
- 只对应对照臂（`memory/knowledge_memory` 原标题）。处理臂改写副本、清单与结果文件不在本目录。
- 运行时需显式传 `--dataset` 指向本目录；入口缺省数据集未改。
- 结果见 `docs/experiment/原子知识写法/06_写法对照结果_964.md`。

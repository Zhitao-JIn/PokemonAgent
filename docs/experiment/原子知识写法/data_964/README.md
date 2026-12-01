# 964 实验数据归档

964（POK-3）标题写法对照实验的输入、脚本与结果，从本机 `.tmp/964/` 按原目录结构逐字节归档。结论见 `../06_写法对照结果_964.md`。

| 内容 | 路径 |
|---|---|
| 两臂知识库副本（各 25 原子） | `control/library/`、`treatment/library/` |
| 两臂正式与预检数据集 | `<臂>/dataset/`、`<臂>/precheck_dataset/` |
| 四次运行的结果与运行元数据 | `<臂>/recall*.json`、`<臂>/precheck_recall*.json` |
| 准备脚本、分析脚本与分析结果 | `prepare_and_verify.py`、`analyze_964.py`、`analysis.json`、`verification_report.json` |
| 环境指纹、运行起止记录、测试记录 | `environment.json`、`logs/*_runs.json`、`pytest_964.xml` |

- `SHA256SUMS` 覆盖归档的数据文件（不含本文件与 `.gitattributes`）：在本目录执行 `sha256sum -c SHA256SUMS`。
- `.gitattributes` 关闭换行转换，保留原始字节（部分结果文件是 CRLF）。
- 脚本内路径固定为 `.tmp/964/`：复跑分析时先把本目录内容拷到仓库根 `.tmp/964/`，再运行 `python .tmp/964/analyze_964.py`。脚本会改写 `.tmp/964/analysis.json` 与 06 报告。
- 复跑检索的命令与环境见 06 报告；需要本机 memlab 与 `MEMLAB_MEILI_MASTER_KEY`（不在仓库内）。
- 四次运行的 stdout/stderr 当时未落盘，归档里没有。
- 未归档：两个原子 sidecar `origin` 指向的 965 来源报告（`.worktrees/knowledge-world-965/.tmp/965-world/report.json`）。
- 归档时核对（Linux、Python 3.11，仓库外导出副本，`PYTHONPATH` 为仓库根）：`analyze_964.py` 退出码 0，生成的 `analysis.json` 与归档版只差换行符，06 报告只差记录该文件大小与哈希的那一行。

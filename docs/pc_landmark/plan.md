# plan —— PC 作为地图专属地标

> 依据：`docs/pc_landmark/spec.md`（v2）。

- **角色**：设计侧（我）写文档、派发、验收、提交；执行方只改代码、写测试、跑命令、按给定编号写 changelog，不提交。
- **检查点**：单检查点 CP1（844），不拆分。
- **changelog 编号台账**：CP1 = 844。
- **分支与 worktree**：分支 `feat/pc-landmark`，worktree `.worktrees/pc-landmark`，基线 `94645bb`（当前分支 `codex/mid-baseline-20261102` 含 intent/spec 文档的最新提交）；由用户在 Windows 上原生创建。
- **回退**：一个检查点一个提交，用 `git revert`。
- **与别的任务的文件交集**：派发前跑 `python .coordination/overlap.py`；本任务改动面集中在 `world/ram.py`/`world/interface/domain/`/`world/scripts/console_adapter.py`/`direct/brain_tool.py`，目前无活跃分支与之交叉。
- **耗时**：小（一个 if/elif 分支 + 一个 landmarks 扫描段 + 两处集合同步 + 测试）。
- **动手前第一步（不可省略）**：按 spec 第四节第 3 条，先用项目 `assets/rom` + 已有存档实机核验 PC 柜台格的 tile id 是否为 `0x52`、`wCurMapTileset` 是否为 `6`。核不对，停下汇报，不继续写代码。
- **合入后遗留**：PC 操作脚本（`heal_at_center` 等）要不要利用新的 `P`/`KIND_PC` 做"先看地图再走过去"的改法——本次不做，另案；Oak 的 PC、比尔的 PC 等其它"XXX's PC"变体——本次不做（intent 第五节已排除）。

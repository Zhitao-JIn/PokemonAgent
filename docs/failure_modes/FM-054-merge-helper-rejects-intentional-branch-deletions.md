# FM-054 合入工具拒绝功能分支中的有意删除

- 整理日期：2026-10-31（Europe/Berlin）
- 分类：T 工程·环境与可观测 / 工程/集成
- 状态：已复现；726 经原生 `git merge --no-ff` 合入成功，工具未修改
- 适用边界：此模式针对当前 `.coordination/merge_branch.py` 的分支差异校验；有意删除必须结合具体合入任务审查，不能一概视为安全。

## 现象与触发

726 在功能分支中有意删除了两个过时的 `decide_action` 快照文件。按流程调用 `merge_branch.py --tag 726` 时，脚本拒绝处理分支变更，因此没有生成合并提交。之后在主仓库确认没有暂存或已修改文件，再用原生 `git merge --no-ff feat/map-name`，删除被正确合入。

## 证据与定位

- 主线与功能分支的基线为 `3e13e2d`；功能提交为 `19369c9`。
- 被删除文件：`tests/prompt/golden/decide_action/synthetic-overlay-none.req.json` 与对应的 `.prompt.txt`。
- [.coordination/merge_branch.py](../../.coordination/merge_branch.py) 只接受分支差异状态 `A`、`M` 与 `R*`；遇到 `D` 会在建立合并树之前退出。`--allow-staged-deletions` 只放行主仓库工作区已有的暂存删除，不适用于功能分支自身的删除。
- 原生合并提交为 `7ccf166`，有意删除包含在提交中；主仓库全量 pytest 为 3091 tests、0 failures、0 errors、77 skipped。

## 根因与确认边界

合入脚本的分支状态白名单没有覆盖删除。这个限制避免脚本自行替换或删除文件，但也使已审查、已授权的删除无法通过脚本合入。此次只确认了工具行为，不推断所有分支删除都应自动放行。

## 处理方向与取舍

遇到功能分支有意删除时，先审阅删除对象并检查主仓库的暂存与已修改文件。用户授权后，可采用原生 `git merge --no-ff`；不要为通过脚本而把删除伪装成其它变更，也不要默认放宽工具的删除限制。

## 验收要点

核对合并提交包含预期删除、功能分支已成为主线祖先，并在合入后的主仓库运行全量测试。若工作区有暂存或已修改文件，先停止合并。

## 原始记录

- 726 合并过程：功能提交 `19369c9`、合并提交 `7ccf166`。
- [merge_branch.py](../../.coordination/merge_branch.py)

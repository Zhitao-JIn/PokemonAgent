# FM-073：知识库缺 PC 知识且 `pc_*` 脚本描述缺适用条件，脚本在 PC 任务里从未被使用

- 整理日期：2026-11-06（Europe/Berlin）
- 分类：W 世界·观测与脚本（次：M 记忆·上下文与收尾） / MCP 工具描述与知识覆盖
- 状态：已补知识条目与脚本描述并合入 main（`23fc9ed`）；M13×3 中 4/7 个 task 使用 `pc_*` 脚本（基线 0/3），但知识条目只在 1/3 次运行里被召回，n=3。
- 关联：[FM-067](FM-067-mcp-rejection-feedback-insufficient-for-recovery.md)、[FM-069](FM-069-pending-pc-selection-treated-as-clearable-leftover.md)。
- 适用边界：PC 场景下脚本入口条件的表述与检索覆盖；不涉及脚本内部实现缺陷。

## 现象与触发

基线 M13 三个 task 没有使用任何 `pc_*` 脚本，全靠按键在 PC 菜单里摸索，并反复选错 PC。

## 证据与定位

- 基线：`pc_*` 使用 task 占比 0/3。
- 知识库中无 PC 相关条目；`PC_SCRIPTS` 的描述没有写明“可用于/不适用前置”（`walk_to` 等已有该写法），模型无从判断何时可用，脚本遇到入口挂着另一台 PC 的 `Accessed …` 时才会失败。
- 因果强度：缺口事实确定；“因此脚本从未被用”是推断，真实重跑中补齐后使用率上升支持但不证明（n=3，且受 FM-071 同时修复影响，无法分离各因素贡献）。

## 根因与确认边界

知识覆盖和工具描述两处缺口。未确认：两者各自的贡献。

## 处理方向与取舍

新增知识 `memory/knowledge_memory/dbf19ba560724d2e892bcfab9f3b7078.md`（topic pc_menu）；`world/scripts/scenes/pc.py` 的 7 条描述补“可用于/不适用前置”（D2）；`pc_items.py`/`pc_pokemon.py` 文档串同步；测试 `test_pc_script_docs_match_world.py` 钉住描述与 world 一致，`test_pc_knowledge_recall.py` 钉住召回。动作空间不变（D1=B）。

## 验收要点

- 真实模型：`pc_*` 使用 task 占比 4/7（基线 0/3）；机械判定 3/3 pass（基线 unjudgeable）；花费 ¥0.44。
- 缺口：知识条目在 3 次运行中仅 1 次被召回；脚本在入口挂起 `Accessed …` 时的失败路径未被真实模型触发。

## 原始记录

提交 `b4cbbe3`（CP4），合并 `23fc9ed`；CHANGELOG 866、867；证据 `docs/pc_task_chain/evidence.md` 第七章。

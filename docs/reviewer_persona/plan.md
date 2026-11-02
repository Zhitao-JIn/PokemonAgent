# plan —— Reviewer 对话主干（第一期）：步骤、关卡、回退与合入

> 流程位置：intent.md → spec.md → **plan.md** → 执行 → 验收 → 合入
> 依据：`docs/reviewer_persona/spec.md` v1；协作规则见 `docs/workflow.md`
> 基线：main `e7155c3`

## 一、角色

| 角色 | 负责 |
|---|---|
| 设计侧 | 读代码核事实、写文档、分配编号、写交接消息、验收、验收后统一提交 |
| 执行模型 | 在 worktree 里改代码、写测试、跑命令、按给定编号写 CHANGELOG、汇报；不 add / commit / merge / rebase / reset / stash / checkout |
| 用户 | 在 Windows 本机用 PowerShell 建 worktree、执行设计侧给的提交命令、第一期完成后的真机跑、合入 |

## 二、工作位置

- 仓库：`D:\Users\GummiGu\PycharmProjects\Pokemon_Agent`
- 分支：`feat/reviewer-persona`，基于 main `e7155c3`
- worktree：`.worktrees/reviewer-persona`（仓库内；由用户建，不从沙箱建）
  ```powershell
  git worktree add .worktrees\reviewer-persona -b feat/reviewer-persona e7155c3
  ```
- 文档（`docs/reviewer_persona/` 三份）由设计侧复制进该 worktree 并作为分支第一个提交；这三份现在只在主工作区未跟踪。
- 解释器：复用主仓库 `.venv`；worktree 内不运行 `uv run` / `uv sync` / `pip install`；首步验证 `import pokemon_agent` 的 `__file__` 位于 worktree 之下。
- 未跟踪但必需的依赖：只写测试 + 脚本化替身，不跑真实模型或 ROM，不需要复制；`DEEPSEEK_API_KEY` 仅在 pytest 所在 shell 设为 `dummy`（现有 reviewer 入口测试需要）。
- 主工作区当前有别的未提交改动（`docs/ROADMAP.md`、`langfuse/`），不属于本任务，不碰。

## 三、检查点与依赖

| 检查点 | 内容 | CHANGELOG | 依赖 | 关卡 |
|---|---|---|---|---|
| CP1 | 内核：`DiscussionTurn` / `ReviewProposal.voice`；`Hub` 的讨论记录、`stage`、`discussed`、`add_reviewer_turn`；`AiReviewer.run_turn(ask, discussion)`；AI 席带记录、`voice`、无异议（含 `_forced_submit`）；`ReviewerApp` 讨论后不倒计时、把 `voice` 写入记录 | 659 | 无 | 默认全量 + ruff 全绿；新增用例覆盖 D3 D5 D6 D7 D8 D9；三个破坏验证 |
| CP2 | 翻译器与分流：`IntentTranslator` 端口与实现、`intent.md` 指令、`review.translator_timeout_s`、`Commands` 的 `/` 分流与自由文本通道（D4 映射）、`__main__` 装配、既有终端测试改为 `/` 命令 | 660 | CP1 | 默认全量 + ruff 全绿；映射与阶段约束用例；破坏验证（`thinking` 阶段 `send`） |
| CP3 | 终端朴素版：行首标签、`show_proposal` 播 `voice`、去命令清单、回显行；`docs/reviewer/*.md` 措辞同步 | 661 | CP2 | 默认全量 + ruff 全绿；终端输出用例；文档与代码一致 |

每个检查点做完就停下汇报，设计侧验收并提交后才放行下一个。一个检查点一个提交。

## 四、每个检查点的允许改动文件

见 spec 第四节。分配到检查点：
- **CP1**：`schemas/reviewer/interaction.py`、`schemas/reviewer/__init__.py`、`reviewer/ports.py`、`reviewer/hub/hub.py`、`reviewer/hub/ports.py`、`reviewer/app.py`、`reviewer/seats/ai/seat.py`、`reviewer/seats/ai/prompts/system.md`、`tests/reviewer/**`、`tests/_doubles/reviewer.py`、`CHANGELOG.md`
- **CP2**：`reviewer/ports.py`、`reviewer/hub/commands.py`、`reviewer/hub/ports.py`、`reviewer/seats/ai/translator.py`、`reviewer/seats/ai/prompts/intent.md`、`reviewer/seats/ai/__init__.py`、`reviewer/__main__.py`、`settings/schema/review.py`、`settings/default.json`、`tests/reviewer/**`、`tests/_doubles/reviewer.py`、`tests/_doubles/reviewer_link.py`、`CHANGELOG.md`
- **CP3**：`reviewer/seats/human.py`、`reviewer/hub/context.py`、`reviewer/hub/commands.py`（仅 `_CONTROL_HELP` 文案）、`tests/reviewer/**`、`docs/reviewer/*.md`、`CHANGELOG.md`

## 五、与其他任务的交集（派发前 `overlap.py` 核对）

台账显示 reviewer 前序 R1–R10 均已合入 main；当前无活跃分支动 `pokemon_agent/reviewer/**`。`settings/default.json` 与 `settings/schema/review.py` 会与并行的配置类任务有交集可能，派发前再跑一次 `python .coordination/overlap.py`；`CHANGELOG.md` 顶部插入处可能冲突，合并时按编号排序，不改编号。

## 六、changelog 编号台账

| 号 | 用途 | 状态 |
|---|---|---|
| 659 | CP1 内核 | 已登记，待派发 |
| 660 | CP2 翻译器与分流 | 已登记，待派发 |
| 661 | CP3 终端朴素版与文档 | 已登记，待派发 |

## 七、回退

一个检查点一个提交，回退用 `git revert <提交>`，不重写历史。CP2 会改 `default.json`（新增 `translator_timeout_s`）：回退时一并回去；若 `state_schema_hash` 或配置快照哈希有测试守卫，以测试结果为准。

## 八、耗时（估计）

CP1 约半天，CP2 约半天，CP3 约 2 小时；加验收与真机，总计一到两天。

## 九、PR 组织

三个检查点三个提交，外加文档提交作为第一个，一个 PR。合入由用户做。

## 十、合入后遗留（另案处理，不并入本项）

- 后续期：推翻/插话的自然语言入口与二次确认；臭橡皮人格口吻、术语换装、幕后词检查；开场情况说明；回显不露选项名；文案模块集中化。
- 真机跑通后，根据 `voice` 与共识稿的实际表现，决定正文是否要默认展示。

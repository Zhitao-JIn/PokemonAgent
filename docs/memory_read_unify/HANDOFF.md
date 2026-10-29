# 交接：记忆读取统一 + 目标计划表统一（设计侧，2026-10-29 结束时）

> 给接手的设计侧会话（弱模型可做调度与机械动作，强模型做验收与设计判断）。
> 用户：中文，手机上看，先给结论再给命令。用户做：合并确认、跑全量 pytest、删除文件、清理 worktree、所有删除操作。

## 一、当前状态

- 仓库 `main` 在 `c767fd9`。以下为**未提交**工作区改动（设计侧文档，需要整体提交）：
  - 新增 `docs/memory_read_unify/`：`intent.md`、`spec_712a.md`、`spec_712b1.md`、`spec_713a.md`、`spec_713b.md`、`spec_712b2.md`、本文件。
  - 修改 `docs/progressive_memory/intent.md`、`docs/progressive_memory/spec.md`（已重写，700 的渐进实现）。
  - 修改 `docs/memory_view/spec.md`、`docs/handoff/memory_read_simplify.md`（顶部加"作废/已取代"提示）。
  - 不是我们的，不要提交：`docs/reviewer_persona/`、`langfuse/`。
- 已合入 main：698、702、706、707、707b（`CHANGELOG.md` 顶部）。
- 708 的 spec 已在 main（`docs/eval/parcel_task/spec.md`），实现未开始。709、710、714、697b 未写 spec。
- 三个已合并的 worktree 待用户清理（均 `prunable`）：`bridge-smoke`、`executor-bridge`、`oracle`。另有一个 `memory-test` 目录用途不明，请用户确认后再处理。
- 698 遗留：用户需把 `experiment/oracle_out/` 拷到主仓库并清 worktree。
- 其他遗留：`uv lock`、`git push`（origin 落后）。

## 二、已完成的设计决策（不再讨论，除非用户推翻）

### 命名与类型（712a、712b-Ⅰ、712b-Ⅱ）
- 层号只在文档标签里：campaign L0（新）、run L1、episode L2、task L3。`plan_run`、`plan_episode`、`plan_task` 函数名不改。
- 每层两种 id：目标 id（`<层>_goal_id`，逻辑的，重试不变）、执行 id（`<层>_id`，每次派发一个）。值格式不动。
  - run：`run_goal_id`（预留）、`run_id`；episode：`episode_goal_id`（原 `goal_id`）、`episode_id`；task：`task_goal_id`（原 `entry_id`）、`task_id`。
- `Goal` 统一为一个类（`goal_id`、`goal`、`success_criteria`、`max_steps`），取代 `Task` 与旧 `Goal`，不带 `initial_state_hint`。
- `PlanEntry` 统一为一张表类（`goal`、`status`、`attempts`、`last_child_id`、`note`、`overturned`、`round`、`eval_frozen_subgoals`），取代 `GoalEntry`、`TaskEntry`。
- 评测专用前缀：`eval_freeze_run_plan`、`eval_freeze_episode_plan`、`Termination.EVAL_FROZEN_ITEM_FAILED`（值 `eval_frozen_item_failed`）、`eval_frozen_subgoals`。档位名 short/mid/long 不改。
- world reset 的五个目标参数是死参数，整体删除（712a），world 契约不再收目标。
- campaign 层：本次只做存盘字段（`RunMemory.campaign_id`，默认 `"default"`）。`run_goal_id`、`plan_campaign`、campaign 冻结开关延后到 714。

### 读取（713a、713b、700）
- memory 服务端新增 `index(scope)`（scope 恰好一个键：`campaign_id`/`run_id`/`episode_id`/`task_id`，返回目录行，行里永远带摘要与 index）、`expand(ids)`（完整记录，无字符上限、不截断）。run、episode 写入按 id 幂等，先写者赢。
- `recall` 最终只留 knowledge。run、episode、task、act 的读取全部走 `index` + `expand`。
- 没有 `MemoryView` 类，没有字符预算，没有 K 局规则（`max_episodes` 约束即可）。
- brain 新增方法 `select_expansion`（只选不取）。两种实现由配置 `loop.memory_expansion` 决定：`fixed`（默认，返回此前全读会读的 id，不调模型、不写模型账）与 `progressive`（700 实现）。
- 读取分两种：**工作集**（本层直属下一级的完整记录，全读，不经选择）与**背景**（同父、同目标 id 的兄弟记录，经 `select_expansion`）。
- 三层背景：run 取 `index(campaign_id)` 去掉本 run；episode 取 `index(run_id)` 中同 `episode_goal_id` 的他局；task 取 `index(episode_id)` 中同 `task_goal_id` 的此前 task，由 task 的 `perceive` 首圈自己读（`dispatch_task._task_index` 与 `TaskInput.task_index` 删除）。
- 删除 `EpisodeOutput.memory`、`TaskOutput.memory`。`summarize_run`、`summarize_episode` 经 memory 读素材。

### 渐进（700）
- 只补渐进实现：提示词 `select_expansion`（不得含任何游戏具体内容）、`models.retrieve` 位置（缺省沿用 `models.plan`）、下钻循环、预算（每背景读取点 2 轮、每轮 2 条，只按计数）、终止与失败不挡路、三种 trace 账。
- 固定实现与工作集全读的行为不变。

## 三、已知的有意行为差异（713b，需用户确认是否接受）

| 编号 | 差异 | 状态 |
|---|---|---|
| X1 | task 背景按 `task_goal_id` 匹配（不再按目标文本） | intent Q1 已确认 |
| X2 | `summarize_run` 素材改为库里本 run 全部 episode（异常空章也进入） | **spec 推导，用户未逐条确认** |
| X3 | 空章的 `pointers`、计数改由读取得出，不再取 state | intent Q2 已确认口径，细节未确认 |
| X4 | `read_act_memory` 读账的 `query`、`refs` 收窄到本 task | **spec 推导，用户未逐条确认** |

开工前请用户确认 X2、X4。不接受的话，713b 需要修改后再派。

## 四、派工顺序（依赖）

1. 提交本次设计文档（整个索引提交，见第五节）。登记账本（见第六节）。
2. **712a**（可随时插入，最小）。
3. **712b-Ⅰ**（存盘字段）→ **713a**（服务端只加不删）→ **713b**（读取迁移、删 output.memory、recall 收缩）。
4. **700**（渐进实现）。
5. **708**（已有 spec）与 **712b-Ⅱ**（纯改名）并行 → **709**（待写 spec）。
6. **710**：固定与渐进两种策略的种子一起冻结（待写 spec，依赖 709）。
7. **消融**（用户定时间）。
8. 之后：714 campaign 层落地、697b 文档同步、701 评测数据重生成、703 冻结与 tier 解耦、评测基线。697a、705 随时。

注意：712b-Ⅱ 是最大的机械改名，触及 `task_id` 约 500 处、`Task` 约 200 处。spec 第五节要求先产出 `.task_id` 接收者表，并分五个检查点各跑全量。派工时不要一次性交出。

## 五、提交与合并

- 文档类改动（本次设计文档）：整个索引提交，不带路径（环境限制，见 `.coordination/DESIGNER_HANDOFF.md` 第一节）。
- 执行方分支：`merge_branch.py --branch feat/xxx --worktree .worktrees/xxx --tag <编号> --message "merge: ... (<编号>)"`。有真冲突会停下不动，报告用户。
- 提交前必跑：`python3 scripts/check_prompt_boundary.py --root .`（四条 `[ OK ]`），以及 `ruff check . && ruff format .`。
- 每个会写 git 状态的命令后可能留下 `.git/*.lock`：用户没在跑 git 时，用 `os.replace` 改名为 `.git/stale-*`，不要 rm。
- 删除文件：给用户 `git rm` 命令，用户执行并暂存，核对暂存区全是预期的 D，再整个索引提交。

## 六、账本与基线

- 编号登记在 `.coordination/ledger.md`（本地，不入库）。需要登记：712a、712b-Ⅰ、713a、713b、712b-Ⅱ、700、714（待定）。
- 全量基线每次以**实测**为准。不要引用旧数字当基线：合并后数字 = main 当前数 + 分支新增数。
- 每个任务的验收：`failures=0`、`errors=0`、`skipped=72`；守卫四条 `[ OK ]`；ruff 三项；两种 `git diff --stat` 一致；CHANGELOG 五段条目。
- `state_schema_hash` 守卫：712a 不变，712b-Ⅰ、713b、712b-Ⅱ 会变，每次更新守卫常量并在 CHANGELOG 记旧值新值。

## 七、角色分工（按 DESIGNER_HANDOFF 第六节）

- **弱模型可做**：跑 `merge_branch.py`、按骨架写派工消息、写 CHANGELOG 条目、改账本与排期、做文档的逐条文字改动、清理 worktree 的命令整理。
- **需要强模型或用户**：验收执行方代码（读调用点与 trace，不能只看汇报）、写新 spec、判据与设计取舍、解读评测结果、710 的玩家。
- **用户**：所有删除、所有 `git push`、跑 pytest 并贴 JUnit、确认 X2、X4、批准派工。

## 八、派工前的待决问题

1. X2、X4 是否接受（见第三节）。
2. `memory-test` worktree 用途。
3. 712b-Ⅱ 是否拆成两个任务（先 CP1–CP2 类型统一，后 CP3–CP5 读取与评测命名）。当前 spec 是一个任务，体量大。
4. 709 与 710 的 spec 尚未写：709 依赖 708 的结果，710 依赖 709。
5. 700 的提示词目录与登记方式需要执行方先核实（spec 第五节第 2 项）。

## 九、交给下一个会话的第一步

1. 读本文件、`docs/memory_read_unify/intent.md` 第三至五节。
2. 请用户确认第三节 X2、X4 与第八节的待决问题。
3. 提交本次设计文档，登记账本。
4. 为 712a 写派工消息（骨架见 `.coordination/DESIGNER_HANDOFF.md` 第五节），附 `spec_712a.md` 的路径与"执行方不提交、不删除、不调用模型"等规则。
5. 等执行方回报，按第五节合并，请用户跑全量 pytest 并贴数字。

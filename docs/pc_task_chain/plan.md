# plan —— PC 任务链（pc_task_chain）

> 流程位置：intent（已确认）→ spec（`435f11d`）→ **plan.md（本文）** → 派工
> 依据：`docs/pc_task_chain/spec.md`（执行依据；本文与它不一致时以 spec 为准）、`docs/pc_task_chain/intent.md`。
> 基线：`main` @ `435f11d`，CHANGELOG 顶号 861。
> 分支 / worktree：`feat/pc-task-chain`，`.worktrees/pc-task-chain`（派 CP0 前由设计侧建，命令见第七节）。

## 一、角色

- **设计侧**：登记编号与台账、发派工、验收、写 CHANGELOG（与该检查点代码同一提交）、提交检查点、维护 FM。不写生产代码。
- **执行方**：只改代码与测试、写 evidence、汇报里给 CHANGELOG 条目**文本**；不提交、不合并、不改 `CHANGELOG.md` / 台账 / 本目录 intent / spec / plan。
- **用户**：CP5 前确认真实模型花费；在 Git Bash 合入分支。

## 二、检查点、编号、依赖

一个检查点一个编号、一次验收、一个提交；同一分支同一 worktree，**严格串行**。原因：CP1、CP2、CP3 都改 `prompt/registry.json`，CP4 与它们虽无文件交集，但共用同一份 N0 对照，串行省去合并成本。

| CP | 编号 | 内容（对应 spec） | 依赖 |
|---|---|---|---|
| CP0 | 862 | 真机按键矩阵 + 知识库定位（第三节、核对 #9）。**不改生产代码** | — |
| CP1 | 863 | C1 谓词 + 扫描门禁、C2 `task_frame` v2、C3 / C4 `memory_records` v7 | CP0 |
| CP2 | 864 | C5 规则文本：`decompose` v17、`decide_action` v19、`judge_success` v15 | CP1 |
| CP3 | 865 | C7 `summarize_task` v11、`summarize` v9 | CP0 |
| CP4 | 866 | C8 PC 知识、C9 `pc_*` 脚本说明与一致性测试 | CP0 |
| CP5 | 867 | 真实模型验证（只读运行，不改代码）；报告写进 evidence | CP1–CP4 |

**编号规则**：862–867 在派工前先登记台账；被驳回或作废的号标“空号”，不回收。CP5 没有代码改动，仍占一个号，用于 CHANGELOG 记录验证结论。

## 三、CP0 之后可能触发的分叉（预先写明）

CP0 的结论只会落在三种情形，对应动作在这里先定下，避免验收时临场改规则：

| CP0 结论 | 动作 |
|---|---|
| 三种挂起帧上方向键都不响应，`a` / `b` 推进对话（与 intent 第二节一致） | 按 plan 继续 CP1 |
| 某挂起帧上方向键**有**响应 | **停**。回 intent / spec 修订谓词范围与 C2 措辞，重新提交文档后才派 CP1 |
| `b` 在挂起对话上不推进，或恢复序列与 C8 所写不同 | 只改 C8 的知识要点与 C5 里"先 `a` 推进"的措辞，spec 修订后继续 |
| 知识库不是文件式（例如在记忆库里） | CP4 的允许清单按定位结果重写后才派 |

## 四、各检查点允许改动的文件

> 通则：每个检查点另含该检查点自己新增 / 必须适配的测试；**`CHANGELOG.md`、`.coordination/**`、`docs/pc_task_chain/{intent,spec,plan}.md`、`AGENTS.md`、`CLAUDE.md` 不列入任何执行方清单**；临时产物放 D 盘项目根（worktree 根）下，不入库。每个检查点的汇报都要逐文件对照本清单。

**CP0（862）**
- 新增 `docs/pc_task_chain/evidence.md`
- 新增 `scripts/pc_task_chain_matrix.py`（复用 `scripts/cp3_walkthrough.py` 的流程；只读 ROM 与存档，运行前后校验 `rom.ram` 哈希，改动则还原）
- 起点存档用既有 `knowledge_pc_save.state`、`mid_pc_deposit_then_capture.state`；需要新存档时存到 worktree 下 `.tmp/`，不入库。两个存档的入口前缀不同（CP0 勘查）：`mid_pc_deposit_then_capture.state` 面向 PC（`a,a` 到主菜单）；`knowledge_pc_save.state` 已在 BILL's PC 子菜单（`b` 回主菜单）
- **不改**任何 `pokemon_agent/`、`tests/`、`evals/`、`experiment/` 文件

**CP1（863）**
- 新增 `pokemon_agent/prompt/menu_under_dialog.py`（谓词，单一定义）；若 `prompt/` 的导出约定要求登记，改对应 `__init__.py`
- 新增 `pokemon_agent/prompt/tasks/fragments/task_frame/v2/`（`assemble.py` / `meta.json` / `prompt.md`，照 v1 的文件组成）
- 新增 `pokemon_agent/prompt/tasks/fragments/memory_records/v7/`（`assemble.py` / `meta.json` / `prompt.md` / `render_helpers.py`，照 v6）
- 改 `pokemon_agent/prompt/registry.json`（只切 `task_frame`、`memory_records` 两项的 `active`）
- 新增 `scripts/pc_task_chain_scan.py`（谓词命中集合 vs R-A 帧集合；复用 `scripts/cp3_scan.py` 的读法，不改它）
- 测试：新增 `tests/prompt/test_menu_under_dialog.py`、`tests/prompt/test_task_frame_menu_under_dialog.py`、`tests/prompt/test_history_noop_render.py`；适配 `tests/prompt/golden/*`、`tests/prompt/golden_cases.py`、`test_d9_render_goldens.py`、`test_current_frame_flags.py`（只允许版本串与渲染样例随新版本更新，**不放宽断言**）
- 冻结帧复用 `tests/_doubles/pc_modal_frames.py`；需要补帧时只允许在该文件**追加**
- 扫描门禁的 trace 输入：M12 `.tmp/mid_samples_20261104/…/trace/`、M13 `.tmp/mid_samples_20261105/m13_retry/…/trace/`（只读）与 28 个实验存档

**CP2（864）**
- 新增 `pokemon_agent/prompt/tasks/decompose/v17/`、`decide_action/v19/`、`judge_success/v15/`（各照上一版文件组成）
- 改 `pokemon_agent/prompt/registry.json`（只切这三项）
- 测试：新增 `tests/prompt/test_decision_layers_menu_under_dialog.py`（三角色同源 + 规则文本断言）；适配 `tests/prompt/test_decision_layers.py`、`tests/prompt/golden/*`、`golden_cases.py`、`decision_example.py`、`judge_layout_examples.py`
- 核对（不一定改）：`evals/choose_single_node/__main__.py` 引用的版本串。若引用 `decide_action` 的 active 版本，随之适配；若写死旧版本，保持不动并在汇报里说明

**CP3（865）**
- 新增 `pokemon_agent/prompt/tasks/summarize_task/v11/`、`summarize/v9/`
- 改 `pokemon_agent/prompt/registry.json`（只切这两项）
- 测试：新增 `tests/prompt/test_summarize_task_outcome_rule.py`；适配 `tests/prompt/test_distillation_fragments.py`、`test_distillation_layout.py`、`distillation_examples.py`、golden 中涉及摘要的样例

**CP4（866）**（知识库目录与索引机制以 CP0 定位为准，设计侧据此在派工时补全文件名）
- 改 `pokemon_agent/world/scripts/scenes/pc.py`（**仅** `PC_SCRIPTS` 的 `description` / `return_description` 文字；`pc_definition.py` 若需透传 `return_description` 参数，只加一个可选参数）
- 同步 `pokemon_agent/mcp_servers/world_script_tools/pc_items.py`、`pc_pokemon.py` 的 docstring
- 新增 PC 知识文件：`memory/knowledge_memory/<uuid>.md`（JSON frontmatter + 正文，`metadata.source` 为原文件名；CP0 已定位，文件式、git 跟踪）。索引（`index.json`、`vectors.jsonl`）是 gitignore 的派生物，**不入库**，靠 `refresh_changed()` 按 mtime+sha256 增量生效。**动手前先 grep** 有无测试或资产包断言知识文件数（现 14）或文件名清单，有则同批适配并写进汇报
- 测试：新增一致性测试 `tests/mcp_servers/test_pc_script_docs_match_world.py`；适配 `tests/world/scripts/test_script_catalog.py`（若断言了旧文字）、`tests/mcp_servers/test_mcp_script_tools.py`（同上）；新增知识召回测试（文件名在派工时定，须全仓唯一）
- **其余 `pokemon_agent/world/` 文件零改动**（spec C6）

**CP5（867）**
- 只改 `docs/pc_task_chain/evidence.md`（追加）与运行产物目录 `.tmp/pc_task_chain_cp5/`（不入库）
- 不改任何代码、配置、prompt、知识

## 五、验收：设计侧每个检查点的核对点

通用（每个 CP 都做）：
1. `git archive <基线>` 导出对照，`diff -rq` 得到的改动文件集合 = 汇报 = 本文该 CP 的清单；清单外改动判“机械后果”或“越权”，机械后果补进清单与 CHANGELOG，越权要求回退。
2. 读每个生产文件的实际 diff，对照 spec 条款。
3. JUnit 读原文件，失败名单与 N0 对比，总数核算 = N0 + 新增用例。
4. `ruff check . && ruff format --check`；`scripts/check_prompt_boundary.py`、`check_world_self_contained.py`、`check_trace_self_contained.py`；CRLF / LF 无整文件翻转（`git diff --ignore-cr-at-eol`）。
5. 汇报里的 pytest 尾行与我自己重跑的一致；`--durations=10` 前十行。

分 CP 的专项：

| CP | 专项核对 |
|---|---|
| CP0 | 矩阵每一格都有“画面是否变化 + 落点”，不是只写结论；`rom.ram` 哈希前后一致；知识库定位含目录、索引机制、`scene:pc` 召回不到的原因；与 intent 第二节假设逐条对照，有出入则触发第三节分叉 |
| CP1 | 谓词扫描命中集合 = R-A 帧集合（集合相等，不是包含）；谓词为假的帧渲染与 v1 **逐字相同**（用 v1 / v2 对同一批帧各渲染一次比对）；`world/` 零改动；旧版本目录未被改 |
| CP2 | 三角色“当前现场”片段字符串相等；`decompose` 新版本不再含旧“只有 `a`”一句；规则文本不含样本名、不含 PC 专属内容 |
| CP3 | 摘要 prompt 含终局字段与新判据；`summarize_task` 其余段落与 v10 逐字相同（diff 只落在判据一句） |
| CP4 | MCP docstring = world `description`（一致性测试）；`git diff <基线> -- pokemon_agent/world/` 的文件集合只含 `scenes/pc.py`（及可选的 `pc_definition.py`）；脚本执行逻辑、检查函数零改动；知识召回测试用 M13 seq 301 的 query 原文 |
| CP5 | 报告含每次运行的 run 目录、`config` 哈希、四个指标的原始数据；基线对比用 `.tmp/mid_samples_20261105/m13_retry` |

## 六、基线、对照与真实模型前置

- **N0**：CP0 开工第一步在 worktree 跑默认全量（`-m "not slow"`），汇报测试总数、失败名单、JUnit 路径。已知的既有失败（台账 2026-11-05；CP0 实测 N0 = 3360 / failures 4 / errors 0 / skipped 77）：`tests/evals` 里 3 例 `test_eval_service_wiring`（环境项）；`tests/prompt/test_d9_render_goldens.py::test_d9_parameter_renames_keep_rendered_prompt_snapshots` 1 例——`judge_run` 的 golden 快照过期（`5ed0be4`（848）把 `judge_success` 切到 v14 时只更新了 `judge_task` / `judge_episode` 两行，漏了 `judge_run`，自 840 起即失败，main 同环境复现）。`tests/world` 在 `6acde2b` 后全过。**该过期快照由 CP2 随 `judge_success` v15 重生成 `judge_*` 全部 golden 时一并更新**，CP2 汇报单独说明这一行；CP0、CP1 的失败集合不得超出这 4 例。
- **slow 套件**：（2026-11-05 修订）`tests/harness/checkpoint/` 已在 `4334fa6` 整体删除，`-m slow` 全仓收集 0 条，本条作废；等价回归证据用 CP5a 实测的 `tests/harness` 全绿（344/0/0/0）与 `tests/world`+`test_mid_composition`（378/0/0/0）。
- **CP5 前置清单**（全部通过才派）：存档 SHA-256（M12 / M13 两个样本）、ROM 字节数、配置覆盖方式（只用既有机制，沿用 M13 的 `run_config.json`）、密钥存在性（只查存在，不打印）、墙钟上限（每次 1680 秒）、调用上限、记忆根（worktree 根下 `.tmp/pc_task_chain_cp5/memory_root`）。
- **费用**：（2026-11-05 修订）真实模型验证只跑 M13×3（`--times 3 --times-parallelism 1`，同一 scorer 合并结算）；CP5a 实测 baseline 单次 M13 ¥0.6027（46.8 万 token、269 秒）、M12 ¥1.9086。M13×3 估 ¥1.8（同规模）～¥3.6（翻倍）；DeepSeek 余额 ¥16.49。护栏用 `cost_guard.py --limit-cny 5`（比用户的 20 元规则更严）。M12 可选补跑 1 次（约 ¥1.9～3.8），不作通过依据。
- 串行运行，不并行（沿用 `times_parallelism: 1`）。

## 七、建 worktree 与合入

建 worktree（Git Bash，由设计侧或用户执行；不加进度输出）：

```bash
cd /d/Users/GummiGu/PycharmProjects/Pokemon_Agent
git worktree add -q .worktrees/pc-task-chain -b feat/pc-task-chain main
source /d/Users/GummiGu/PycharmProjects/Pokemon_Agent/.venv/Scripts/activate
cd .worktrees/pc-task-chain
python -c "import pokemon_agent; print(pokemon_agent.__file__)"   # 必须指向 worktree 之下
```

- 每个检查点验收后：设计侧把 CHANGELOG 条目插到顶部，与该检查点代码同一提交（沙箱里用显式 `--git-dir` / `--work-tree`，提交后改名锁文件）。
- 全部通过后，合并命令由用户在 Git Bash 执行；给命令时附预演结论（基线以来 main 改了哪些文件、分支新增哪些文件、与未跟踪项有无重叠、有无冲突）。默认 `merge_branch.py --tag 862-867 --message "..."`，异常时改 `git merge --no-ff feat/pc-task-chain` 并在台账注明。
- 合入后：小冒烟（新测试目录）、台账记 main 新提交号、`CHANGELOG.md` 顶部相关条目补合并提交号。

## 八、回退

一个检查点一个提交，回退用 `git revert <该提交>`，不重写历史。依赖关系：CP2 依赖 CP1，回退 CP1 前先回退 CP2；CP3、CP4 只依赖 CP0（文档），可单独回退。`prompt/registry.json` 的回退会同时恢复 `active`，旧版本目录不删，因此回退不丢数据。

## 九、收尾：FM 登记

CP5 通过后，设计侧：
1. 为 spec 第一节 #2–#5、#7 对应的断点登记新 FM（编号接 `INDEX.md` 最大号，当前最大 FM-070），按 `TAXONOMY.md` 分类；
2. 在 FM-070 追加验证记录（指标 (a)(b)(c) 的前后对照）；
3. `CORRECTIONS.md` 追加记录；
4. 若 CP0 的挂起帧矩阵纠正了 FM-068 / 069 / 070 里的任何一句话，同步更正并注明日期。

## 十、风险登记

| 风险 | 缓解 |
|---|---|
| 谓词误命中其它场景 | CP1 扫描门禁用集合相等；多一帧即停 |
| 新 prompt 版本让别的样本退化 | 不在本任务范围内证明；CP5 只对 M12 / M13 报告，合入前提示用户另跑 short / mid 全量作回归 |
| 真机矩阵结论推翻 intent | 第三节预先写好分叉，停下而非硬做 |
| 知识库不是文件式 | 同上，CP4 清单重写后才派 |
| 模型随机性使 CP5 指标波动 | 每样本 3 次，报告原始数据与最大值；任一指标不达标即不通过，不取最优 |

# evidence —— CP0：PC 叠层对话真机按键矩阵与知识库定位

> 检查点：CP0（编号 862）｜分支 `feat/pc-task-chain`｜worktree `.worktrees/pc-task-chain`
> 基线：`main` @ `d65595ecfdfc56ee4679f198ee4e2edf7a7ab581`
> 日期：2026-11-05（Europe/Berlin）｜不调模型、不改生产代码

## 〇、结论

- 三种 `Accessed …` 挂起帧（含 SOMEONE's PC 的两页）上，**`a` 与 `b` 都推进对话，方向键与 `start` 一律无响应**；两个存档各 31 格，逐格完全一致（62 格 0 差异）。
- 道具菜单（S4）作对照：方向键**有**响应（`down` 移动光标），`b` 退回 PC 主菜单。
- 恢复路径成立：S1 → `a, a, b` 回到主菜单且光标在 `SOMEONE's PC`；S3 → `a, a`（两个 `a`）进入宝可梦存储菜单。
- 知识库是**文件式**：`memory/knowledge_memory/*.md`（14 条，随 git 跟踪）。**没有任何 PC 相关知识**，所以 `scene:pc` 召回不到它——不是排名问题，也不是索引或过滤问题。用 seq 301 的 query 原文离线复现，refs 与 trace 逐项相同。

## 一、方法与可复现命令

**存档**（两个都在本 worktree 内，只读）：

| 别名 | 路径 | 字节 | SHA-256 |
|---|---|---|---|
| `mid` | `evals/agent_goal_run/dataset/v20261103_mid_composition/states/mid_pc_deposit_then_capture.state` | 167677 | `2f254e418f5d8adfd6b153012699046f868a17736920a1170de6022a202c6fc7` |
| `knowledge` | `experiment/experiment_states/knowledge/knowledge_pc_save.state` | 167677 | `399807e6507de8fb57a5366c46bc4d56ef7a83e7b175acc2a04dca542a51d24f` |

**入口前缀**（走到「PC 主菜单、光标 `SOMEONE's PC`」）：`mid` = `a, a`；`knowledge` = `b`。
`mid` 读档时主角面向 PC 站在空地上（`scene=walk`，`a` 先出 `RED turned on the PC.`）；
`knowledge` 读档时已经在 BILL's PC 子菜单（`cursor=DEPOSIT PKMN`、对话 `What?`），一次 `b` 回主菜单。

**起始状态**（从主菜单起算）：

| 状态 | 按键 | 实测画面（scene / overlay / cursor / 对话） |
|---|---|---|
| S1 | `down, a` | `pc` / `dialog` / `RED's PC` / `Accessed my PC.` |
| S2 | `down, a, a` | `pc` / `dialog` / `RED's PC` / `Accessed Item Storage System.` |
| S3 | `a` | `pc` / `dialog` / `SOMEONE's PC` / `Accessed someone's PC.` |
| S3b | `a, a` | `pc` / `dialog` / `SOMEONE's PC` / `Accessed POKéMON Storage System.` |
| S4 | `down, a, a, a` | `pc` / `choice` / `WITHDRAW ITEM` / `What do you want to do?` |

> S3b 是 spec 第三节表里用 “Accessed POKéMON Storage System.” 命名的那一帧，实测是 SOMEONE's PC 的**第二页**；
> 第一页写的是 “Accessed someone's PC.”。两页结构相同、按键响应相同，故都测。

**时序**：读档后先空等 `PRE=20` 帧；每次按键 `button(key, delay=PRESS_FRAMES=10)` 再推进 `PRESS_FRAMES + TICK` 帧
（`TICK=90`，沿用 `scripts/cp3_walkthrough.py --tick` 默认值），随后 `settle()` 到 decode 字段连续 15 帧不变
（打字动画不算按键效果）。每格都 `reset()` 重新读档重来。

**判定**：取 `PyBoyWorld.perceive_task()` 的 `FrameObservation`；「画面是否变化」比较 `place`（`map:x:y`）、`scene`、
`overlay`、`cursor`、`dialog_text` 五个字段（即 `Observation.stall_key()` 的字段再加 `scene`），另单独记录整屏
（抹掉闪烁的 `▼`）与实心/空心光标。谓词 `menu_under_dialog`（`overlay == "dialog"` 且 `options` 非空）在脚本里本地计算，
生产代码未新增该函数。

**命令**（worktree 根，`.venv`）：

```bash
python scripts/pc_task_chain_matrix.py --out .tmp/pc_task_chain_cp0/matrix.json
```

脚本自检 `assets/rom.ram` 哈希，运行结束若被模拟器改写就用启动时的字节写回；`matrix.json` 里留
`ram_sha256_before` / `ram_sha256_after` / `ram_restored` 三个字段。原始结果另存 `.tmp/pc_task_chain_cp0/matrix.json`。

**基线 N0**（本 worktree、`.venv`、默认全量）：`tests=3360, failures=4, errors=0, skipped=77`，262.5s；
4 例为 `tests/evals/test_eval_service_wiring[...success|timeout|worker_error]` 与
`tests/prompt/test_d9_render_goldens::test_d9_parameter_renames_keep_rendered_prompt_snapshots`（`judge_run` 快照过期，
`5ed0be4` 切 v14 时漏更新；`_junit_cp0_single.xml` 是它单独重跑的输出，证明与顺序无关，主仓库同环境同样失败）。

## 二、矩阵

`mid` 存档 31 格；`knowledge` 存档 31 格，两存档逐格 `before` / `after` / 判定完全相等（0 处差异），下表只列一份。
「落点」= 按键后的 `overlay` / `cursor` / `dialog_text` / 选项数。

| 状态 | 键 | 画面变化 | 判定 | 落点 |
|---|---|---|---|---|
| S1 | `a` | 是 | 推进 | dialog / `RED's PC` / `Accessed Item Storage System.` / 4 |
| S1 | `b` | 是 | 推进 | dialog / `RED's PC` / `Accessed Item Storage System.` / 4 |
| S1 | `up` | 否 | 无变化 | dialog / `RED's PC` / `Accessed my PC.` / 4 |
| S1 | `down` | 否 | 无变化 | dialog / `RED's PC` / `Accessed my PC.` / 4 |
| S1 | `left` | 否 | 无变化 | dialog / `RED's PC` / `Accessed my PC.` / 4 |
| S1 | `right` | 否 | 无变化 | dialog / `RED's PC` / `Accessed my PC.` / 4 |
| S1 | `start` | 否 | 无变化 | dialog / `RED's PC` / `Accessed my PC.` / 4 |
| S2 | `a` | 是 | 推进 | choice / `WITHDRAW ITEM` / `What do you want to do?` / 4 |
| S2 | `b` | 是 | 推进 | choice / `WITHDRAW ITEM` / `What do you want to do?` / 4 |
| S2 | `up` | 否 | 无变化 | dialog / `RED's PC` / `Accessed Item Storage System.` / 4 |
| S2 | `down` | 否 | 无变化 | dialog / `RED's PC` / `Accessed Item Storage System.` / 4 |
| S2 | `left` | 否 | 无变化 | dialog / `RED's PC` / `Accessed Item Storage System.` / 4 |
| S2 | `right` | 否 | 无变化 | dialog / `RED's PC` / `Accessed Item Storage System.` / 4 |
| S2 | `start` | 否 | 无变化 | dialog / `RED's PC` / `Accessed Item Storage System.` / 4 |
| S3 | `a` | 是 | 推进 | dialog / `SOMEONE's PC` / `Accessed POKéMON Storage System.` / 4 |
| S3 | `b` | 是 | 推进 | dialog / `SOMEONE's PC` / `Accessed POKéMON Storage System.` / 4 |
| S3 | `up` | 否 | 无变化 | dialog / `SOMEONE's PC` / `Accessed someone's PC.` / 4 |
| S3 | `down` | 否 | 无变化 | dialog / `SOMEONE's PC` / `Accessed someone's PC.` / 4 |
| S3 | `left` | 否 | 无变化 | dialog / `SOMEONE's PC` / `Accessed someone's PC.` / 4 |
| S3 | `right` | 否 | 无变化 | dialog / `SOMEONE's PC` / `Accessed someone's PC.` / 4 |
| S3 | `start` | 否 | 无变化 | dialog / `SOMEONE's PC` / `Accessed someone's PC.` / 4 |
| S3b | `a` | 是 | 推进 | choice / `WITHDRAW PKMN` / `What?` / 5 |
| S3b | `b` | 是 | 推进 | choice / `WITHDRAW PKMN` / `What?` / 5 |
| S3b | `up` | 否 | 无变化 | dialog / `SOMEONE's PC` / `Accessed POKéMON Storage System.` / 4 |
| S3b | `down` | 否 | 无变化 | dialog / `SOMEONE's PC` / `Accessed POKéMON Storage System.` / 4 |
| S3b | `left` | 否 | 无变化 | dialog / `SOMEONE's PC` / `Accessed POKéMON Storage System.` / 4 |
| S3b | `right` | 否 | 无变化 | dialog / `SOMEONE's PC` / `Accessed POKéMON Storage System.` / 4 |
| S3b | `start` | 否 | 无变化 | dialog / `SOMEONE's PC` / `Accessed POKéMON Storage System.` / 4 |
| S4 | `b` | 是 | 推进（退回主菜单） | choice / `SOMEONE's PC` / 空 / 4 |
| S4 | `up` | 否 | 无变化 | choice / `WITHDRAW ITEM` / `What do you want to do?` / 4 |
| S4 | `down` | 是 | 光标移动 | choice / `DEPOSIT ITEM` / `What do you want to do?` / 4 |

要点：

1. **`b` 与 `a` 在三种挂起帧上完全等价**：同样的落点、同样的对话页。intent 第七.1 的旁证（M13 seq 245→246，`b` 让
   `Accessed Item Storage System.` 之后出现 `What do you want to do?`）成立，并且对 `Accessed my PC.` 与
   `Accessed someone's PC.` 一样成立。
2. **方向键与 `start` 在挂起帧上一律无响应**：S1/S2/S3/S3b 四态共 28 格，其中方向键与 `start` 的 20 格全部 `无变化`，
   整屏（抹掉闪烁的 `▼`）逐字未变——不只是 decode 字段相同。没有出现「光标移动」。
3. **S3 有两页**：第一页 `Accessed someone's PC.`，第二页 `Accessed POKéMON Storage System.`；两页都是 dialog 盖在
   同一张主菜单上（`cursor` 仍显示 `SOMEONE's PC`，屏上仍有实心 `▶`），按键响应相同。
4. **对照 S4**：活动菜单上方向键有响应（`down` 把光标从 `WITHDRAW ITEM` 移到 `DEPOSIT ITEM`）；`up` 在第一项
   不环绕（无变化）。这正好说明「无变化」不是脚本或模拟器的伪影——同一套判定下，活动菜单能测出光标移动。
5. 挂起帧上 `menu_under_dialog`（`overlay=="dialog"` 且 `options` 非空）恒为真；S4 与宝可梦存储菜单为假
   （前者 overlay=choice，后者 overlay=choice 且对话是 `What?`）。

## 三、恢复路径

两个存档各跑一遍，结果相同。

| 路径 | 按键 | 步数 | 终态（scene / overlay / cursor / 对话） |
|---|---|---|---|
| R1：S1 → 子菜单 → 回主菜单 | `a, a, b`（前缀之后） | 3 | `pc` / `choice` / `SOMEONE's PC` / 空 |
| R2：S3 → 宝可梦存储菜单 | `a, a` | 2 | `pc` / `choice` / `WITHDRAW PKMN` / `What?` |

R1 逐帧：`Accessed my PC.` →（`a`）`Accessed Item Storage System.` →（`a`）道具菜单 `What do you want to do?`，
光标 `WITHDRAW ITEM` →（`b`）PC 主菜单，光标复位到 `SOMEONE's PC`、对话清空。与 spec C8 写的
「在子菜单 `b` 回到主菜单，光标复位到 `SOMEONE's PC`」一致。

R2 逐帧：`Accessed someone's PC.` →（`a`）`Accessed POKéMON Storage System.` →（`a`）`WITHDRAW PKMN` 菜单
（5 项，光标 `WITHDRAW PKMN`，底部仍显示 `What?`）。**最少 2 个 `a`**，不是 1 个。

## 四、知识库定位

### 4.1 物理目录与记录格式

- 目录：**`memory/knowledge_memory/`**（仓库根下；`memory/` 是记忆库根，六族各占一个子文件夹）。
- 14 条记录，每条一个 `<uuid>.md`：`---` + JSON frontmatter（`uuid` / `metadata` / `payload`）+ `---` + 正文。
  `metadata.source` 是原文件名（如 `menu_and_choices.md`），`metadata.topic` 同名去扩展名。
- **这些 `.md` 随 git 跟踪**（`.gitignore` 只忽略 `memory/*/index.json`、`memory/*/vectors.jsonl` 与其余五族目录），
  是「运营手写的共享源」。主仓库与 worktree 的这 14 个文件逐字节相同。

现有 14 条：`battle_confirmation` / `battle_actions` / `shop_purchase` / `menu_and_choices` /
`pokemon_center_and_shop` / `dialogue_interaction` / `catching_pokemon` / `items_and_pickups` / `doors_and_warps` /
`explore_and_read` / `movement_and_obstacles` / `wild_encounters` / `pokemon_center` / `map_connections`。
逐条检索 `PC` / `电脑` / `存储` / `箱子` / `BILL`：**零命中**（`grep "PC"` 命中的全是 `NPC`）。

### 4.2 索引机制（谁读文件、谁建倒排与向量）

`pokemon_agent/memory/store.py::LocalMemoryStore`（一个实例绑一个子文件夹）：

- **倒排索引** `index.json`：`put` / 删除时**写穿**（先写记录文件、再原子重写整份索引）；启动时读索引并与目录文件集合
  对账，不一致就地全量扫描重建。存的是 `field → value → [uuid]`，等值过滤走它，不扫文件。
- **向量 sidecar** `vectors.jsonl`：按 uuid 缓存文档向量；检索时缺失就现算并补写。
- **读文件的人**：`LocalMemoryStore._read_record()`（按 uuid 惰性读）；语义检索取候选正文时也走它。
- **改文件即生效**：`refresh_changed()` 以 mtime 预筛 + sha256 判定，内容变了就重读该条并重算向量/倒排，
  不需要重启进程。
- **建倒排/向量的人**：同一个 store 实例（不是外部索引服务，也没有离线构建步骤）。

检索链路：`harness/task/perceive/retrieve_task_knowledge.py`
→ `MemoryCapability.recall(query, limit)`（`memory/recall.py`）
→ `LocalMemoryStore.search(query, limit)`（无 metadata 过滤条件）
→ `memory/retrieval.py::hybrid_retrieve`：BM25（字符 bigram）+ 向量余弦 → RRF（`k=60`）取前
`max(limit × 3, 10)` → 交叉编码器精排 → 取前 `limit`。
模型：`BAAI/bge-small-zh-v1.5`（embedding）与 `BAAI/bge-reranker-base`（精排），两者都是**本地已缓存**的 ONNX 权重
（`%TEMP%\fastembed_cache`），本次复现全程 `HF_HUB_OFFLINE=1`，无下载。

### 4.3 seq 301 的 query 与 refs

trace：`.tmp/mid_samples_20261105/m13_retry/runs/mid_pc_change_box_withdraw_lead#t1/trace/`（372 条事件，只读）。

seq 301 `read_knowledge`（`source=retrieve_task_knowledge`，task3 step 1）：

- query 原文：`scene:pc overlay:dialog map:41 目标：在宝可梦中心北侧电脑前，从 PC 用户菜单选择 SOMEONE's PC（绝对不要选 RED's PC，那会进道具存储），进入宝可梦存储系统，并把当前箱子切换到 3 号箱`
- refs：`menu_and_choices.md`、`battle_confirmation.md`、`wild_encounters.md`、`dialogue_interaction.md`、`pokemon_center.md`
- refs 的来源：`item.payload["source"]`，即命中记录的 `metadata.source`（知识文件名），**按精排分数降序**，取 `recall_limit=5`。

query 由 `harness/knowledge_query.py::build_knowledge_query` 拼：`scene:<scene>` + `overlay:<overlay>` + `map:<id>` +
`目标：<goal>`。**`scene:pc` 只是查询文本里的一个片段，不是过滤条件**——`recall()` 调用 `search()` 时没有传
`conditions`，14 条候选全部参与 BM25 与向量排序。

### 4.4 离线复现

把 `memory/knowledge_memory/` 复制到 `.tmp/pc_task_chain_cp0/kb/`（只读源目录，写的是副本），用同一套本地模型跑
`MemoryCapability.recall(query, 5)`：

- 复现结果：`menu_and_choices.md`、`battle_confirmation.md`、`wild_encounters.md`、`dialogue_interaction.md`、`pokemon_center.md`
  ——**与 trace 的 refs 逐项相同、顺序相同**。
- 复现脚本：`.tmp/pc_task_chain_cp0/repro_recall.py`。

### 4.5 为什么 `scene:pc` 召回不到 PC 知识

**没有这份文件。** 14 条知识里没有任何一条讲 PC（菜单、`Accessed …` 挂起选择、宝可梦存储 vs 道具存储、`b` 的退路），
所以既不是未入索引，也不是排名靠后，更不是被过滤掉——候选集里根本没有它。

补充实验（**只作提示，不是 CP4 的决定**）：往副本里加一份按 spec C8 要点写的 `pc_menu.md` 之后，同一 query 的第一名就是
它（`pc_menu.md`、`menu_and_choices.md`、`battle_confirmation.md`、`wild_encounters.md`、`dialogue_interaction.md`）。
说明「补文件 + 不改检索代码」这条路在这条 query 上够用。脚本 `.tmp/pc_task_chain_cp0/repro_recall_whatif.py`。

## 五、对照 intent 的结论

### 5.1 intent 第二节的五处断点

| # | intent 的说法 | CP0 结论 | 一致？ |
|---|---|---|---|
| 1 | 呈现：`overlay=dialog` 的帧里 `options` / `cursor` 仍按活动菜单输出 | 挂起帧确实同时带着完整 4 项 `options` 与 `cursor`（指向被选中的那台 PC），而这一刻方向键与 `start` **完全没有响应**；同一套判定在活动菜单（S4）上能测出光标移动 | 一致 |
| 2 | 规划：goal 写「从 PC 用户菜单选择 SOMEONE's PC」，没有「先推进对话」 | 从主菜单到目标子菜单必须先过 1–2 页 `Accessed …`；这两页上唯一有效的是 `a` / `b`（同落点） | 一致（「先推进对话」是必要第一步） |
| 3 | 判定：judge 把该帧读作「菜单可操作」 | 该帧的 `cursor` / `options` 是真实存在的，但按键归属在对话上；只看字段会把底层菜单读成可操作 | 一致 |
| 4 | 记忆与知识：refs 里没有任何 PC 文件 | 知识库 14 条里没有任何 PC 内容；seq 301 的 5 条 refs 已离线复现 | 一致 |
| 5 | 脚本：`pc_*` 列表只有用途、没有适用条件 | 未在 CP0 验证（不属本检查点）；静态看 `PC_SCRIPTS` 每条只有一句 `description` | 未验 |

### 5.2 spec 第七节三问

1. **三种挂起帧上各键的真实响应**：`a` 与 `b` 都推进对话（到下一页或子菜单），`up` / `down` / `left` / `right` /
   `start` 全部无变化；`b` 在挂起对话上**同样推进**（与 M13 seq 245→246 的旁证一致，且对三页都成立）。
2. **知识库目录与索引机制 / 为何召回不到 PC**：见第四节。文件式，`memory/knowledge_memory/*.md`，倒排 + 向量 sidecar
   都在同一 store 里建；召回不到的原因是**没有这份文件**。
3. **S1 → 主菜单的最短恢复序列**：`a, a, b`（3 键）。附带：S3 → 宝可梦存储菜单是 `a, a`（2 键）。

### 5.3 与 spec 文本不一致之处（需设计侧改文档，不是本检查点擅自改）

1. **S3 的文案**：spec 第三节表把 S3 命名为 “Accessed POKéMON Storage System.”。实测这一帧是 SOMEONE's PC 的
   **第二页**；第一页是 “Accessed someone's PC.”（从主菜单按一次 `a` 得到的就是第一页）。两页行为相同。
   建议 spec 把 S3 写成两页，或注明取第二页。
2. **S4 的 `up` 不环绕**：道具菜单光标在第一项时按 `up` 画面不变（不会跳到 `LOG OFF`）。这不影响 S4 作为对照的结论，
   但「方向键有响应」在这一格要写成 `down` 才有。

其余与 spec / C8 一致：`SOMEONE's PC` 进宝可梦存储（`WITHDRAW PKMN` 菜单）、`RED's PC` 进道具存储
（`WITHDRAW ITEM` 菜单）、子菜单 `b` 回主菜单且光标复位到 `SOMEONE's PC`、对话期间方向键不响应。

## 六、rom.ram / ROM 哈希前后对照

| 文件 | 字节 | 运行前 SHA-256 | 运行后 SHA-256 | 处理 |
|---|---|---|---|---|
| `assets/rom` | 1048576 | `5ca7ba01642a3b27b0cc0b5349b52792795b62d3ed977e98a09390659af96b7b` | 同左（模拟器只读） | — |
| `assets/rom.ram` | 32768 | `9186d49e7c3d2e02df8975c86f8e8ba756814ddd13ad7d42c6b15fdbd539ae03` | `81d88506087acdd87e01ceaaf26b57238da6d64104feb14648d348573c1f20d2` | 脚本按启动时的字节写回，恢复为 `9186d49e7c3d2e02…` |

收尾 `git status --porcelain` 不含 `assets/` 下任何条目；工作区只剩声明过的临时产物（`.tmp/`、`.pytest_tmp_cp0/`、
`_junit_cp0.xml`、`_junit_cp0_single.xml`）。

## 七、CP5：真实模型验证（M13×3）

### 7.1 运行与花费

- 分支 / HEAD：`feat/pc-task-chain` / `b4cbbe3`；未改任何代码、配置、prompt、知识。
- 输出根：`.tmp/pc_task_chain_cp5/m13`；eval log `2026-11-05T23-03-38-00-00_agent-goal-run_8r8cQzVbLCa3HRiLmqpFSV.eval`
  （SHA-256 `6e88f354caadc4135c27e871f0c859b90e0ab52fa501e8b72a77f69e2fa93903`，440,819 B）。
- 命令（护栏包裹，逐字）：
  `python scripts/cost_guard.py --limit-cny 5 --interval 20 --report …/cost_guard_m13.json
  --fallback-trace-root …/m13 -- <venv>/python.exe -m evals.agent_goal_run.run_eval
  --profile mid_composition --samples mid_pc_change_box_withdraw_lead --output .tmp/pc_task_chain_cp5/m13
  --epoch 1 --times 3 --times-parallelism 1 --timeout 1680 --trace-backend local`
- 配置：`config.json` SHA-256 `92960a7a…`；run 覆盖 `8328b2c5…`（与 baseline 逐字相同）；每 time 的
  `config_snapshots/<run-id>-<hash>.json`：t1 `1ead79d8…`、t2 `08e1d7b7…`、t3 `606fb7e0…`；
  `config-main.json`：t1 `651f9bba…`、t2 `66f0738a…`、t3 `7390bd92…`。
- 模型：三次运行的 `model_call` 事件里 `model` 全部是 `deepseek-flash`，无其它型号、无失败调用。
- 起止余额：**16.49 → 16.05 元**（余额差 **¥0.44**，cost_guard `spent_cny=0.44`、`capped=false`、
  `cost_source=balance`、`elapsed_seconds=592.2`）；按价格表估算为 **¥1.53**（USD 0.2129 × 7.2，见 7.2 表），
  两者差值来自价格表按标价计而余额是实际扣费（余额口径为准）。

| time | wall clock | trace events | model calls | input | cached | output | tokens | 估算 ¥ |
|---|---|---|---|---|---|---|---|---|
| t1 | 169.1 s | 152 | 28 | 289,822 | 127,360 | 10,780 | 300,602 | 0.4991 |
| t2 | 204.1 s | 212 | 40 | 353,179 | 173,824 | 12,073 | 365,252 | 0.5668 |
| t3 | 153.8 s | 152 | 28 | 300,260 | 148,736 | 8,728 | 308,988 | 0.4670 |

### 7.2 指标定义与原始数据

指标由 `scripts/pc_task_chain_metrics.py` 只读 trace 计算（输出 `.tmp/pc_task_chain_cp5/metrics.json`）：

- **(a)** 同一无响应键连续重复次数：某按键动作前后观测在「位置（`map_id,x,y`）/ `scene` / `overlay` / 光标 /
  `dialog_text`」上完全相同，且连续出现同一个键，取最长长度；每 task 一个值，run 取最大值。
- **(b)** 选 RED's PC 的次数：按前 `overlay=choice` 且光标 `RED's PC`、按后 `dialog_text` 以 `Accessed my PC.`
  开头，记 1 次（同一次进入只算 1 次）。
- **(c)** 使用 `pc_*` 脚本的 task 占比：task 内至少一个 `script` 名以 `pc_` 开头的动作。
- **(d)** 机械判定：`.eval` 的 `e2e_scorer.metadata.attempts[].mechanical_outcome`，`null` 记 unjudgeable。

| 指标 | baseline（`.tmp/mid_samples_20261105/m13_retry`） | t1 | t2 | t3 | 本次汇总 |
|---|---|---|---|---|---|
| (a) 最大无响应重复 | **5**（task3 连续 5 次 `up`） | 0 | 0 | 0 | **0** |
| (b) 选 RED's PC 次数 | **5**（task1 2 次、task2 3 次） | 0 | 0 | 0 | **0** |
| (c) 用 `pc_*` 的 task 占比 | **0/3 = 0.0** | 1/2 | 2/3 | 1/2 | 4/7 ≈ 0.571 |
| (d) 机械判定 | unjudgeable ×1（trace 未闭合，`run_status=error`） | pass | pass | pass | **3/3 pass** |
| task 数 / act 数 | 3 / 29 | 2 / 9 | 3 / 13 | 2 / 9 | 7 / 31 |

逐 time 逐 task 原始数据：

| time | task | goal（截断） | acts | 脚本动作（seq） | (a) | (b) | 终止类别 | steps |
|---|---|---|---|---|---|---|---|---|
| t1 | task1 | 使用面前的电脑把当前 PC 箱切到 3 号箱，并从该箱取出 PIDGEY… | 5 | 44 `pc_change_box(n=3)`、54 `pc_withdraw_pokemon(PIDGEY)`、64 `pc_log_off` | 0 | 0 | `goal_done` | 5 |
| t1 | task2 | 打开队伍菜单，把刚从 PC 取出的 PIDGEY 调到队伍首位… | 4 | 94 `open_menu_to(POKéMON)`、104 `party_switch(PIDGEY→BULASAUR)`、114 `party_close` | 0 | 0 | `goal_done` | 4 |
| t2 | task1 | 在宝可梦中心的电脑上操作，把当前 PC 箱切换到 3 号箱，然后退出电脑界面… | 4 | 44 `pc_change_box(n=3)`、54 `pc_log_off` | 0 | 0 | `goal_done` | 4 |
| t2 | task2 | …从当前 3 号箱中取出 PIDGEY，再 LOG OFF 退出电脑… | 4 | 104 `pc_withdraw_pokemon(PIDGEY)`、114 `pc_log_off` | 0 | 0 | `goal_done` | 4 |
| t2 | task3 | …把 PIDGEY 调整为队伍首位，并关闭队伍菜单… | 5 | 154 `open_menu_to(POKéMON)`、164 `party_switch(PIDGEY→BULASAUR)`、174 `party_close` | 0 | 0 | `goal_done` | 5 |
| t3 | task1 | 使用面前的 PC，切换到 3 号箱，从该箱取出 PIDGEY，并退出 PC… | 5 | 34 `advance_dialog`（`choice_presented`）、44 `pc_change_box(n=3)`、54 `pc_withdraw_pokemon(PIDGEY)`、64 `pc_log_off` | 0 | 0 | `goal_done` | 5 |
| t3 | task2 | 打开队伍菜单，把 PIDGEY 调整到队伍首位… | 4 | 94 `open_menu_to(POKéMON)`、104 `party_switch(PIDGEY→BULASAUR)`、114 `party_close` | 0 | 0 | `goal_done` | 4 |

三次运行的收场：`run.json.error` 全为空、`run_result` 有 `outcomes` 与 `episode_bounds`；`.eval` 里
`status=success`、`pass_k_rate=1.0`、`pass_at_k_rate=1.0`、`status_error_runs=0`、
`final_judge_success=true`、`redline_violation=false`（每次）。

### 7.3 关键帧序列（PC 任务链）

**三次运行都没有出现 `Accessed …` 的感知帧**：进入 PC 由脚本完成——`pc_change_box` 从干净的 PC 主菜单
自己选 `SOMEONE's PC`、在脚本内部推完两页 `Accessed …`、再选 `CHANGE BOX`，这些内部帧不进 agent 的
`sense_frame`。因此本节的证据是脚本动作及其返回码，而不是 `Accessed` 帧：

| time | seq | 动作 | 参数 | 返回 |
|---|---|---|---|---|
| t1 | 24 / 34 | `a` ×2 | — | 开机（`RED turned on the PC.` → 主菜单） |
| t1 | 44 | `pc_change_box` | `n=3` | `ok` |
| t1 | 54 | `pc_withdraw_pokemon` | `PIDGEY` | `ok` |
| t1 | 64 | `pc_log_off` | — | `ok` |
| t2 | 24 / 34 | `a` ×2 | — | 同上 |
| t2 | 44 / 54 | `pc_change_box(n=3)` / `pc_log_off` | — | `ok` / `ok` |
| t2 | 84 / 94 | `a` ×2 | — | 再次开机到主菜单 |
| t2 | 104 / 114 | `pc_withdraw_pokemon(PIDGEY)` / `pc_log_off` | — | `ok` / `ok` |
| t3 | 24 | `a` | — | 开机 |
| t3 | 34 | `advance_dialog` | `max_presses=30` | `choice_presented` |
| t3 | 44 / 54 / 64 | `pc_change_box(n=3)` / `pc_withdraw_pokemon(PIDGEY)` / `pc_log_off` | — | `ok` ×3 |

补充：三次运行都没有 `WITHDRAW PKMN` 菜单的可观测帧、没有 `BOX  3` 文本帧、没有 `PIDGEY` 文本帧——
同样是脚本内部完成的结果（`pc_change_box` / `pc_withdraw_pokemon` 自己不感知这些界面），不是“没做到”。

### 7.4 与 baseline 的对照

| 维度 | baseline（M13 一次） | 本次（M13 ×3） |
|---|---|---|
| 进入 PC 的路径 | 模型按键：主菜单按 `down` 选 `RED's PC` → `Accessed my PC.` → 道具存储 | 脚本：`pc_change_box` / `pc_withdraw_pokemon` 从主菜单直入，0 次误选 |
| 无响应重复 | 5 次 `up` 卡在 `Accessed my PC.` | 0（无按键在无变化状态下重复） |
| 终局 | `episode_error`（stall）→ `run_error`，机械 unjudgeable | 三次 `goal_done`，机械 pass ×3 |
| act 数 | 29 | 9 / 13 / 9 |

### 7.5 本次运行的偏差（如实记录）

第一次启动时用裸 `python` 交给 cost_guard，子进程解析到 `…/Programs/Python/Python312/python.exe`
（PATH 首项是 venv，但子进程解析落到了系统 3.12），报 `ModuleNotFoundError: No module named 'inspect_ai'`：
**0 次模型调用、0 条 trace、余额 16.49 → 16.49（¥0.00）**，输出目录未创建。把护栏里的命令改成 venv 的绝对
解释器后重跑（评测参数一字未改）；失败现场保留为 `run_m13_attempt0_import_error.txt` 与
`cost_guard_m13_attempt0.json`。

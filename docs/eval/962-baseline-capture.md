# 962 —— 短期/长期基线重跑与 Golden 采集规格

> 状态：只读审计规格；不启动评测、模型、模拟器或外部服务。本文件描述基线
> `5b186163937015b9bc03996df43e066b5decfd02` 上已存在的采集能力与缺口，供 1002、1003、1004
> 派工时直接引用。文中的后续文件清单是建议范围，不是本次授权。

## 一、审计结论与版本边界

本次静态核对确认：当前评测入口能为每个样本重复运行独立 worker；本地 trace 能记录图内业务事件、逐次模型请求/响应、世界帧与部分记忆读写结果；每次 run 会落配置快照和 prompt 版本清单。数据集状态文件的静态 SHA-256 与样本声明相符。

现行采集**不能**完整回放每个图节点实际收到的状态、节点状态增量，或每次 MCP 调用的原始请求/响应。`tests/_harness_fixtures/node_io.py` 是测试侧的 trace 账本核对器，不是生产节点 I/O 采集器；它也明确区分“节点留了哪些产物账”和“节点实际读到了哪些状态值”。因此本基线可以支持结果、模型调用和部分世界/记忆证据的离线复核，不能声称具备完整逐节点 I/O 录制。

**执行裁决**：现有事件级 trace 不足以支撑完整 Golden。任何付费基线重跑前，必须先有显式启用、默认关闭的评测采集，并通过 Fake E2E 对比验收。优先使用独立私有 sidecar 和脱敏索引，保持默认 trace 与线上行为不变；只有 sidecar 确实无法满足复核需要时，才另行评审产品 trace schema。本轮只定规格；采集实现与预检交给 1006，1002/1003 在 1006 验收通过前阻塞。原有“不恢复运行中 checkpoint、不做图内恢复”的决定不变。

| 分类 | 当前结论 |
|---|---|
| 已有可采 | 数据集版本、样本与起点 `.state` 哈希；生效配置快照；活动 prompt task/fragment 的版本和源 hash；每次模型调用的模型名、prompt、图片、原始回答、token 与起止时间；按 trace 记录的节点产物、RAM/场景帧、动作、规划/判定结果、部分记忆检索/写入内容；run 结果与机械评分。 |
| 缺采集 | 每个节点完整输入 `State`、精确输出增量及异常时的节点输入/输出对；每次 world/Memlab MCP 请求的原始参数、原始响应、调用级相关 ID 与耗时；成功起点预检的实际 RAM/观测读数；Memlab 服务端日志与逐调用审计记录。 |
| 需要定案 | 是否增加类型化 node I/O / tool I/O trace。trace 落点和 schema 按项目执行规则需经多轮确认；本文件只给技术选项和验收，不替用户定案。 |

## 二、两张现行流程图

```plantuml
@startuml
start
:run_entry 建初值并 reset 世界一次;
:run.begin / run_start;
repeat
  :run.perceive\n吸收上一局 → sense → 首圈三路装载;
  :run.review_and_judge;
  if (done?) then (yes)
    :summarize_run;
    :store_run_memory;
    :run_done / run_end;
    break
  else (no)
    :plan_run;
    if (需要派发?) then (yes)
      :run.act → episode 子图;
      :episode perceive → review → plan_episode → act;
      :act → task 子图;
      :task perceive → review → plan_task → act;
      :act → perceive，task_done 收尾;
      :episode_done 收尾;
    else (no)
      :回 run.review_and_judge;
    endif
  endif
repeat while (run 未完成?) is (yes)
stop
@enduml
```

```plantuml
@startuml
actor "1002/1003/1004 执行入口" as Eval
artifact "config.json + profile" as Config
artifact "samples.jsonl + .state" as Dataset
component "eval solver / worker" as Solver
component "run / episode / task 图" as Graphs
component "WorldMcpTool" as WorldTool
component "MemlabTool" as MemoryTool
component "BrainTool / PromptGateway" as BrainTool
component "TraceTool" as TraceTool
database "LocalTrace\n每事件一 JSON 文件" as Trace
artifact "config snapshot" as Snapshot
component "RunStream / node_trace / scorer" as Reader
artifact "离线复核与 Golden 候选" as Golden

Eval --> Config : profile + epoch + output
Eval --> Dataset : loader 校验样本与起点 hash
Config --> Solver
Dataset --> Solver
Solver --> Graphs : RunState / EpisodeInput / TaskInput
Graphs --> WorldTool : perceive / action space / execute
Graphs --> MemoryTool : recall / ingest / note
Graphs --> BrainTool : 类型化素材 → prompt → 每次模型调用
Graphs --> TraceTool : 节点产物账
BrainTool --> TraceTool : 每次尝试的 prompt、response、token
WorldTool --> TraceTool : 仅由图层记录的帧/动作投影
MemoryTool --> TraceTool : 仅由图层记录的检索/写入投影
TraceTool --> Trace
Solver --> Snapshot : build_real 写入每个 run 的配置快照
Trace --> Reader
Snapshot --> Reader
Dataset --> Reader
Reader --> Golden : 可离线核对的字段 / 候选
@enduml
```

## 三、基线、profile、采样范围与静态哈希

### 3.1 固定 profile 与实际样本数

根目录 `config.json` 是本基线唯一 eval profile 配置。`default_profile` 是 `short`；`long` 必须显式选择。两个 profile 的 `samples` 均为空列表，`split=val`，评测入口将空 sample 列表解释为不按 ID 再过滤，因此选择该版本全部 val 样本。

| profile | 版本 / val 样本 | 每样本 times | times 并发 | epoch 数 | 每 epoch 独立 run 数 | 全 profile run 数 |
|---|---|---:|---:|---:|---:|---:|
| short | `v20261101_short_frozen_v2` / 19 | 3 | 3 | 3 | 57 | 171 |
| long | `v20261028_long` / 1 | 3 | 3 | 3 | 3 | 9 |

短期 spec D1 是较早的 `v20261028_short_frozen` 20 条版；当前 profile 已改指向
`v20261101_short_frozen_v2`。该版本 revision 明确记录从父版本移除
`knowledge_shop_interaction`，当前是 19 条。重跑时以当前 profile 与当前版本为基线，不把旧 spec 版本替换进运行参数。

| 配置项 | short | long |
|---|---:|---:|
| `budget.wall_clock_s` / worker timeout | 360 秒 | 17,520 秒 |
| `budget.max_episodes` | 12 | 12 |
| `budget.max_total_actions`（profile 原值） | 1,728 | 1,728 |
| `budget.episode_max_tasks` | 12 | 12 |
| `budget.task_max_steps` | 12 | 12 |
| 样本级 `max_total_actions` 生效值 | 1,728 | `sample.max_steps` = 720 |
| `trace_backend` | local | local |
| `ignore_initial_memory` / `export_memory_dir` | false / null | false / null |
| 四条模型链路 | `deepseek-flash` | `deepseek-flash` |
| thinking（text / judge / summary / plan） | false / true / true / true | false / false / false / true |

长期 profile 的 action 上限不是 1,728：`derive_sample_budget()` 对 `tier=long` 使用样本的
`max_steps=720`。profile 没有货币或 token 花费上限；本检查点预算为 ¥0，所以没有执行任何模型请求。后续真实重跑必须由对应派工另给模型授权与花费上限。

profile 中虽有 `evaluation_models.result_grader`，当前 `run_eval.py` 入口不传
`grader_model`，`task_setup` 因而默认关闭独立结果评分员。以上 171/9 是主 agent worker 数，不包含额外 grader 调用。

`export_memory_dir` 虽在 profile 中有配置位，但 `agent_goal_run` 的 `_service_options()` 不接收或传递该值；当前 solver 路径无法仅靠 profile 启用 memory 导出。通用 `memlab_instance()` 有导出能力，不等于本评测入口已接线。若后续 Golden 需要导出动态记忆，需在单独授权的产品改动中贯通配置并验证落盘路径。

### 3.2 样本、起点与知识隔离

只读读取并逐个比较了当前 val 样本的 `start.source_sha256` 与其实际 `.state` 文件：short 19/19 匹配，long 1/1 匹配，无差异。此处是文件级静态核验，不代表启动模拟器后的 RAM/场景预检通过。

- short 的两个运行时预检样本是 `knowledge_shop_cancel_purchase` 和
  `knowledge_pokemon_center_heal`，由 `PREFLIGHT_CHECK_IDS` 触发；其余 17 个 short 样本只经数据集 loader 的起点文件与 hash 校验。
- long 的 `long_leave_pallet_town` 触发运行时预检，目标起点为地图 38、行走场景、队伍/背包为空、钱 3000。固定存档 hash 与 revision 中冷启动读数已静态核对；当前实际 RAM 读数没有产生，因为不启动模拟器。
- `run_one()` 对上述预检样本先 `game.reset()` + `perceive_task()` + `validate_start()`；随后 `harness.run()` 会再 reset 一次作为正式 run 起点。成功预检的读数没有写入 `run.json` 或 trace；仅失败时 `run.json.invalid` 留下原因。
- 19 个 short 样本没有 `initial_memory`，long 样本也没有 `initial_memory`。因此虽然 profile 的 `ignore_initial_memory=false`，当前运行仍是空动态记忆起步；长期 seed 不是现行 profile 的一部分。
- long 样本带 `knowledge_exclude_topics=["map_connections"]`。该 topic 在
  `memory/knowledge_memory/fbd62c6a37cc5d7c819798f0f1597156.md` 存在；eval adapter 将过滤集合送入 Memlab 实例，实例复制知识原子时按 topic 排除，检索响应再按 topic 过滤一次。
- `docs/checkpoint_removal/spec.md` D1/D2 与代码一致：移除了图内 checkpoint 恢复；每个 run 仍按 `.state` 启动，episode/task 不自行 reset，episode 之间延续同一 run 的世界状态。

| 固定输入 | SHA-256 |
|---|---|
| `config.json` | `30d7bb010cf492d0cfea9cb5431c34c68c8c2fd835e4ed49feba0e1c25159f65` |
| `pokemon_agent/prompt/registry.json` | `f6d79c1c02b44efeef2ac1a0f7ca363d524f4552fb81a21b91dcc4615b06b124` |
| short `samples.jsonl` | `7639acb663b75fb50578d945be1f3f264c9bd15afe142afac4dfa586ad0d1915` |
| short `revision.json` | `c86dee6e40009d1cb28e37fce5b7338f17aed9b8690aaffcf98e457d616f5949` |
| long `samples.jsonl` | `81f9b8b0e65613a77f57cb91e7d372ba7a7cd39e668b324fb08623adb7f9f845` |
| long `revision.json` | `8ec8c2116ed2df124c1bc3f62d08a8b1f06d9b6ec23ffadbc0c71f6f08a351e6` |
| long `states/new_game_bedroom.state` | `95b2cabd5b83d7d6922f4504f6602bd4d121de146b34c1a59db13c8a8a977158` |

`revision.json` 的 `output_files` 是短期整版 `.state` 集合的哈希索引；以上逐样本核对没有修改数据集，也没有调用 loader 或启动世界服务。

### 3.3 运行入口与覆盖规则

入口为 `python -m evals.agent_goal_run.run_eval`。`--output` 和 `--epoch` 必填；一次命令跑一个 epoch，epoch 取 1–3。建议后续每个 epoch 使用独立目录：

```text
eval_results/baseline_capture_962/short/epoch-1/
eval_results/baseline_capture_962/short/epoch-2/
eval_results/baseline_capture_962/short/epoch-3/
eval_results/baseline_capture_962/long/epoch-1/
eval_results/baseline_capture_962/long/epoch-2/
eval_results/baseline_capture_962/long/epoch-3/
```

示例参数形状（**本次未执行**）：`--profile short|long --version <profile version> --split val --epoch <1..3> --output <上表目录>`。不传 `--samples` 才会复现 profile 的全 val 范围。`--times`、`--times-parallelism`、`--timeout`、`--trace-backend` 默认读 profile；记录基线时保留 `3 / 3 / 360|17520 / local`。

`run_one()` 的样本覆盖规则：long 不覆盖冻结规划开关，传空目标表，由 run planner 建目标；short 打开 `eval_freeze_run_plan` 与
`eval_freeze_episode_plan`，并使用样本冻结目标/task 表。根配置中的两个冻结开关原值均为 false；short 的有效值来自样本 overlay，long 仍为 false。每个 worker 的 run id 为
`eval-<sample_id>#t<time_index>`，trace branch 固定 `main`；epoch 区分由不同输出目录承担。

使用项目 venv 的 `python.exe`，并在调用前验证导入路径确实指向该 worktree。本基线 worktree 没有 `.venv`/`venv`；主工作目录存在 `.venv`，但尚未核实该解释器导入路径，因此本次没有运行 Python。后续临时目录应显式指到 D 盘输出树；当前 `eval_services()` 默认用系统 temp 并把 world 日志复制到 `eval_results/eval_runs/<timestamp>/`，Memlab 实例目录退出时删除。为满足派工的临时产物边界，运行前需将 `TEMP`/`TMP` 指到本任务 D 盘输出树，并将 `eval_results/eval_runs/**` 纳入对应允许清单；不要复用已有 `MCP_WORLD_SERVER_URL`。

### 3.4 运行产物、哈希与隐私

每个 epoch 输出根下的 `baseline_context.json` 记录模型标签、thinking、样本 IDs、times、并发、epoch、timeout、样本预算、trace backend、prompt registry 路径和 `run_config_sha256`；每个 worker 另写 `run_config.json`、`runs/<sample_id>#t<n>/config-main.json`、`config-worker.json`、`run.json`、`run_result.json`、`trace/*.json` 和 `config_snapshots/<run_id>-<sha8>.json`。实际是否有运行产物为“未生成”，因为本任务未执行评测。

后续每个输出根建议另写 `artifact_manifest.json`：按相对路径排序，记录所有静态配置、数据集、revision、起点状态、worker 配置、结果、trace、snapshot 文件的 SHA-256；另记录 baseline HEAD、profile/version/split、sample/time/epoch 与 run_id 映射。snapshot 的 `sha256` 覆盖合并配置和完整活动 prompt task/fragment 的 `{version,hash}` 清单；逐个模型调用以 snapshot 中 task/fragment 身份核对。

完整模型调用 trace 会包含实际 prompt 文本、图片 data URI、原始模型输出/推理字段和 token 数；`sense_frame` 也可能包含 base64 帧。它们用于本地离线复核，整个原始 `eval_results/baseline_capture_962/**` 都按私有产物保管，不提交或上传。提交/交接的安全 manifest 只含版本、哈希、样本/run 映射、统计与脱敏错误类型，不含 prompt、图片、凭据、服务 token、完整服务 URL 或本机私有路径。`NodeCase` 的规范要求 prompt.text 与 images；这类完整 case 只能先留在私有本地候选目录，未审查隐私前不得提交。

## 四、run / episode / task 的状态与请求顺序

下表中的“状态写入”由当前 State 模型与节点实现推得，是代码契约；trace 没有记录整份节点输入及返回 patch，因此不是某次运行的实测输入/增量。框内顺序是当前代码中的调用顺序。相邻层通过 `EpisodeInput/Output`、`TaskInput/Output` 传值；状态不跨图共享。

每个图节点拿到的是该层完整的 Pydantic state，不是筛过的字段子集。当前顶层状态字段如下，节点输入的逐步值与返回增量都没有被 trace 记录；表格列出可从实现还原的主要字段变化和调用，不能替代未来的 typed node-I/O 账。

| 状态载体 | 完整顶层字段（`done` / `success` 是只读派生属性，不落盘） | 嵌套上下文字段 |
|---|---|---|
| `RunState` | `execution_order`, `latest_planning`, `judge_trigger`, `planning_rounds_used`, `run_id`, `campaign_id`, `run_goal`, `goals`, `step`, `fail_streak`, `total_acts`, `actions_used`, `remaining_s`, `observation`, `ram`, `plan_ctx`, `episode_input`, `pending_episode`, `episode_outputs`, `termination`, `judge_reason`, `run_memory_write_attempted`, `run_memory`, `last_judge` | `PlanContext`: `working_set`, `background`, `knowledge`, `knowledge_loaded`, `background_loaded`, `working_loaded` |
| `EpisodeRunState` | `execution_order`, `latest_planning`, `judge_trigger`, `campaign_id`, `run_id`, `run_goal`, `episode_id`, `goal`, `step`, `total_acts`, `decompositions_used`, `actions_budget`, `remaining_s`, `fail_streak`, `ep_ctx`, `pending_task`, `task_outputs`, `tasks`, `termination`, `judge_reason`, `last_judge`, `reason`, `memory`, `output` | `EpisodeContext`: `observation`, `ram`, `working_set`, `background`, `knowledge`, `knowledge_loaded`, `background_loaded`, `working_loaded` |
| `TaskState` | `campaign_id`, `run_id`, `episode_id`, `goal`, `task_id`, `total_acts`, `actions_budget`, `remaining_s`, `knowledge`, `step`, `task_ctx`, `after_observation`, `after_ram`, `stall_key`, `stall_count`, `action`, `last_report`, `last_outcome`, `last_observations`, `termination`, `judge_reason`, `last_judge`, `reason`, `memory`, `output` | `TaskContext`: `observation`, `ram`, `action_space`, `working_set`, `background`, `background_loaded`, `knowledge`, `knowledge_loaded`, `working_loaded` |

### 4.1 Run 图

| 顺序/节点 | 代码可见的输入 → 状态写入 | 外部调用与现有事件 |
|---|---|---|
| 图外 `run_entry.run_run` | run_id、run_goal、初始目标表、样本 ID、冻结子目标表 → 建 `RunState`，加载 `.state` 并 reset 一次 | world `reset(state_base64)`；开图前无专门 trace 记录。异常写 `run_error`。 |
| `begin` | 初始 `RunState` → 空增量 | `run_start`。 |
| `perceive` | 上圈 `pending_episode` → `episode_outputs`、`total_acts`、`actions_used`、失败连击更新并清 pending；取 `observation/ram`；首圈填 `plan_ctx` 的 working set/background/knowledge | 顺序：吸收 episode → world `perceive_task` → 读 run working set → 读 run background → 知识检索。事件含 `sense_frame`、`read_*` 与部分选择/扩展账。三路装载由 loaded 位控制，只在首圈做。 |
| `review_and_judge` | 最新局结果、目标表、当前帧、planning/context → 结算 goals，写 termination/judge_reason/last_judge/trigger | 有上一局时 `settle_goal`；条件满足时调用 run judge，落逐次 `judge_call`、`judge_verdict`。首圈无上一局时只做机械判断。 |
| `plan_run` | run_goal、目标表、所有 episode 结果、background/knowledge/last_judge、预算 → latest planning、goals、execution_order、planning_rounds_used | run planner 模型调用与 `plan_verdict`。 |
| `act` | 第一条待执行 goal → `EpisodeInput`、step+1、pending episode result | 派发 episode 子图；世界不重置，沿用本 run 状态。异常在本格翻译/结算并记录。 |
| `summarize_run` / `store_run_memory` | 全局终态与 episode 结果 → `run_memory`、write-attempted | run summary 模型调用/回退；Memlab `units_note`；`write_run_memory` 或 fallback 账。 |
| `run_done` | 终态与汇总 → `RunResult` | `run_end`；执行图异常则图外 `run_error`。 |

### 4.2 Episode 图

| 顺序/节点 | 代码可见的输入 → 状态写入 | 外部调用与现有事件 |
|---|---|---|
| 图外 `begin_episode` | `EpisodeInput` → 初始 `EpisodeRunState`；short 冻结开关打开时装入固定 task 表，否则空表 | `episode_start`；不 reset、不取帧。 |
| `perceive` | 上圈 `pending_task` → task_outputs、累计键数、失败连击、working_set；取当前帧；首圈加载其他 task memory、episode background、knowledge | 顺序：吸收 task → world `perceive_task` → 读 episode working set → 读同 run 的其他 episode background → Memlab knowledge search → merge。落 sense/retrieval 账。 |
| `review_and_judge` | task 结果、目标表、ep_ctx → 结算 task、termination/judge_reason/last_judge | `settle_task`；首圈不问模型，之后按条件 episode judge；对应 `judge_call/verdict`。 |
| `plan_episode` | 本局目标、tasks、task memory、knowledge、上次 verdict → 新任务表/latest planning/decomposition count | long 自由拆解时调用 decomposer，落 `decompose_call/verdict`；short 冻结时不调用 decomposer。 |
| `act` | 第一条 PENDING task → TaskInput、step+1、pending task result | 派发 task 子图；task 异常在 episode act 处结算/记账。 |
| `episode_done` | 本局终态与 task_outputs → reason、EpisodeMemory、EpisodeOutput | episode summarize、Memlab `units_note`；异常/无材料/重试耗尽按代码路径写 fallback 与 `episode_end`。 |

### 4.3 Task 图

| 顺序/节点 | 代码可见的输入 → 状态写入 | 外部调用与现有事件 |
|---|---|---|
| 图外 `begin_task` | `TaskInput` → 初始 `TaskState`、press count 归零 | `task_start`；不 reset、不取帧。 |
| `perceive` | 当前 world + 上圈 action/report → 当前帧/RAM、stall、ActMemory、工作集、background/knowledge、action space；消费后清 action | **固定顺序**：sense → detect stall → 写上一键 act memory → close step → 读 act working set → 读 task background → task knowledge search → get action space。world 调用和 Memlab 调用都在此链。 |
| `review_and_judge` | task goal、全部动作、RAM/观测、stall/budget、背景/knowledge → termination/judge_reason/last_judge | 机械停机不调模型；step>0 才问 task judge，写 `judge_call/verdict`。 |
| `plan_task` | 当前帧、受限动作空间、ActMemory、父层 knowledge/background → 一个 action | 每键调用 chooser；实际 prompt/request 和解析结果分别进 `choose_call` / `choose_verdict`。 |
| `act` | 一个 key 或 script → `last_report/outcome/observations`，step+1 | world `execute`；一键或脚本终态报告写 `act_call`。按键后的帧与 ActMemory 留到下一圈 perceive。 |
| `task_done` | task 终态与 ActMemory → reason、TaskMemory、TaskOutput | task summary、Memlab 写 note；fallback / `task_end`。预期内异常由 task entry 试摘要或机械 fallback，再写 `task_error`。 |

### 4.4 跨层请求顺序与身份键

- 三张图的拓扑来自 `run_graph.py`、`episode_graph.py`、`task_graph.py`；perceive 内部小步骤以上表列出的 `_UNITS` 顺序执行。
- 每次 eval 的独立 worker 目录是 `runs/<sample_id>#t<time_index>`；run id 为
  `eval-<sample_id>#t<time_index>`，`branch=main`。同一个 run 内按
  `meta.episode_id/task_id/step` 定位上下层；episode/task ID 对动态规划结果按 trace 中的实际 ID 建映射。
- 当前模型重试链每次尝试各落一条 model-call 事件；顺序由 `(ended_at, seq)` 与落盘位置给出，无 `attempt` 字段。短期/长期的三个 times 并行，各自有独立 world、Memlab、trace 根；不要跨 time 合并为一个全序。
- 图节点活动账可以核拓扑与顺序，但 trace event `content` 是输出投影，不等于 node 输入。MCP request/response 的发生顺序只能从相邻高层事件部分推断；除模型调用外没有每个外部调用的独立 start/end 与相关 ID。

## 五、现行 trace 可采字段与缺项

### 5.1 Trace 与 prompt 记录

当前 `config.json` 两个目标 profile 都选 `trace_backend=local`。`TraceTool.build()` 每次只选一个后端（local 或 Langfuse），代码里没有 trace multiplexer。local 事件一文件平铺，当前事件契约为
`{uuid, seq, kind, type, started_at, ended_at, meta, content}`；按 `(ended_at,seq)` 排序，按 meta 等值过滤。

现有 `content` 里可用的字段：

| 证据 | 可读字段 | 覆盖边界 |
|---|---|---|
| 图节点与结算 | `kind/type/meta.source/episode_id/task_id/step`、run/episode/task start/end、settle、termination | 能核对有记录的节点活动、目标/任务结算、部分账序；不是完整图 state。 |
| 模型调用 | provider、model、`prompt_task/version/hash`、完整实际 prompt、图片、raw、tokens、thinking、warnings、起止时间、具名 error | 每个尝试可单独离线核对。重试调用的 `prompt_hash` 指向 `output_retry` task 模板，不是拼接后全文 hash；对账必须比 snapshot task/fragment 清单并另对实际 prompt 文本。 |
| World | `sense_frame`: facts/done/place/scene/takeover/frame/RAM；`get_action_space.names`；`act_call`: key 或 script/args/ok/code/data/observations | key 动作只记 key，下一条感知给结果；reset/use_start_state 与底层 MCP 原始 body 未落在 trace。 |
| Memlab / memory | query/refs、检索选择/扩展统计、记忆写入正文、write_errors/memory_gap、summary fallback | 不是完整 MCP JSON 请求/响应；普通读账省略正文；Memlab 临时服务日志与数据库在退出时清理。 |
| 错误/降级 | `call_failed`、`call_exhausted`、`summary_parse_error`、warning、run/episode/task error、summary fallback | 能读到很多 harness 已翻译的错误；worker timeout 会在 `run.json` 标 invalid，服务启动/传输的部分错误不能保证有对应 trace event。 |

`RunStream.read_trace_events()` 和 `evals/common/node_trace.read_run_trace()` 可读取 local trace；后者按 `(ended_at,seq)` 排并可把 choose/judge call 与 verdict/action 配对。`tests/_harness_fixtures/node_io.py` 中的词表、flow、payload 检查只验证送入 fixture 的事件；该 fixture 明确声明不能证明节点读到的 state 值。

### 5.2 960 Prompt 版本契约交叉核对

本基线 HEAD 是 `Merge refs/heads/codex/prompt-management-960`，并已包含
`docs/prompt_module/spec.md` 的 2026-11-28 现行维护契约；960 不是未完成的交叉依赖。

- 配置只选 registry；活动版本由 registry 唯一决定。默认 `config.json` 指向
  `pokemon_agent/prompt/registry.json`。
- `build_real()` 在每个 run 写 snapshot：生效 config、sources、run id、snapshot sha256，以及全部活动 task/fragment 的 `{version,hash}`。
- 每条 `ModelCall.payload` 带 `prompt_task`、`prompt_version`、`prompt_hash` 和完整实际 prompt；图片与原始 response 也随 trace 留存。
- 每个调用的 task/hash 必须对账 snapshot 中对应活动项；fragment 要另对 snapshot fragment 项，因为 task hash 不覆盖 compose 依赖。`output_retry` 的实际组合 prompt 以 `payload.prompt` 为准。
- `prompt_hash` 是 prompt 版本源文件 hash，不是完整渲染 prompt 的 hash；不同样本/状态下的完整渲染文本不能要求相等。

### 5.3 完整节点 I/O 与原始 tool I/O 的技术选项

| 选项 | 能回答什么 | 限制 |
|---|---|---|
| A. 只用现行 trace 离线重建 | 结果、观测帧、已落账的动作/模型调用、节点活动次序、部分记忆证据 | 不可恢复完整 node 输入/patch；不可证明未落账的静默节点读值；MCP 原始请求/响应和其独立耗时缺失。只能称“事件级复核”。 |
| B. 独立私有 node-I/O sidecar（优先） | 显式 opt-in、默认关闭；每个节点记录层、节点名、调用关联 ID、完整类型化输入 State、返回 delta 或具名异常；离线按 delta 折叠并与后续节点输入核对 | 保持默认 trace 与线上行为不变；完整状态可能含原始媒体、模型文本和记忆，只落本机私有目录。CI 只准使用获批的脱敏 fixture 或合成 fixture。 |
| C. 独立私有 tool-I/O sidecar（与 B 配套） | 每次 World/Memlab 调用记录 typed operation/request/response、开始/结束时间、关联 ID、错误码；可核 reset、perceive、action space、execute、recall、ingest、units_note 的请求顺序 | 默认关闭；原始请求/响应只落本机私有目录，脱敏索引只保留复核所需字段。不得记录凭据或完整 Authorization header。 |
| D. 产品 trace schema | 若 B+C sidecar 经验证无法提供必需证据，再评估是否新增产品 trace schema、kind、渲染/解析与图包装 | 必须独立评审采集落点、字段、默认开关、脱敏与保留策略；本轮不定案、不改产品代码。 |

建议 1006 优先实现 B+C 的 sidecar 规格，而非复制每次全量 RAM 帧：node 账记录“完整 Pydantic state 输入 + 返回 delta/具名异常”，tool 账记录“operation + 脱敏 typed req/resp + 时间 + correlation_id”；原始节点状态、媒体与模型文本只留本机，CI 只用获批的脱敏或合成 fixture。脱敏索引不含原始 prompt、图片或模型文本。执行图子节点与 perceive 内部检索单元是否分别记账，应在实现前按验收所需范围定清楚。若需要产品 trace 变更，另行评审，不作为 sidecar 的隐式范围。

**Fake E2E 验收门槛**：用固定合成 State、Fake World、Fake Memlab 与 Fake LLM 跑完整 run/episode/task 流程；从 sidecar 重建每个节点输入与 delta，并重建外部请求/响应顺序；与同一 Fake 执行的内存真值逐字段比对，验证错误和降级路径也有账。比较时 sidecar 关闭与开启两组的默认 trace 内容、返回结果与在线控制流必须一致。CI 不读取任何真实运行原始产物，只消费获批脱敏或合成 fixture。未达到此门槛，不进行付费短期/长期重跑或宣称已取得完整 Golden。

## 六、离线复核与 Golden 的比对口径

### 6.1 可精确比对

- 每批正式运行在验收后钉住的候选基线 commit、profile/version/split、dataset/revision/rubric/coverage 文件 hash、每个 `.state` hash、根 `config.json` hash、prompt registry hash。962 的 `5b186163937015b9bc03996df43e066b5decfd02` 只标识本次静态审计来源，不是 1002/1003 正式运行必须 checkout 的 commit。
- 运行时 snapshot 的 config 与 prompt task/fragment 清单；worker 的 profile/sample overlay、model label/thinking、预算、trace backend、memory flags；snapshot 自身 SHA-256。
- sample/time/epoch/run_id 映射；trace 的事件字段与 schema、模型调用 payload 内的 prompt task/version/hash；每次尝试是否留有对应成功/失败账。
- long topic 排除集合必须恰为 `map_connections`；short 不排 topic。当前实际 seed 为 none，不能把 `ignore_initial_memory=false` 写成“已加载 seed”。

### 6.2 固定映射后比对

- `branch` 固定 `main`；run id 按 `eval-<sample_id>#t<n>`；episode/task 以各层 trace 坐标和 start/end 配对，不要求 planner 动态 ID 跨次相同。
- long 机械评分映射：先用 trace 中带 RAM 的帧按出现序找队伍首次非空，再找其后的 map 12；start 预期 map 38。不能从规划器正文推断机械成败。
- model-call `prompt_task/version/hash` 映射到对应 snapshot 项；fragment 版本单独映射。完整 `payload.prompt` 按单次实际请求保留并计算可复核 hash，但不可用 task `prompt_hash` 代替。
- 错误、降级、timeout、missing trace 要按 `run.json`、`RunAttemptResult`、trace 错误账的交集分类；不得把缺产物静默当作成功或从样本集合中剔除。

### 6.3 按偏序/分布比对

- 节点调用顺序、perceive 子步骤顺序和 model retry 顺序按 trace `(ended_at,seq)` 及图边比较；对外部 MCP 只能按现有高层事件做部分顺序判断。
- 不要求跨次 `uuid`、绝对时间戳、动态 planner ID、LLM 自然语言、raw response、token 数相等。按 profile/sample/time/epoch 报 pass/fail/unjudgeable、termination、episode/task/actions 数、错误/回退类别、token 用量和耗时分布；不能把单次实际模型结果当作确定性 Golden。
- 行为 Golden（1004）应以机械判据与 run 结果为主；Prompt Golden 只验证输入相同的类型化请求经当前 Gateway 渲染出的 UTF-8 文本精确一致。Prompt 文本变化不是改行为 Golden 的充分理由。

## 七、可执行验收与后续精确允许清单建议

### 7.1 基线重跑验收（后续派工授权后执行）

1. `5b186163937015b9bc03996df43e066b5decfd02` 是 962 静态审计来源，不要求正式运行回到该旧 commit。1002/1003 应钉住其启动时已验收的候选基线 commit 与分支，目标 worktree 初始 porcelain clean；解释器必须是项目 venv 且导入路径指向该 worktree。
2. 正式启动前重新核对候选代码版本、profile 与数据集版本、样本范围及所有输入的实际路径和 SHA-256（含 `.state`、revision、rubric/coverage、根 `config.json` 与 prompt registry）；loader/check 通过。与本审计记录不一致时，以正式候选基线的实测路径指纹为准并更新运行 manifest，不要求匹配审计时的旧版本或路径。
3. 固定 epoch 输出目录；sample/time 数符合 short=19×3、long=1×3，三个 epoch 分开，worker 超时/预算值与 profile 一致；记录任何 invalid/error，不重跑已完成样本。
4. 通过 1006 的显式 opt-in sidecar 与 Fake E2E 验收后，才准启动付费重跑；每个 run 的 snapshot、run config、result、trace、sidecar 与脱敏索引均在产物清单中；每条 prompt call 可由 snapshot 对账；run/episode/task 的 start/end 与 stateful ledger 必须可按 run_id、branch、episode_id、task_id、step 切片。
5. long `leave_pallet_town` 评分可只依赖本地 trace 中带 RAM 的 sense frame；报告判据与里程碑。seed 未冻结时标为无 seed baseline；不要读取/恢复任何运行中 checkpoint。
6. `artifact_manifest.json` 中静态输入与 run 输出都逐文件 SHA-256；安全交接版不含完整 prompt、图片、凭据、Authorization header、token 或本机私有路径。原始 trace 只存本机私有输出树。

### 7.2 node-set / Prompt Golden 验收

- `docs/eval/node_set/spec.md` 定义的 `NodeCase` 要求最终 prompt、图片、原始 baseline output、来源 trace 与人工确认标签；候选必须先经机械条件筛选和人工复核。现行 `node_trace` 支持从 trace 读事件、按 `(ended_at,seq)` 排序并配对 choose/judge 调用与结果。
- 该 spec 记录的历史 871 trace 在 873 核查时缺类型化请求入参，因此旧调用不能普遍由 PromptGateway 重渲染；现行 960 prompt 账能提供实际发送文本/版本，但仍不是完整 typed node input。
- 离线复核最小包：非私有索引（case/run/sample/time/epoch、trace UUID/seq、节点/层、prompt task/version/hash、结果标签与机械证据引用、输入文件 hash）；prompt、图片、raw trace 留本机私有旁路。任何需要提交完整 `NodeCase` 的工作必须先在允许清单中标明隐私审查路径。

### 7.3 建议给 1006/1002/1003/1004 的后续允许清单

以下是路径级建议，后续派工需按实际分工收窄；本任务本身只允许修改本文件。若 sidecar 无法在此范围内满足 Fake E2E 门槛，应停下另行评审，不自动扩到产品 trace。

| 阶段用途 | 建议允许路径 | 边界 |
|---|---|---|
| 1006 采集实现与预检（先行阻塞项） | 新增 `evals/agent_goal_run/capture/**`（评测专用 sidecar、类型化记录与脱敏索引）；按需修改 `evals/agent_goal_run/solver/{solver.py,run_process.py,runner/one.py}`（仅默认关闭的注入/开关与预检）；新增 `tests/evals/agent_goal_run/test_capture_fake_e2e.py`；运行产物 `eval_results/baseline_capture_962/preflight/**` | 本轮不授权实现或预检。默认关闭；原始节点状态、媒体、模型文本只留本机，CI 只使用获批脱敏或合成 fixture。若必须修改 `pokemon_agent/` 才能满足验收，先停下单独评审。1006 完成并验收前，1002/1003 不启动正式重跑。 |
| 1002/1003 基线运行产物（须通过 1006 门槛后另行派工） | `eval_results/baseline_capture_962/short/**`、`eval_results/baseline_capture_962/long/**`、`eval_results/baseline_capture_962/tmp/**`、`eval_results/eval_runs/**` | 仅运行/产物，不改 `pokemon_agent/`、数据集、tests、docs；必须有后续非零模型预算与明确真实模型授权。原始 trace/sidecar 仅本机留存。 |
| Golden 候选审查（可给 1004） | `eval_results/baseline_capture_962/golden-private/**`；若只更新索引，再限定一个 `eval_results/baseline_capture_962/golden-index.json` | 只生成本机私有 prompt/images/raw trace 候选及脱敏索引；不暂存、不提交私有 case。 |
| 经隐私批准后冻结 NodeCase（若确需入库） | `evals/choose_node/dataset/v<日期>_pilot/cases/**`、该目录 `manifest.json`；`evals/judge_node/dataset/v<日期>_pilot/cases/**`、该目录 `manifest.json` | 只允许人工 confirmed 的 case 与最小 manifest；如果 prompt/image 不能公开，就不把 full `NodeCase` 文件纳入提交。 |
| 若另行批准新增完整采集 schema | 新增 `pokemon_agent/schemas/harness/domain/node_io.py` 与 `tool_io.py`；新增 `pokemon_agent/schemas/harness/communication/TraceNodeIoReq.py` 与 `TraceToolIoReq.py`；更新 `TraceAppendReq.py`、通信出口、`trace_kind.py`、`pokemon_agent/direct/trace/{__init__.py,content.py,render.py,parse.py}`、`pokemon_agent/harness/{budget_nodes.py,run/run_graph.py,episode/episode_graph.py,task/task_graph.py}`；新增 `pokemon_agent/harness/node_io_capture.py` | 这是产品 schema 变更建议，必须先单独确认 trace 落点、字段/脱敏与保留策略。若涵盖 MCP 响应包装，再另加 `pokemon_agent/mcpclient/{client.py,world_tool.py,memlab_local.py}` 与实际 harness 调用点；先据确认后的 schema 复查调用图，再发精确清单。 |

### 7.4 本次实际验收状态

- HEAD/branch：`5b186163937015b9bc03996df43e066b5decfd02` / `codex/baseline-capture-962`。
- 初始目标 worktree porcelain 为空；完成后应只有本文件一个未跟踪新增文件。Git 只读核对，无暂存/提交/合并。
- JUnit：不适用；未运行 Python、pytest、ruff、评测、模型、服务或模拟器。
- `git diff --check` 与对未跟踪文件的 `git diff --no-index --check` 均作为最终文档检查；运行数据和 trace 尚不存在。
- 本轮仅定规格；完整采集实现与预检由 1006 承接，1002/1003 在该项验收前阻塞。图内恢复和运行中 checkpoint 恢复仍不在范围内。

## 八、证据索引

主要依据（路径均相对于仓库根）：

- Profile 与覆盖：`config.json:116-239`；读取/选择与单 epoch 入口：`evals/agent_goal_run/run_eval.py:21-108`、`evals/agent_goal_run/task_setup.py:32-53,108-198,252-292`。
- 预算：`evals/common/budget.py:10-31`；runner 覆盖及起点预检：`evals/agent_goal_run/solver/runner/one.py:44-145`。
- 短期/长期数据决定：`docs/eval/short_frozen/spec.md:7-42`、`docs/eval/long_dataset/spec.md:8-27`；运行数据集实际位于 `evals/agent_goal_run/dataset/<version>/`，版本内的 `samples.jsonl`、`revision.json`、`states/`。
- `.state` 恢复与无图内恢复：`docs/checkpoint_removal/spec.md:9-17`、`pokemon_agent/harness/run/run_entry.py:96-175`、`pokemon_agent/harness/episode/episode_entry.py:1-64`。
- 三张图与 state 字段：`pokemon_agent/harness/run/run_graph.py`、`run/run_state.py`、`episode/episode_graph.py`、`episode/episode_state.py`、`task/task_graph.py`、`task/task_state.py`；perceive 子步骤列在三层 `perceive/__init__.py` 的 `_UNITS`。
- trace 账本及渲染：`pokemon_agent/trace/store.py:1-216`、`pokemon_agent/direct/trace/__init__.py:1-280`、`direct/trace/render.py:348-927`、`direct/trace/content.py:32-249`、`schemas/harness/domain/trace_event.py`。
- 模型调用账与模型输出字段：`pokemon_agent/schemas/harness/communication/ModelCall.py:44-107`；`ModelCall` 的 per-attempt prompt stamp 与 snapshot 对账规则：`docs/prompt_module/spec.md:277-351`。
- 节点 trace 读取与配对：`evals/common/node_trace.py:1-265`；测试 fixture 的界限声明：`tests/_harness_fixtures/node_io.py:1-53`；节点 case schema/历史缺 typed input 事实：`docs/eval/node_set/spec.md:15-36,64-88`。
- World/Memlab 适配与隔离：`pokemon_agent/mcpclient/world_tool.py`、`mcpclient/memlab_local.py`、`mcpclient/memlab_tool.py`；`evals/agent_goal_run/solver/run_process.py:29-49,121-220`；`evals/common/memlab_instance.py:48-112,148-222`；`evals/common/eval_services.py:95-175`。

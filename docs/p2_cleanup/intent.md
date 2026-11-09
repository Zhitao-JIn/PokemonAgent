# P-2 清理（L5，ROADMAP CP5）intent

## 要解决的问题

P-2（2026-10-28）定了"项目里不写读旧格式数据的逻辑"，ROADMAP 的 CP5 定了清理顺序，但至今没有执行。2026-11-09 全项目审查（`docs/audit/2026-11-09_module_review.md` §0、§2、§3、§6、§8、§11）在各模块找到大量残留，分三类：

1. **旧版本**：34 个非激活的 prompt 版本目录（decide_action v12–v18、decompose v11–v16、judge_success v11–v15、summarize v8–v9、summarize_task v9–v11、summarize_run v7、run_plan v10、select_expansion v1、memory_records v5–v6、prompt_layout v2–v4、script_signature v1–v2、task_frame v1），以及只为它们存在的冻结基线测试、`prompt/records.py` 与各 `params.py` 里的旧字段（如 `ActRecord.Observation.status`、`ActRecord.result` / `dialog`、`terrain_visible`）。
2. **读旧数据的兼容逻辑**：`extra="allow"`（ActMemory.Observation.Facts、trace `_Event`）；`serialize_incremental` 与靠 `model_fields_set` 判新旧（world `FrameObservation` / `Facts`、memory 快照、prompt 旧版本）；trace 读侧的 `_LEGACY_KIND_ALIASES` 与"仅为读旧账保留"的 `SENSE_CALL` / `SENSE_FRAME` 类型；扫盘与记忆目录"解析失败静默跳过"（`LocalTrace._scan_events`、`MemoryCapability.index` 的 `unparsable`）；记忆记录上为旧记录兜底的 `default=""` / `default_factory`。
3. **零调用的死代码**：verify 整条链（`Brain.verify`、`Verifier`、prompt `verify/v4` 与 registry 条目、`VerifyVerdict`、两个信封、`VERIFY_CALL` / `VERIFY_VERDICT`、`ThinkingNode` 中的两个 verify 节点）；`render_history` 与各版本 `history()` / `goals()` 及 Brain 端只收不用的参数；16 个旧 memory 信封（含 `StoreKnowledge`）与 `memorize kind="knowledge"`；`evolve` / `ResetReq`；作废桩文件（`goal_entry.py`、`task_entry.py`、`brain/interface/domain/task.py`）；`first_sentence`、`delete_many`；配置死字段（`perception_max_retries`、视觉时代的 `vision_dump_dir` 链路，待确认）；`BUDGET_CLAMPED`；trace 墓碑渲染器与请求信封里的墓碑字段；空包 `agent_reviewer/`、`review_backend/`。

## 目标

- 代码里不再有任何读旧格式、旧版本、旧 kind 的分支；新增必填字段一律不给默认值（空章需要的默认值除外，逐个写明）。
- 解析失败不再静默跳过：trace 扫盘与记忆目录遇到解析不了的文件即报错。
- 零调用的类、函数、参数、字段、信封、配置键、渲染器、桩文件、空包全部删除，不留墓碑。
- 历史可追溯：清理前在 main 上打 git tag 存档。
- 最后删除仓库里的旧运行产物（`memory/` 中除 `knowledge_memory/` 外的旧记忆、`tracelog/`、`checkpoints/`、`eval_results/` 的旧运行目录），需要时用新框架重新生成。

## 检查点划分（提议）

| CP | 内容 | 说明 |
|---|---|---|
| CP1 | 打 tag；删 34 个旧 prompt 版本目录、其冻结基线测试、`records.py` / `params.py` 旧字段 | 改动面最大但最机械；registry 不变 |
| CP2 | 删除读旧数据的兼容逻辑（第 2 类）；记忆记录字段改必填；解析失败改报错 | 改契约，旧数据随后读不了，所以排在删数据之前 |
| CP3 | 删除死代码（第 3 类） | verify 链与 render_history 会改 Brain / BrainTool 签名 |
| CP4 | 删除旧运行产物 | 只删数据不改代码；设计侧执行，用户逐目录确认 |

## 范围外

- 不重新生成 D33 跳过的冻结评测数据，不取消 D33 跳过（等新框架做完）。
- 不改激活版本的 prompt 内容与 registry 的激活选择。
- 不做 reviewer 相关清理（整体重写）。
- 不改观测双轨的结构本身（ActMemory 的 `before/after` 与 `observations` 二选一要另立设计，见审查 §2），本线只删其中"为旧数据存在"的部分。
- 仓库根杂物（`_probe_*.xml`、`_tmp_patch/`、`eval_assets_pack*` 等）是否删除由你单独决定，不在本线。

## 已定（2026-11-09）

1. tag 名：`before-p2-cleanup-20261109`，设计侧在派工前打在 main 上。
2. 旧 trace 回放核对：已在 672（2026-10-28）完成——20 条有 trace 的样本上两条 NPC 判据与 overshoot 值新旧逐条一致，记录见 `changelog/2026-10-28.md`（672）验证段；回放所用的 `full_eval_20261020_01` 已不在仓库。CP4 不再等待。
3. ROADMAP CP5 第 ⑤ 项（评测批次清单记 prompt 版本与 hash）不做：`config_snapshots/` 每次 run 已记录。
4. `debug.vision_dump_dir` 保留并改名 `debug.image_dump_dir`，文档去掉视觉感知前提（放在 CP3）。
5. CP4（删旧运行产物）不派给执行方：由设计侧在你逐目录确认后执行。

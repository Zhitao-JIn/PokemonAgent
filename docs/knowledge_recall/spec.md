# 知识库全覆盖与检索金标 · spec

状态：草案，待用户确认。依据 `docs/knowledge_recall/intent.md`（2026-11-20 已确认）。日期 2026-11-20。

## K1 范围与前置事实（核对于 main 6750a5f）

- 知识库 = `memory/knowledge_memory/*.md`，当前 15 个文件，JSON frontmatter（`uuid`、`metadata{source,topic}`、`payload`）+ markdown 正文。只读、人工维护，运行期不写。
- `memorize` 的记录类型只有 act/task/episode/run（903 起不收 knowledge）。**所以 intent 3.2 里"存储读回"对知识原子不成立**：本 spec 把它改为——知识原子只测检索；act/task/episode/run 的存储读回不在本事项范围，不做。（intent 同步改一句。）
- 运行期检索 query 由 `pokemon_agent/harness/knowledge_query.py::build_knowledge_query(obs, goal)` 拼成：`scene:<值> overlay:<值> [map:<id>] 目标：<goal>`。run / episode / task 三层共用。**数据集的 query 必须用同一函数拼，不手写。**
- 检索 = 向量 + reranker 混合、RRF 融合，本地模型，无 LLM 调用；基线前置检查要确认这两个本地模型在执行环境可加载。

## K2 原子格式

一个文件一个原子，文件名 `<uuid>.md`（沿用现状）。frontmatter 在 `metadata` 下追加字段（旧字段不动）：

| 字段 | 取值 | 说明 |
|---|---|---|
| `topic` | 英文 snake_case，沿用现有 topic 名；新原子取新 topic 或挂已有 | 同时是 `knowledge_exclude_topics` 的排除单位，一个原子只有一个 topic |
| `scene` | 列表，值取自观测 `scene` 枚举 | 由脚本从代码抽取合法值集，不手写 |
| `overlay` | 列表，值取自 `overlay_value` 的合法值 | 同上，可空 |
| `action` | 列表，值取自 spec 附表 A（动词类：move/talk/open_menu/select/confirm/cancel/buy/heal/catch/fight/switch/use_item/flee/read/…） | 附表 A 由覆盖地图 CP 定稿 |
| `evidence` | 列表，自由短语，≤4 条 | "怎么确认做成了"的画面证据，如 `map_id 变化`、`dialog 出现 WILD` |
| `verified` | `world` / `source` / `unverified` | `world`=用模拟器核对过；`source`=仅第三方资料；`unverified`=待核 |
| `origin` | 列表，来源 URL 或 `world:<脚本/存档名>` | 第三方资料只作来源，正文必须自己重写，不抄 |

正文规则：一个原子一个主题，≤ 600 字；只写"遇到什么画面 → 怎么做 → 怎么确认"；不出现样本号、eval 目标原句、数据集名。

坐标/地图/UI 类事实（地图编号、门位置、菜单项顺序等）`verified` 必须为 `world`，否则不得合入；纯操作经验类可 `source`。

## K3 覆盖地图

`docs/knowledge_recall/coverage_map.md`，一行一个主题单元：

`topic | 涉及 scene | 涉及 action | 优先级(P0 样本已覆盖 / P1 主线必经 / P2 其余) | 原子数目标 | 来源 | 核实方式 | 状态(未起草/起草中/待审/待用户抽检/已合入)`

范围按"全游戏"分族（设计 session 与 gpt 迭代补全，用户可随时加行）：
1. 基础交互：移动阻挡、门与地图切换、对话、菜单与选项、路牌读取、拾取道具
2. 战斗：行动菜单、招式选择、换宝可梦、用道具、逃跑、战斗结束与经验/升级/进化提示、状态异常
3. 捕捉：削弱、投球、结果判读、满队存储
4. 设施：宝可梦中心/治疗、PC、商店（买/卖/取消）、对战/训练师视线
5. 队伍与物品：队伍菜单、背包分类、道具效果、技能机（TM/HM）、秘传技能与场景障碍
6. 地图与路线：关东各城镇、道路、洞窟、建筑的连接与标志性地物（逐图原子，world 核实）
7. 剧情推进：关键 NPC/道具/徽章/道馆的触发条件与顺序
8. 系统：存档、设置、计时/步数类提示

每族完成后覆盖地图更新状态；新增行须说明与已有 topic 的区别（防止重复原子、防止 hub 原子）。

## K4 数据集

目录 `evals/memory_store_recall/dataset/v<日期>_knowledge/`，文件：

- `queries.jsonl`：每行 `{query_id, sample_ref:{dataset,sample_id,layer}, scene, overlay, map_id, goal, query_text, relevant:[{atom_uuid, grade: must|helpful}], excluded_topics:[...], note}`。`query_text` 由 `build_knowledge_query` 对 (scene, overlay, map_id, goal) 生成后冻结。
- `manifest.json`：`{library_snapshot: {uuid: sha256(正文+metadata)}, built_at, head}`。库里任何原子变动，manifest 校验失败，必须出新版本，不原地改。
- `README.md`：构造口径与标注规则。

来源：
- run 层：每条 `agent_goal_run` 样本（short_frozen 20、mid 5、long 1、retest5 若干）取起始观测+goal 一条。
- episode/task 层：每条样本再取参考路径上的 1–3 个关键帧（scene/overlay/map 变化处）+ 对应 task goal。关键帧由模拟器用**脚本化按键序列**（无模型）从样本 `start` 存档推进取得，序列与存档名记在 `note`。
- `relevant` 标注：只看"这一帧这个目标需要哪些原子"，**不看检索实际返回了什么**（防循环）。由 gpt 起草、设计 session 逐条审、用户抽检。must=缺了会做错，helpful=有帮助。
- 样本被用来出 query，不用来写原子（intent 四）。

## K5 度量与基线

仅检索层，不调真实 LLM：
- `Recall@5`（按 must 原子）、`MRR`（首个 must 命中名次）、`knowledge 块长度`（top-5 召回正文的字符数，均值/最大）、`hub 率`（单个原子进入 top-5 的 query 占比，列最高 5 个）。
- 分层汇报：run / episode / task，及按 topic 族。
- 基线 = 在**未改库的同一 HEAD** 上，用新数据集对**现有 15 个原子**跑一次（部分 gold 原子不存在 → 记为"库缺口"，单独计数，不计入 Recall 分母异常而是并列报告）。每批合入后在同口径下复跑，写入 `docs/knowledge_recall/progress.md`。
- 评测入口：`evals/memory_store_recall/` 下新增只读检索求解器，经 `eval_services(knowledge_source=…, knowledge_exclude_topics=…)` 起临时库；具体命令由 CP1 落定并写进 README。
- 现有 `solver.py` 的 memorize→readback 路径对 knowledge 无用，不动、不删，仅在 README 注明。

## K6 机械校验（脚本，合入前必过）

`scripts/check_knowledge_atoms.py`（新增）：
1. frontmatter 字段齐全、类型正确；`topic` 单值；`scene/overlay/action` 值都在合法集合内（合法集由脚本从代码/附表 A 抽取）。
2. uuid 唯一、文件名=uuid；正文≤600 字；`verified=unverified` 的原子数量在报告中单列；坐标类原子（含 `map:`/`map_id`）必须 `verified=world`。
3. **泛化检查**（lint 已于 2026-11-04 删除，这里是替代）：正文与所有 eval 样本的 `goal/success_criteria/behavior/rubric/sample_id` 文本做最长公共子串比对，≥12 字符即报错；正文不含 `sample`/数据集名/`eval`。
4. 与 manifest 对账：数据集引用的 `atom_uuid` 全部存在。
5. 重复检测：两原子正文字符 5-gram Jaccard ≥0.6 报警，由设计 session 判是否合并。
脚本只检查、不改文件。

## K7 批次与协作

- CP0 基线：数据集 v1（只含现有 15 原子能对上的 gold + 库缺口记录）+ 检索求解器 + 基线数字。
- CP1 格式迁移：现有 15 原子补新字段（正文不改；用户未提交的 `movement_and_obstacles` 改动需用户先提交）+ `check_knowledge_atoms.py`。
- CP2+ 内容批：按覆盖地图一族一批，每批 ≤ 30 原子。流程：gpt 在分支起草 → 设计 session 对照 K2/K6 与覆盖地图审，退回补缺 → world 核实批（模拟器脚本，无模型）→ 用户按 topic 抽检 → 通过后才合入主线。
- 每批合入前后各跑一次 K5，数字写入进度文档；Recall@5 或 MRR 下降、或 hub 率上升，则该批不合入，先查是不是新原子抢了位。
- 知识库文件（`memory/knowledge_memory/`）只在用户抽检通过后进入主线；`index.jsonl` 是派生文件，不入批次、不入允许清单，是否 `.gitignore` 由用户另行决定。

## K8 不做

不调真实模型；不改检索算法、embedding/reranker、`recall_limit`；不改运行期 harness；不写 `docs/companion/`；不碰用户未提交的知识库改动；不建 pass^k 端到端评测（后续另立）。

## K9 开放项（立项前不阻塞）

- 附表 A（action 取值）与 scene/overlay 合法集的最终清单：CP1 从代码抽取后回填。
- 样本 retest5 的 query 是否纳入：CP0 按其样本结构判断。
- world 核实批需要的模拟器脚本入口：CP2 前由执行方查明并报告。

# 全游戏原子知识覆盖地图（E0 v2）

日期：2026-11-28。状态：覆盖方案已重整；全游戏地图清点与逐项核实未完成。本文件是批次规划，不把静态资料、候选地点或现有样本说成已覆盖。

依据：`intent.md` §3.1、`expansion_intent.md` §§2–7、`e2_spec.md` §§2/4/7、`docs/knowledge_memlab/spec.md` M1–M2/M7、946 基线，以及 934–936/940 记录。当前 25 个原子以本分支 `memory/knowledge_memory/` 和 `v20261127_knowledge/manifest.json` 为准。

## 怎么读

- **覆盖单位**不是“一个地图一个文件”：分别登记地图/室内区域、可复用操作机制、主线或支线触发事实。每个原子仍只回答一个具体决策点。
- **候选**表示在现有资料或冻结状态中出现，尚不代表目标 ROM 中可达、名称正确或已由模拟器复核。
- **world**只沿用原子 sidecar 的 `verified=world` 记录。它证明该原子曾有对应模拟器来源，不自动证明同区域的其他地图、路线或事件。
- **待盘点**表示没有足够证据列出完整单位，后续要从固定版本的游戏数据与实机探索补齐。查不到也不能按“没有”处理。
- 游戏版本、ROM 修订和 ROM SHA-256 尚未在本地图的冻结基线中钉明。963 冻结样本前须从既有运行记录确认并写入其版本记录；不能确认时，地图覆盖验收保持未完成。

## 覆盖单位与全游戏验收

全游戏覆盖只有在固定游戏版本后，逐项完成下面的盘点，才可验收：

1. **地图单位**：目标版本内所有可达地图 ID；室内楼层、建筑、洞窟、交通工具区域分别登记；列入口、出口、边缘连接、条件门、返回型或动态目的地。与 ROM 地图常量/头文件和实机可达性双向对账。
2. **机制单位**：按场景与覆盖层盘点移动/障碍、交互/对话、菜单、背包/队伍/PC、战斗、捕捉、物品效果、异常状态、存档等可复用行为。相同机制只建一个通用原子；画面顺序或结果因区域而异时另记特例。
3. **进度单位**：逐个登记主线阶段、可选路线、关键 NPC/事件、门槛和分支结果。阶段顺序、触发条件和是否必经须由目标版本证据确认，不能按地图名推断。
4. **每行最低证据**：唯一覆盖单元 ID；来源文件/冻结状态或第三方出处；目标 ROM 标识；实机类事实的起始状态、按键与等待顺序、前后画面/地图 ID/坐标或结果证据；对应原子 UUID；`verified` 值；独立复核结果。地图、门位、坐标、事件顺序、固定 UI 字面一律要求 `verified=world`。纯机制资料来源可以标 source，但须写清出处并用自己的话改写。
5. **退出标准**：候选目录中的每个单位都必须落到“有原子且证据齐全”“证据证明目标版本不可达/不适用并说明原因”或“不是游戏事实，转不入库项”之一；没有解释的空行、仅凭静态表判定已覆盖、仅凭原子标题猜覆盖均不通过。新原子遵守 E2 单主题、来源和标签规则，每批 ≤30 条。

## 已有原子与证据状态

946 的 `v20261127_knowledge` 冻结 25 个 UUID、136 条查询；manifest 的快照映射哈希为 `503e038d33b95576394d8813168d1ae86301aff18dc56d29b09d5d69bcf8997d`，冻结源 HEAD 为 `dfbe6755654e7b9251b63feab0b8e109a6c210c0`。本次只读对账确认当前 25 个原子 UUID 与 manifest 完全一致，25 对文件哈希均一致。基线结果见 `docs/experiment/原子知识写法/02_迁移到memlab基线.md`；现有复核材料在 946 工作树的 `.tmp/946/dataset-verification.json`、`atom-body-verification.json` 和 `report-draft.md`。不重新运行评测。

下表保留原 17 个原子的身份，并把 E2-1 合入的 8 个新原子并列。来源证据来自每个 sidecar 的 `origin`；“world”是 sidecar 当前值，不表示地图级覆盖完成。

| 批次 | UUID 前缀 | topic | verified | sidecar origin（来源状态） |
|---|---|---|---|---|
| 原有 | `e208ed0a` | movement_and_obstacles | world | `knowledge_movement_obstacle.state`、`route_1_entry.state` |
| 原有 | `ab83b50b` | doors_and_warps | world | `knowledge_pokemon_center_enter.state`、`knowledge_pokemon_center_heal.state`、`viridian_forest_south_exit.state` |
| 原有 | `851e575b` | dialogue_interaction | world | `knowledge_pokemon_center_heal.state`、`knowledge_shop_interaction.state` |
| 原有 | `43a3cb9d` | menu_and_choices | world | `kf_shop_confirm.state`、`kf_dialogue_choice.state`、`knowledge_pokemon_center_heal_injured.state`、`knowledge_shop_confirm_purchase.state` |
| 原有 | `b4e68608` | explore_and_read | **unverified** | 无 origin；待 965 复核 |
| 原有 | `a28e7c47` | items_and_pickups | world | `viridian_forest_south_exit.state` |
| 原有 | `e81cf4a7` | wild_encounters | world | `knowledge_wild_encounter.state` |
| 原有 | `14f6b066` | battle_confirmation | world | `knowledge_wild_encounter.state` |
| 原有 | `156c977b` | battle_actions | world | `knowledge_battle_action_menu.state`、`knowledge_battle_item_use.state`、`knowledge_battle_pokemon_switch.state`、`knowledge_battle_run_attempt.state` |
| 原有 | `22e4f200` | battle_result_evidence | world | `knowledge_battle_action_menu.state`、`knowledge_battle_run_attempt.state`、`knowledge_battle_pokemon_switch.state`、`viridian_forest_south_exit.state` |
| 原有 | `975b2118` | catching_pokemon | **unverified** | 无 origin；待 965 复核 |
| 原有 | `f10a7bed` | pokemon_center | world | `knowledge_pokemon_center_enter.state`、`knowledge_pokemon_center_heal_injured.state`、`knowledge_pokemon_center_heal.state` |
| 原有 | `39eb9303` | counter_interaction | world | `knowledge_shop_interaction.state`、`knowledge_pokemon_center_heal.state` |
| 原有 | `38eb5ece` | shop_purchase | world | `knowledge_shop_confirm_purchase.state`、`kf_shop_confirm.state`、`knowledge_shop_interaction.state` |
| 原有 | `dbf19ba5` | pc_menu | world | `kf_pc_menu.state` |
| 原有 | `91c2ee6d` | pc_accessed_recovery | world | `kf_pc_menu.state` |
| 原有 | `fbd62c6a` | map_connections | world | `viridian_city_arrival.state`、`route_1_entry.state`、`lab_exit_to_pallet.state`、`knowledge_pokemon_center_enter.state`、`pallet_town_outside.state`、`knowledge_door_transition.state`；946 中召回为 0 |
| E2-1 | `296cfa58` | shop_quantity_and_receipt | world | `934:knowledge_shop_confirm_purchase.state` |
| E2-1 | `8f762dec` | shop_sell | world | `934:knowledge_shop_cancel_purchase.state` |
| E2-1 | `e54b64d8` | start_menu_navigation | world | `934:rom.state`、`934:new_game_bedroom.state` |
| E2-1 | `d6a98398` | bag_use_item | world | `934:rom.state` |
| E2-1 | `58a90b17` | bag_toss_item | world | `934:rom.state` |
| E2-1 | `929b4245` | party_menu_switch | world | `934:rom.state` |
| E2-1 | `ecfdbe40` | party_menu_stats | world | `934:rom.state` |
| E2-1 | `fa6541eb` | naming_keyboard | world | `934:cold-start-replay` |

原表的 17 个 UUID 均仍在当前库中；E2-1 的 `party_menu_switch_stats` 拆成两个原子，因此计划的 7 个主题最终对应 8 个新增原子。934 起草、935 独立模拟器复核（56 条断言中 43 通过、13 不符；修订后读者任务从 4/8 到 8/8）、936 数据集与评测、940 写法消融均已完成并合入。E2.7 的盲标豁免仅限 934–936/940，不延伸至后续批次。E2-1 已补的流程不等于对应商店、背包或队伍机制覆盖了所有区域/变体。

## 地图与主线阶段候选

`pokemon_agent/world/tables/warps.json` 当前含 98 个地图 ID/name 记录，来源声明为 pret/pokered commit `c9181e91388686b6e8618cf6bef58506d93214f8` 的地图常量、warp 事件和连接定义。它适合产生待核候选，但不证明当前运行 ROM 的身份、地图可达性或全覆盖：表中固定门 warp 数为 0，动态 `LAST_MAP` 返回没有固定目的地，且占位和方向有歧义的门被排除。表中的坐标注释也不能替代实机核对。`docs/world/basic-keys-all-scenes.md` 说明项目动作空间的基础按键约定，不是游戏地图或剧情证据。

下面按地图表和现有冻结数据做的是**分批索引**，不是已确认的通关顺序或地图全集。地图名均是静态候选，须按上面的验收标准逐项核实。

| 阶段分组（暂定） | 静态候选区域/地点 | 现有事实与缺口去向 | 待证与退出标准 |
|---|---|---|---|
| 开场、真新镇与首段路线 | Pallet Town、Red's House 1F/2F、Oak's Lab、Route 1、Viridian City、Viridian Forest 出入口与森林、Pewter City、Route 3、Mt. Moon | 现有 door/movement/map_connections；旧 E2-3 的 bedroom→北口、真新镇建筑门位、opening_sequence、`fbd62c6a` 路线召回评估全部保留给 966 | 冷启动开场事件、门/边缘过图、分支对手战和各入口出口逐项实机走查；地图 ID、连续坐标系、实际可达名册待锁定 |
| 中段城镇、道路与交通区域 | Cerulean City、Routes 4–15、Vermilion City、S.S. Anne 各甲板/船舱、Lavender Town 及相连路线 | 有通用移动/对话/门和部分设施机制；具体路线、NPC/训练师触发与地图特例待盘点 | 逐地图核对连接、阻断/开通条件、交通进出与故事触发；区域顺序只作分批安排 |
| 城市设施与剧情节点 | Celadon City、Saffron City、Fuchsia City、Cinnabar Island、Viridian Mart/Pokecenter、Celadon/Saffron 楼层、Silph Co. 楼层、实验室/交易室等室内区 | 现有店铺、中心、PC、背包、队伍原子覆盖一般操作；具体楼层/设施位置、剧情钥匙、NPC 条件仍待盘点 | 设施按楼层和机制分行；门位/菜单顺序/楼层连接必须 world；固定 UI 字面逐个记录 |
| 支线、洞窟与可选区域 | Viridian Forest、Mt. Moon、Safari Zone 各区/休息屋、Seafoam Islands、Cerulean Cave、Routes 16–25、其他室内房间 | 现有 items_and_pickups 等只证实其来源状态，不构成全区域覆盖；物品效果/获取条件、障碍与支线事实待盘点 | 先由地图名册与实机确认可达性，再登记每条支路、洞窟楼层、可拾取对象和返回方式 |
| 终局与挑战区域 | Victory Road 楼层、Indigo Plateau、Elite Four 房间、Lance、Hall of Fame、Champion's Room | 战斗通用机制已有原子；训练师战顺序、终局条件、胜负/通关证据未形成覆盖清单 | world 核对进场门槛、连续战斗与终局标志；不得从评测目标或名称推断通关条件 |
| 全图复用机制 | 所有 outdoor/indoor map、dialog、choice、battle、bag、party、PC、shop 等 scene/overlay | 当前 25 个 topic 为已知起点；状态与证据见上表 | 按机制而不是地图重复写通用原子；画面、顺序或结果存在区域差异时另列特例并链接来源 |

尚不能证明全游戏地图明细已枚举。后续先把 `warps.json` 的 98 项逐个展开为候选行，再用目标版本的地图常量/头文件、冻结存档目录和实机可达性对账；补上静态表未表示的地图、条件连接、动态返回和室内层。每项保留“来源、核实状态、下一动作”，静态表只证明其自身声明的候选范围。

## 可复用机制盘点

| 机制族 | 已有原子 | 尚待盘点的子类 |
|---|---|---|
| 行走、障碍、对象和过图 | `movement_and_obstacles`、`doors_and_warps`、`items_and_pickups`、`map_connections` | 场景识别、分岔路、单向/条件连接、隐藏/可拾取对象、路线地形与区域特例；`explore_and_read` 待 world 复核 |
| 交互、对话与通用选择 | `dialogue_interaction`、`counter_interaction`、`menu_and_choices` | NPC/训练师触发范围、对话多页/选项变体、关键剧情条件 |
| 商店、背包、队伍、命名和 PC | `shop_purchase`、`shop_quantity_and_receipt`、`shop_sell`、`bag_use_item`、`bag_toss_item`、`party_menu_switch`、`party_menu_stats`、`naming_keyboard`、`pc_menu`、`pc_accessed_recovery` | 宝可梦昵称页尚未由 E2-1 核实；PC 存取/箱号边界；物品效果、库存/金额证据、不同来源设施变体 |
| 遭遇、战斗、捕获和结果 | `wild_encounters`、`battle_confirmation`、`battle_actions`、`battle_result_evidence`、`catching_pokemon` | `catching_pokemon` 待 world 复核；捕获球子菜单、捕后命名/进队或进箱、倒下强制换人、逃跑与团灭区分、训练师战和经验/升级/进化 |
| 状态、属性、招式和系统 | 部分由 `party_menu_stats` 与 `battle_result_evidence` 涉及 | 中毒/治疗、招式学习/遗忘/拒学、招式和属性的机制事实、存档/设置/计时提示均待盘点；不得把最优策略当机制事实 |

## 963：冻结基线样本候选

946 的 `v20261127_knowledge/keyframes.json` 有 12 个既有冻结状态，记录 `byte_identical=true`；数据集共 136 条查询。下表给 963 做分层选样，来源状态和目标来自该文件。它们是可复用候选，不表示此次任务重跑或已重新核实。

| 代表场景 | 946 frame_id | 现有状态/地图 | 用于覆盖的写法层面 |
|---|---|---|---|
| 野外移动与遭遇 | `kf_wild_grass` | map 12，walk | 画面识别、移动/遭遇触发 |
| 战斗行动菜单 | `kf_battle_menu` | map 12，battle_menu | 选项字面、光标移动、RUN/FIGHT 边界 |
| 招式列表与结果 | `kf_fight_menu` | map 12，battle_menu | 选招式、结果证据 |
| 野外背包 | `kf_item_bag` | map 12，bag | 列表、物品事实与无答案边界 |
| 战斗换人 | `kf_switch_menu` | map 12，battle_switch | 位置、确认、换人结果 |
| 投球后的结果 | `kf_catch_ball_throw` | map 12，battle | 捕获/挣脱证据；对应原子仍 unverified |
| 商店商品列表 | `kf_shop_buy_menu` | map 42，shop_items | 选商品、数量页与确认页 |
| 商店付款确认 | `kf_shop_confirm` | map 42，shop_items | YES、扣款和成交证据 |
| 中心治疗 | `kf_pokecenter_heal` | map 41，dialog | 治疗流程和恢复证据 |
| PC 菜单 | `kf_pc_menu` | map 41，pc | 存取菜单与离开证据 |
| 设施中的选择框 | `kf_dialogue_choice` | map 41，bag | HEAL 字面、确认与后续证据 |
| 门口过图 | `kf_door_transition` | transition，map_id 未定 | 切图前后证据、地点路线原子 |

建议 963 先按“野外/过图、通用对话/选择、战斗、背包/队伍、设施/PC/商店、命名/剧情”六层取样；从上表选择一个或多个候选状态覆盖前五层。命名页、开场剧情和路线连接没有独立候选 frame，需先查既有冻结状态目录；没有合格状态时登记缺口，由 963 冻结新样本，不能拿 946 中相似画面冒充。冻结时保留样本来源、状态 SHA、ROM 标识、查询与标注版本；同一查询同时用于不同写法条件，标注独立于检索。963 决定的最终样本数量与文件名由该检查点冻结记录。

## 965 / 966：边界、核实和顺序

| 检查点 | 归属 | 不纳入本批的边界 | 核实要求 |
|---|---|---|---|
| 965 · E2-2 | PC 存取/箱号；学招式、忘招式、拒学；倒下强制换人；团灭与成功逃跑；异常状态与治疗；精灵球使用子菜单；捕后命名和成员进队/进箱；复核 `b4e68608`、`975b2118` | 不写路线/开场次序和区域连接；设施门位留给 966 | 菜单顺序、固定字面、队伍/道具变化和战斗结果均由目标 ROM 的 world 逐步复现；两条 unverified 原子必须有来源、实际重放与状态变更证据。按 E2 spec 做未参与起草者的独立复核 |
| 966 · E2-3 | 开场顺序；真新镇建筑和出口；首段路线；地图/楼层入口与连接；区域导航；`fbd62c6a` 路线召回改写评估 | 不重写 965 已确认的菜单操作；仅在路线目标本身是独立决策点时新增路线原子 | 每条路线记录出发/到达地图 ID、坐标与按键等待；每个事件记录触发前置、发生画面和结果。所有地图/坐标/门位/顺序必须 world，并由独立会话按原子重走 |
| 967 · CP2+ | 逐区域消化 965/966 后的剩余地图、物品、剧情、系统和机制单元；分配 911 历史债务 | 不把尚未盘点的区域默认为低优先级或已完成；不将策略写入原子 | 按下面的分批规则；每批先核对覆盖单元与上一批范围，避免重复或漏项 |

安排依赖为 963 → 964 → 965/966 → 967。默认 965 后 966；2026-11-28 看板允许在路径与契约明确无交集时并行，但必须在各自派工中先列清边界。965 与 966 均待用户重新指派，地图保留原有主题和待核状态。

## 旧缺口去向、批次规则与不入库项

- **旧 E2-1**：七个计划主题与实际八个原子、934/935/936/940 结果见上文，标为已交付；935 的 56 条断言与 8/8 读者任务是该批的复核口径。此前的一次盲标豁免不复用。
- **旧 E2-2**：保留 `pc_item_quantity`、`pc_pokemon_storage`、`pc_box_select`、`learn_move_menus`、`forced_switch_after_faint`、`wipeout_vs_escape`、`status_poison_and_cure`、`catch_ball_use_submenu`、`post_catch_naming_and_party`，以及 `explore_and_read`、`catching_pokemon` 两条 unverified 核实；整体转 965。
- **旧 E2-3**：保留 `bedroom_to_pallet_north_exit`、`pallet_town_buildings`、`viridian_shop_center_loop`、`opening_sequence` 和 `fbd62c6a` 改写评估；整体转 966。
- **原 P1/P2**：保留战斗经验/升级/进化、物品效果/技能机/秘传技能与障碍、常青市外全部城镇/路线/洞窟/建筑、关键 NPC/道具/徽章/道馆触发、存档/设置/计时提示；不再丢在“范围待用户定”，作为 967 逐区域盘点清单，优先级由证据、主线依赖和样本暴露情况排序。
- **911 历史债务**：2026-11-27 台账记录为 7 个超长正文、3 个带 map 但无 world 核实、3 个评测文本重叠，曾以 9 个 UUID 前缀的 `--legacy-uuid` 降级处理。当前 `scripts/knowledge_legacy_uuids.txt` 只有说明行、无 UUID；当前两个 unverified 原子是 `b4e68608` 与 `975b2118`。不能据空名单推断历史债务全清。967 开始前须把 911 的原始 UUID/问题逐条与当前 25 原子、dataset 和核实证据对账，标出已解决/残留/过期；残留按批次处理，正常校验通过后再关闭。
- **明确不入库**：依赖前序 task 人物位置辨认“尚未交谈顾客”是跨步骤记忆/策略；绕圈判据与回绕计数是 agent 策略；“完整官方价目表/折扣前价格”是外部资料目标，不是当前游戏画面能证实的机制事实。不要把上述内容写成游戏原子。最优队伍/最优招式/最优路线同属策略。
- **仍属事实候选**：物品效果量、状态变化、招式机制、获取条件都可能是游戏事实，应以游戏内证据或可追溯来源评估；如新增原子使旧无答案查询变成有答案，按新 dataset 重标，不保留“无答案”作为固定结论。

未来每批最多 30 个原子，优先 10–20 个；一个主题族一批，先按本地图确认覆盖单位和来源，再起草、设计审、world 核实、用户按 topic 抽检、独立复核。每批新增新版本数据集，不改旧版；基于当前 946 的 136 条查询逐条复核 relevant/gaps/category，新增查询由冻结关键帧和构造器生成，至少覆盖新原子的改写与固定字面查询，并加近似无答案查询。标注先于检索。按 E2.5 报告 A/B/C、Recall@5/MRR、无答案分布、hub、原子召回次数和正文长度；独立盲标按 E2.7 另抽 24 条，跨批不重叠，低于目标时逐项解释并按用户裁决，不沿用 940 豁免。

## 资料来源与覆盖限制

- 当前原子与来源状态：`memory/knowledge_memory/*.md`、配对 `*.meta.json`；唯一现行基线为 `evals/memory_store_recall/dataset/v20261127_knowledge/`。
- 地图候选：`pokemon_agent/world/tables/warps.json`。它的 98 个声明、排除项和坐标说明只支持静态候选盘点，不替代目标 ROM 的地图清点与实机事实核实。
- 动作可用性参考：`docs/world/basic-keys-all-scenes.md`。它记录工具动作空间约定，不作为世界知识证据。
- E2-1 历史：`docs/knowledge_recall/e2_1_plan.md`、`docs/knowledge_recall/progress.md` 与 2026-11-26/27 changelog；946 指标与快照说明见 `docs/experiment/原子知识写法/02_迁移到memlab基线.md`。

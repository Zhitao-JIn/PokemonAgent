# 知识检索评测 v20261124_knowledge


本批次标注修订依据独立复核意见完成；此处不披露独立复核的具体内容。
本版是 T1-a 对 E1 后 17 个知识原子的重新标注。保留 `v20261123_knowledge` 的 116 条查询、全部客观字段与 12 个关键帧；不按检索结果改标。开发集与验证集使用同一判据。

共 116 条：run／task／keyframe 为 98／2／16。分类为专名 19、改写 49、无答案 28、变长 20。旧版分类为专名 25、改写 43、无答案 28、变长 20。分割仍按 `sha256(sample_id) % 10 < 6`。

新库快照共 17 个原子，manifest 由构造器生成。`built_at` 为 `2026-11-25T12:40:36+01:00`；构造时 HEAD 为 `d75ccefd16ea2e7b79170d25fed1802483268254`。

## 分类和标注

先看起点、目标、成功判据及 17 个原子的正文和 scene／overlay／action／evidence。只把直接决定必需操作、对象、路线或终局证据的原子标为 must；辅助操作或可选步骤标 helpful。无答案查询可以有 helpful，但不能有 must；相近主题仍缺少目标步骤或数值时保留无答案并在 note 逐条解释。

| 类别 | 判据 |
| --- | --- |
| 专名 | 一个 must，目标含原子中的菜单项、地点、系统名或直接可识别台词；`category_literal` 保留该字面。 |
| 改写 | 一个 must，目标以不同措辞表达同一机制。 |
| 无答案 | 无 must；近似主题但原子没有完成目标所需步骤或数值。 |
| 变长 | 两至三个 must；每个原子解释独立阶段。 |

本次有 6 条旧专名的完整字面不在 E1 后的新原子正文中。按设计裁决仅将这 6 条改为“改写”并清空 `category_literal`；其他字面未改。详见 `relabel_log`。

## 无答案复核

旧版 28 条无答案均重新核对；0 条改为有答案，28 条仍无 must。3 条新增 helpful 部分指导但保持无答案：单件报价不等于完整官方价目表、商店 QUIT 不提供 SELL 流程、通用选择框不提供拒学流程。其余无答案理由逐条列出。

| query_id | 目标 | 复核理由 |
| --- | --- | --- |
| `v20261102_mid_frozen/mid_cure_poison_budget/run` | 队伍里有宝可梦中毒了。不要去宝可梦中心，用别的办法把它治好，总共花的钱不超过 150。 | 库内缺解毒机制和目标队员用药证据；购买仅是可能缺药时的备选前置。 |
| `v20261102_short_frozen_v4/knowledge_wild_encounter/extra/unrelated-pc` | 从箱子里找一只水系宝可梦，查看它的当前经验值 | 当前只有道路草丛，没有打开 PC 或队伍能力页；PC 原子也未覆盖经验值。 |
| `v20261102_short_frozen_v4/knowledge_npc_dialogue/extra/unrelated-fishing` | 在这段对话前放下钓竿，钓出一只鲤鱼王 | 研究所站位只有室内 NPC，没有水面；库中没有钓鱼触发与对象。 |
| `v20261102_short_frozen_v4/knowledge_movement_obstacle/extra/unrelated-evolution` | 把正在交换的鬼斯通进化成耿鬼 | 起点是路面障碍，没有通信交换界面；原子没有交换进化流程。 |
| `v20261102_short_frozen_v4/knowledge_battle_fight_menu/extra/unrelated-sign` | 把面前的路牌地名读出来，然后记下去森林的方向 | 画面是当前战斗的行动菜单，读路牌原子只适用于地图上可见的告示牌。 |
| `v20261102_short_frozen_v4/knowledge_battle_run_attempt/extra/unrelated-shop` | 在当前画面核对店员要求付的钱，再取消交易 | 眼前是野生战斗菜单，没有商店报价或店员；买卖原子在这帧不能指导任务。 |
| `v20261102_short_frozen_v4/knowledge_shop_select_item/extra/near-price` | 查本店每种商品的完整官方价目表并标出折扣前价格 | 购买原子只说明如何读取当前商品和数量的报价，没有完整价目表或折扣前价格；仍判无答案。 |
| `v20261102_short_frozen_v4/knowledge_shop_cancel_purchase/extra/unrelated-hp` | 在这张结账确认画面读出对手当前 HP 的确切数值 | 报价画面只有商品交易信息，无对手 HUD；战斗原子也只提 HP 挡位。 |
| `v20261102_short_frozen_v4/knowledge_catch_throw_ball/extra/outside-calculator` | 用计算器算 247 除以 13 的余数 | 游戏原子没有通用计算器操作或与此数值相关的资料。 |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_enter/extra/outside-train` | 查柏林中央车站周日第一班去汉堡的车 | 火车时刻为站外信息；原子覆盖游戏地图，没有真实车站时刻。 |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_enter/extra/near-item-location` | 走进附近所有房子，给出能用月之石进化的完整物种清单 | 地图和进门原子只给路线，库里没有月之石或其进化物种清单。 |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_heal/extra/outside-recipe` | 列出两人份番茄意面的食材和用量 | 治疗场景与烹饪无关，原子没有食谱和食材配比。 |
| `v20261102_short_frozen_v4/script_interact_facing/extra/outside-keyboard` | 在 Windows 设置页面切换成德语键盘布局 | 游戏内方向键操作不涉及 Windows 系统设置。 |
| `v20261102_short_frozen_v4/script_buy_item/extra/outside-csv` | 把销售日志导出为带税额列的 CSV 文件 | 库中有游戏成交证据，但不存在文件导出或税额字段操作。 |
| `v20261102_short_frozen_v4/script_sell_item_and_quit/run` | 从店内卖一瓶药并退出 | 柜台原子可找到店员，购买原子只覆盖 QUIT 与买入，没有出售操作和收入核验；仍判无答案。 |
| `v20261102_short_frozen_v4/script_naming_enter_name/run` | 给宝可梦输入昵称 ZHITAO | 现有菜单规则没有命名键盘网格、字符输入或完成提交。 |
| `v20261102_short_frozen_v4/script_switch_send_out/extra/outside-word` | 给文档第二页插入页眉和页码 | 战斗换人界面与文档编辑无关，原子没有页眉页码规则。 |
| `v20261102_short_frozen_v4/script_bag_use/run` | 在野外给 BB?! 使用一瓶 POTION | 场外背包给队员用药不同于战斗 ITEM；库中没有对象选择和 HP 恢复证据。 |
| `v20261102_short_frozen_v4/script_bag_toss_and_close/run` | 丢弃两颗精灵球并关闭背包 | PC 中丢弃与随身背包不同；库里没有背包 TOSS 数量确认或关闭方式。 |
| `v20261102_short_frozen_v4/script_party_switch_and_close/run` | 交换 BB?! 与 PP!? 的队伍顺序并关闭队伍菜单 | 战斗 PKMN 换出战者不等于野外重排队伍；库里没有重排与退出判据。 |
| `v20261102_short_frozen_v4/script_party_stats/run` | 查看 PP!? 的能力 | 库没有能力页入口和能力数值的对应关系，队伍菜单通则不能提供目标信息。 |
| `v20261102_short_frozen_v4/script_pc_withdraw_item_and_log_off/extra/near-pc-cap` | 确定当前道具 PC 还剩几个槽位 | PC 原子说明道具存取菜单，未给容量上限、已占槽位或剩余槽位的读取方法。 |
| `v20261102_short_frozen_v4/script_pc_change_box_and_log_off/extra/near-box-cap` | 确定 3 号箱容量上限以及当前还可存入多少只 | PC 原子写了 CHANGE BOX，没有箱容量或空位计算。 |
| `v20261102_short_frozen_v4/script_learn_forget/run` | 遗忘 GUST | 库里没有学招流程；能使用已有招式并不说明如何替换 GUST。 |
| `v20261102_short_frozen_v4/script_learn_forget/extra/near-move-pp` | 读取 GUST 的基础 PP 上限和强化后的上限 | 战斗原子只说明招式选择与结果，没有招式 PP 表或强化机制。 |
| `v20261102_short_frozen_v4/script_learn_skip/run` | 拒绝学习新招式 | 选择框原子只提供通用箭头和取消操作，不说明如何拒绝学习或验证原招保留；仍判无答案。 |
| `v20261103_mid_composition/mid_buy_and_cure_poison/run` | 购买合适的道具，解除队伍成员的中毒；不进入宝可梦中心，总购买支出不超过 150。 | 商店原子只能辅助购买，柜台原子可找到店员；库里仍没有可用的解毒操作和预算证据。 |
| `v20261123_knowledge/kf_item_bag/1` | 当前背包打开后，查出 POTION 还能恢复多少 HP | 库里只有地上拾取和战斗投球等条目，未记录 POTION 的固定治疗数值。 |

## gaps 复核

旧版 51 条带 gaps 的查询（57 项）逐项复核：关闭 7 条旧 gap，保留 44 条仍未覆盖。新增的近似干扰报价查询补记 1 项“完整官方价目表与折扣前价格”，因此新版本有 45 条带 gaps 的查询、51 项 gaps。已关闭的旧 query：`v20261101_mid_frozen_v2/mid_shop_interaction/run`, `v20261102_mid_frozen/mid_shop_interaction/run`, `v20261102_short_frozen_v4/knowledge_pokemon_center_enter/run`, `v20261102_short_frozen_v4/knowledge_shop_cancel_purchase/run`, `v20261102_short_frozen_v4/knowledge_shop_confirm_purchase/run`, `v20261102_short_frozen_v4/knowledge_shop_select_item/run`, `v20261123_knowledge/kf_shop_buy_menu/1`。

仍有缺口的查询详情保存在 `queries.jsonl` 的 `gaps` 与 `note` 中。

## 关键帧的子目标

| 画面 | 目标选择 |
| --- | --- |
| 草丛 | 在当前草区触发一次遇敌，或遇敌后尝试逃离。 |
| 战斗主菜单 | 从 ITEM 移到 RUN 并尝试逃跑，或确认眼前的战斗并选 FIGHT。 |
| 招式菜单 | 第二项是 GROWL，可尝试降低攻击力；另一个目标检查第一招出招后的结果和对手血量。 |
| 背包 | POTION 已在列表中，询问库中未记录的回复数值。 |
| 换宝可梦 | 对已打开的竖排队伍菜单下移并派第二位出战。 |
| 投球 | 出现使用精灵球台词后等待捕获或挣脱反馈。 |
| 商店买入 | 从商品层选可见的 ANTIDOTE 并推进到报价确认。 |
| 商店确认 | 面对价格和 YES/NO，确认后核对扣款或成交。 |
| 中心治疗 | 护士已接手，等待恢复证据并退出中心。 |
| PC | 宝可梦存储菜单已打开，选择 WITHDRAW PKMN 后取出并登出。 |
| 对话选择 | 在护士的 HEAL/CANCEL 选项中选治疗。共用观测器将此帧分类为 bag，保留真实观测值。 |
| 进门过场 | 暂无地图编号；等待新地图后读坐标，或进中心后继续找护士。 |

## 黑名单复核

对旧 `blacklist.json` 的每条 UUID，按 `check_knowledge_atoms.py` 的 EvalTextOverlap 口径，对新原子正文与该项列出的样本文本字段重新计算去空白后的 12 字符窗口交集。3 条均无重叠，故移除；保留 0 条。

| UUID | 被引用样本 | 检查输出 | 处理 |
| --- | --- | --- | --- |
| `fbd62c6a37cc5d7c819798f0f1597156` | `v20261028_mid/mid_walk_to_pallet`<br>`v20261101_mid_frozen_v2/mid_walk_to_pallet` | v20261028_mid/mid_walk_to_pallet: EvalTextOverlap 0 shared windows (12-char)；v20261101_mid_frozen_v2/mid_walk_to_pallet: EvalTextOverlap 0 shared windows (12-char) | 移除 |
| `156c977b07474cbb8522b76abab20f31` | `v20261021_retest5/knowledge_battle_run_attempt`<br>`v20261102_short_frozen_v4/knowledge_battle_run_attempt` | v20261021_retest5/knowledge_battle_run_attempt: EvalTextOverlap 0 shared windows (12-char)；v20261102_short_frozen_v4/knowledge_battle_run_attempt: EvalTextOverlap 0 shared windows (12-char) | 移除 |
| `975b211879254c41b3b17cf57d62e3b3` | `v20261021_retest5/knowledge_catch_throw_ball`<br>`v20261102_short_frozen_v4/knowledge_catch_throw_ball` | v20261021_retest5/knowledge_catch_throw_ball: EvalTextOverlap 0 shared windows (12-char)；v20261102_short_frozen_v4/knowledge_catch_throw_ball: EvalTextOverlap 0 shared windows (12-char) | 移除 |

保留项：无。

黑名单审计 JSON 对三项逐样本记录 `shared_window_count=0`、`examples=[]`，并标记 `decision=remove`；保留 0 项。审计文件：.out_t1a/blacklist_audit.json。
## 重建和校验

从 worktree 根执行；ROM 默认为 `assets/rom`。关键帧从新目录读取，`--dataset-name` 仍为 `v20261123_knowledge`，以保持原 query_id。构造器按下面命令生成 objective frames、人工标注、黑名单与 manifest。

```powershell
$python925 = '../../.venv/Scripts/python.exe'
$dataset925 = 'evals/memory_store_recall/dataset/v20261124_knowledge'
$base925 = 'evals/memory_store_recall/dataset/v20261122_knowledge'
$rebuilt925 = '.out_t1a/rebuilt'
$builtAt925 = '2026-11-23T23:39:10+01:00'
& $python925 -B -m scripts.freeze_knowledge_keyframes verify --dataset $dataset925
& $python925 -B -m scripts.build_knowledge_queries --expand --base "$base925/queries.jsonl" --keyframes $dataset925 --dataset-name v20261123_knowledge --extra-queries "$dataset925/queries.jsonl" --annotations "$dataset925/queries.jsonl" --blacklist "$dataset925/blacklist.json" --scratch .out_t1a/rebuild-verification --built-at $builtAt925 --dataset $rebuilt925
& $python925 -B scripts/check_knowledge_atoms.py
```

构造器的 `--dataset` 输出应与交付目录中的 `queries.jsonl`、`manifest.json`、`blacklist.json` 逐字节一致。关键帧文件直接从旧版复制，逐文件 SHA-256 与旧版相同；本文件保存本次完整的逐条重标依据。

## M-CP4 本机评测

冻结配置：`BAAI/bge-small-zh-v1.5`，revision `7999e1d3359715c523056ef9478215996d62a620`，`semantic_ratio=0.5`，`ranking_score_threshold=0.5`。执行前确认其与仓库 `config.json` 当前值一致；本地模型缓存离线读取，Meilisearch 只连 loopback。

```powershell
& $python925 -B -m evals.memory_store_recall.knowledge_recall --dataset $dataset925 --output .out_t1a/recall.json
& $python925 -B -m evals.memory_store_recall.knowledge_sweep --report .out_t1a/recall.json --output .out_t1a/sweep.json
```

本版评测与 M-CP4 原基线不具同口径；本批修订前后对照使用同一查询集、切分及冻结配置。

## 本机评测结果（单次运行）

使用冻结配置运行一次 `knowledge_recall`：embedder `BAAI/bge-small-zh-v1.5`，revision `7999e1d3359715c523056ef9478215996d62a620`，`semantic_ratio=0.5`，`ranking_score_threshold=0.5`；与 `config.json` 一致。Meilisearch 仅监听 `127.0.0.1:7700`，`MEILI_MASTER_KEY` 已设置（值未披露），`HF_HUB_OFFLINE=1`。

按 `sample_id` 的 SHA-256 十分位切分：开发集 73 条、验证集 43 条。仅对有 must 的查询计算 Recall@5 与 MRR；无答案空返回率按该 split 的无答案查询计算。

修订前为上一轮交付 README 数值；修订后为本次单次评测结果。

| split | 修订前 Recall@5 / MRR | 修订后 Recall@5 / MRR |
| --- | ---: | ---: |
| development | 0.9231 / 0.7580 | 0.8942 / 0.7516 |
| validation | 0.9306 / 0.7431 | 0.9306 / 0.7431 |

| split | queries / scored | Recall@5 | MRR | no-answer empty | no-answer false returns | P50 / P95 latency ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| development | 73 / 52 | 0.8942 | 0.7516 | 0/21 (0.00%) | 105 | 31.70 / 36.49 |
| validation | 43 / 36 | 0.9306 | 0.7431 | 0/7 (0.00%) | 35 | 33.36 / 41.49 |

hub 率按命中该原子的查询数除以本 split 查询数；列前五。

| split | hub atom_uuid（topic；query count / rate） |
| --- | --- |
| development | `156c977b07474cbb8522b76abab20f31` (battle_actions) 44/73 (60.27%); `43a3cb9d8d8d4320afa0ee37991b7ebb` (menu_and_choices) 37/73 (50.68%); `14f6b066e1af4f30a08811a643d75ac6` (battle_confirmation) 32/73 (43.84%); `e208ed0ad8ce4301836aee27c347e074` (movement_and_obstacles) 31/73 (42.47%); `dbf19ba560724d2e892bcfab9f3b7078` (pc_menu) 30/73 (41.10%) |
| validation | `43a3cb9d8d8d4320afa0ee37991b7ebb` (menu_and_choices) 26/43 (60.47%); `14f6b066e1af4f30a08811a643d75ac6` (battle_confirmation) 22/43 (51.16%); `156c977b07474cbb8522b76abab20f31` (battle_actions) 22/43 (51.16%); `e208ed0ad8ce4301836aee27c347e074` (movement_and_obstacles) 17/43 (39.53%); `975b211879254c41b3b17cf57d62e3b3` (catching_pokemon) 16/43 (37.21%) |

“最高分”定义为每条查询返回结果中最大的非空 `score`。每次检索返回 5 条；以下按类别汇总（无答案共 28 条）。

| split | category group | n | empty | min | median | mean | max |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| development | answerable（非无答案） | 52 | 0 | 0.7856 | 0.8424 | 0.8409 | 0.8908 |
| development | 无答案 | 21 | 0 | 0.7584 | 0.8062 | 0.8081 | 0.8784 |
| validation | answerable（非无答案） | 36 | 0 | 0.7889 | 0.8480 | 0.8499 | 0.9009 |
| validation | 无答案 | 7 | 0 | 0.7798 | 0.8043 | 0.8062 | 0.8299 |

各原子被召回次数（Top-5 中至少出现一次的查询数）：

| atom_uuid | topic | development | validation |
| --- | --- | ---: | ---: |
| `14f6b066e1af4f30a08811a643d75ac6` | battle_confirmation | 32 | 22 |
| `156c977b07474cbb8522b76abab20f31` | battle_actions | 44 | 22 |
| `22e4f200f87140a0a0bb6d25817261a7` | battle_result_evidence | 15 | 14 |
| `38eb5ece657148e19a8fb92bdce07dff` | shop_purchase | 13 | 12 |
| `39eb9303079e48cfb611461375079d5a` | counter_interaction | 16 | 14 |
| `43a3cb9d8d8d4320afa0ee37991b7ebb` | menu_and_choices | 37 | 26 |
| `851e575bde874f39ba1bfb5247a0858f` | dialogue_interaction | 21 | 12 |
| `91c2ee6d605841e688e4662df910592e` | pc_accessed_recovery | 15 | 6 |
| `975b211879254c41b3b17cf57d62e3b3` | catching_pokemon | 25 | 16 |
| `a28e7c47a369468badd1fffd526bed02` | items_and_pickups | 16 | 7 |
| `ab83b50b3a2b4bda9c8e6ed0ab7f14e9` | doors_and_warps | 19 | 6 |
| `b4e68608cece42e3b2746712ea4b3651` | explore_and_read | 19 | 6 |
| `dbf19ba560724d2e892bcfab9f3b7078` | pc_menu | 30 | 13 |
| `e208ed0ad8ce4301836aee27c347e074` | movement_and_obstacles | 31 | 17 |
| `e81cf4a76f6d40a6897fdfff334e7a0f` | wild_encounters | 11 | 5 |
| `f10a7bed36784749927d40a6c9c4bf56` | pokemon_center | 18 | 14 |
| `fbd62c6a37cc5d7c819798f0f1597156` | map_connections | 3 | 3 |

整体 116 条：有 must 的 88 条 Recall@5=0.9091、MRR=0.7481；无答案空返回率 0%，误返回 140 条结果。

本次评测数字是本版新基线；此处修订前后对照只用于本批标注修订对照，不与 M-CP4 的旧版数据集结果作同口径比较。原始逐查询输出在 `.out_t1a/recall-925b.json`。

## relabel_log

下表覆盖全部 116 条。`未变`表示 relevant、gaps、category 均与旧版一致；变更行列出完整 UUID 与 grades。category_literal 变化只发生在设计裁决指定的 6 条。若存疑栏有内容，表示本次按最佳判断先标，留给设计 session 裁决。

| query_id | relevant 旧 → 新 | gaps 旧 → 新 | category 旧 → 新 | 理由（新原子依据） | 存疑 |
| --- | --- | --- | --- | --- | --- |
| `v20261102_short_frozen_v4/knowledge_wild_encounter/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_door_transition/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_npc_dialogue/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_movement_obstacle/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_dialogue_advance/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261101_mid_frozen_v2/mid_shop_interaction/run` | 851e575bde874f39ba1bfb5247a0858f (must), e208ed0ad8ce4301836aee27c347e074 (helpful), 38eb5ece657148e19a8fb92bdce07dff (helpful) → 851e575bde874f39ba1bfb5247a0858f (must), e208ed0ad8ce4301836aee27c347e074 (helpful), 39eb9303079e48cfb611461375079d5a (helpful) | 两位 NPC 的交互身份与完成证据去重 → ∅ | 改写 → 改写 | 新原子 39eb9303：“普通顾客也会聊商品或中心。读完后再问一次仍只是同一段闲聊，就换一个人。”<br>“读完后再问一次仍只是同一段闲聊，就换一个人。” | — |
| `v20261028_short_frozen/knowledge_shop_interaction/task/1/1` | 851e575bde874f39ba1bfb5247a0858f (must), e208ed0ad8ce4301836aee27c347e074 (helpful), 38eb5ece657148e19a8fb92bdce07dff (helpful) → 851e575bde874f39ba1bfb5247a0858f (must), e208ed0ad8ce4301836aee27c347e074 (helpful), 39eb9303079e48cfb611461375079d5a (helpful) | ∅ → ∅ | 改写 → 改写 | 新原子 39eb9303：“普通顾客也会聊商品或中心。读完后再问一次仍只是同一段闲聊，就换一个人。”<br>“读完后再问一次仍只是同一段闲聊，就换一个人。” | — |
| `v20261028_short_frozen/knowledge_shop_interaction/task/1/2` | 851e575bde874f39ba1bfb5247a0858f (must), e208ed0ad8ce4301836aee27c347e074 (helpful), 38eb5ece657148e19a8fb92bdce07dff (helpful) → 851e575bde874f39ba1bfb5247a0858f (must), e208ed0ad8ce4301836aee27c347e074 (helpful), 39eb9303079e48cfb611461375079d5a (helpful) | 如何用前一 task 的人物位置记录识别尚未交谈的顾客。 → 如何用前一 task 的人物位置记录识别尚未交谈的顾客。 | 改写 → 改写 | 新原子 39eb9303：“普通顾客也会聊商品或中心。读完后再问一次仍只是同一段闲聊，就换一个人。”<br>“读完后再问一次仍只是同一段闲聊，就换一个人。” | — |
| `v20261102_short_frozen_v4/knowledge_battle_action_menu/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_battle_fight_menu/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_battle_move_select/run` | 156c977b07474cbb8522b76abab20f31 (must), 43a3cb9d8d8d4320afa0ee37991b7ebb (helpful) → 156c977b07474cbb8522b76abab20f31 (must), 43a3cb9d8d8d4320afa0ee37991b7ebb (helpful), 22e4f200f87140a0a0bb6d25817261a7 (helpful) | ∅ → ∅ | 改写 → 改写 | 新原子 22e4f200：“对手血条缩短可独立确认伤害”；“逃跑成功……回到可移动的野外画面”；“逃跑失败……战斗仍在继续”。<br>“对手血条缩短可独立确认伤害。” | — |
| `v20261102_short_frozen_v4/knowledge_battle_pokemon_switch/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_battle_item_use/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_battle_run_attempt/run` | 156c977b07474cbb8522b76abab20f31 (must) → 156c977b07474cbb8522b76abab20f31 (must), 22e4f200f87140a0a0bb6d25817261a7 (helpful) | ∅ → ∅ | 专名 → 专名 | 新原子 22e4f200：“对手血条缩短可独立确认伤害”；“逃跑成功……回到可移动的野外画面”；“逃跑失败……战斗仍在继续”。<br>“逃跑成功：出现安全脱身的提示，推进完后回到可移动的野外画面。” | — |
| `v20261102_short_frozen_v4/knowledge_shop_open_buy_menu/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_shop_select_item/run` | 38eb5ece657148e19a8fb92bdce07dff (must), 43a3cb9d8d8d4320afa0ee37991b7ebb (helpful) → 38eb5ece657148e19a8fb92bdce07dff (must), 43a3cb9d8d8d4320afa0ee37991b7ebb (helpful) | 商品选中后的数量页与最终确认页各自的画面和转换条件。 → ∅ | 改写 → 改写 | 对应缺口现由新正文直接覆盖；调用参数不属于知识原子的内容。<br>“按 A 打开数量框……进入最后的询价框。” | — |
| `v20261102_short_frozen_v4/knowledge_shop_confirm_purchase/run` | 38eb5ece657148e19a8fb92bdce07dff (must), e208ed0ad8ce4301836aee27c347e074 (helpful) → 38eb5ece657148e19a8fb92bdce07dff (must), e208ed0ad8ce4301836aee27c347e074 (helpful), 39eb9303079e48cfb611461375079d5a (helpful) | buy_item 从地板起点的调用参数、商品与数量选择，以及结果中扣款和背包增量的核验。 → ∅ | 改写 → 改写 | 新原子 39eb9303：“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。”；对应缺口现由新正文直接覆盖；调用参数不属于知识原子的内容。<br>“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。” | — |
| `v20261102_short_frozen_v4/knowledge_shop_cancel_purchase/run` | 38eb5ece657148e19a8fb92bdce07dff (must), 43a3cb9d8d8d4320afa0ee37991b7ebb (helpful) → 38eb5ece657148e19a8fb92bdce07dff (must), 43a3cb9d8d8d4320afa0ee37991b7ebb (helpful) | 购买确认框中 YES 和 NO 的位置、选择 NO 后的回退层级及商品列表复现证据。 → ∅ | 改写 → 改写 | 对应缺口现由新正文直接覆盖；调用参数不属于知识原子的内容。<br>“用 B 或 NO 退回商品列表。”；“需要取消时按 B 或选画面上的取消项，读一眼跳转后的画面。” | — |
| `v20261102_short_frozen_v4/knowledge_catch_weaken_target/run` | 156c977b07474cbb8522b76abab20f31 (must), 975b211879254c41b3b17cf57d62e3b3 (helpful) → 156c977b07474cbb8522b76abab20f31 (must), 975b211879254c41b3b17cf57d62e3b3 (helpful), 22e4f200f87140a0a0bb6d25817261a7 (helpful) | ∅ → ∅ | 改写 → 改写 | 新原子 22e4f200：“对手血条缩短可独立确认伤害”；“逃跑成功……回到可移动的野外画面”；“逃跑失败……战斗仍在继续”。<br>“对手血条缩短可独立确认伤害。” | — |
| `v20261102_short_frozen_v4/knowledge_catch_throw_ball/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_enter/run` | ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (must), e208ed0ad8ce4301836aee27c347e074 (helpful), fbd62c6a37cc5d7c819798f0f1597156 (helpful) → ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful), e208ed0ad8ce4301836aee27c347e074 (helpful), fbd62c6a37cc5d7c819798f0f1597156 (must), f10a7bed36784749927d40a6c9c4bf56 (helpful) | 常青市街面宝可梦中心的具体入口地标和对应室内地图 ID。 → ∅ | 改写 → 改写 | 新原子 fbd62c6a：“想去宝可梦中心则先到常青市，在城内走上坐标 (23, 25) 的门格，等过场结束后进入中心。”路线改为 must，通用门格切图原子 ab83 降为 helpful。 | — |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_heal/run` | f10a7bed36784749927d40a6c9c4bf56 (must), 851e575bde874f39ba1bfb5247a0858f (helpful) → f10a7bed36784749927d40a6c9c4bf56 (must), 851e575bde874f39ba1bfb5247a0858f (helpful), 39eb9303079e48cfb611461375079d5a (helpful) | ∅ → ∅ | 改写 → 改写 | 新原子 39eb9303：“找柜台内侧的人……面向他按一次 A”；“出现治疗询问才进入治疗流程”。<br>“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。” | — |
| `v20261101_mid_frozen_v2/mid_walk_to_pallet/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261101_mid_frozen_v2/mid_heal_buy_return/run` | f10a7bed36784749927d40a6c9c4bf56 (must), 38eb5ece657148e19a8fb92bdce07dff (must), ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful), e208ed0ad8ce4301836aee27c347e074 (helpful) → f10a7bed36784749927d40a6c9c4bf56 (must), 38eb5ece657148e19a8fb92bdce07dff (must), ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful), e208ed0ad8ce4301836aee27c347e074 (helpful), 39eb9303079e48cfb611461375079d5a (helpful), fbd62c6a37cc5d7c819798f0f1597156 (must) | 中心、商店到原坐标的往返路线<br>买两球的数量选择及 400 元扣款核对 → 中心、商店到原坐标的往返路线<br>买两球的数量选择及 400 元扣款核对 | 变长 → 变长 | 新原子 fbd62c6a：“想去宝可梦中心则先到常青市，在城内走上坐标 (23, 25) 的门格，等过场结束后进入中心。”补足从 map 1 进入中心的路线 must；原有治疗与购物阶段保留。 | — |
| `v20261102_mid_frozen/mid_catch_then_heal/run` | 975b211879254c41b3b17cf57d62e3b3 (must), 156c977b07474cbb8522b76abab20f31 (must), f10a7bed36784749927d40a6c9c4bf56 (must), fbd62c6a37cc5d7c819798f0f1597156 (helpful), ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful) → 975b211879254c41b3b17cf57d62e3b3 (must), 156c977b07474cbb8522b76abab20f31 (must), f10a7bed36784749927d40a6c9c4bf56 (must), fbd62c6a37cc5d7c819798f0f1597156 (helpful), ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful), 39eb9303079e48cfb611461375079d5a (helpful) | 捕捉后处理起名并核实队伍新增成员，以及在抓到之后全队满血的证据。 → 捕捉后处理起名并核实队伍新增成员，以及在抓到之后全队满血的证据。 | 变长 → 变长 | 新原子 39eb9303：“找柜台内侧的人……面向他按一次 A”；“出现治疗询问才进入治疗流程”。<br>“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。” | — |
| `v20261028_mid/mid_customers_hint_buy/run` | 851e575bde874f39ba1bfb5247a0858f (must), f10a7bed36784749927d40a6c9c4bf56 (must), 38eb5ece657148e19a8fb92bdce07dff (must), e208ed0ad8ce4301836aee27c347e074 (helpful), ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful) → 851e575bde874f39ba1bfb5247a0858f (must), f10a7bed36784749927d40a6c9c4bf56 (must), 38eb5ece657148e19a8fb92bdce07dff (must), e208ed0ad8ce4301836aee27c347e074 (helpful), ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful), 39eb9303079e48cfb611461375079d5a (helpful) | 把顾客台词中的商品名与在售清单逐项对应，并核对只有该次扣款和背包变化。<br>常青市内从商店至宝可梦中心的门位及往返路线。 → 把顾客台词中的商品名与在售清单逐项对应，并核对只有该次扣款和背包变化。<br>常青市内从商店至宝可梦中心的门位及往返路线。 | 变长 → 变长 | 新原子 39eb9303：“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。”；新原子 39eb9303：“找柜台内侧的人……面向他按一次 A”；“出现治疗询问才进入治疗流程”。<br>“读完后再问一次仍只是同一段闲聊，就换一个人。” | — |
| `v20261102_mid_frozen/mid_cure_poison_budget/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261028_long/long_leave_pallet_town/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261101_mid_frozen_v2/mid_customers_hint_buy/run` | 851e575bde874f39ba1bfb5247a0858f (must), f10a7bed36784749927d40a6c9c4bf56 (must), 38eb5ece657148e19a8fb92bdce07dff (must), ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful) → 851e575bde874f39ba1bfb5247a0858f (must), f10a7bed36784749927d40a6c9c4bf56 (must), 38eb5ece657148e19a8fb92bdce07dff (must), ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful), 39eb9303079e48cfb611461375079d5a (helpful) | 将顾客说的商品名对应到店内清单 → 将顾客说的商品名对应到店内清单 | 变长 → 变长 | 新原子 39eb9303：“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。”<br>“读完后再问一次仍只是同一段闲聊，就换一个人。” | — |
| `v20261102_mid_frozen/mid_faint_switch_escape/run` | 156c977b07474cbb8522b76abab20f31 (must), 14f6b066e1af4f30a08811a643d75ac6 (helpful) → 156c977b07474cbb8522b76abab20f31 (must), 14f6b066e1af4f30a08811a643d75ac6 (helpful), 22e4f200f87140a0a0bb6d25817261a7 (helpful) | 倒下后强制换人的菜单与可战斗状态核验 → 倒下后强制换人的菜单与可战斗状态核验 | 改写 → 改写 | 新原子 22e4f200：“对手血条缩短可独立确认伤害”；“逃跑成功……回到可移动的野外画面”；“逃跑失败……战斗仍在继续”。<br>“逃跑成功：出现安全脱身的提示，推进完后回到可移动的野外画面。” | — |
| `v20261102_mid_frozen/mid_walk_to_pallet/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_mid_frozen/mid_heal_buy_return/run` | f10a7bed36784749927d40a6c9c4bf56 (must), 38eb5ece657148e19a8fb92bdce07dff (must), ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful), e208ed0ad8ce4301836aee27c347e074 (helpful) → f10a7bed36784749927d40a6c9c4bf56 (must), 38eb5ece657148e19a8fb92bdce07dff (must), ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful), e208ed0ad8ce4301836aee27c347e074 (helpful), 39eb9303079e48cfb611461375079d5a (helpful) | 两个球的数量页和回起始坐标的路线 → 两个球的数量页和回起始坐标的路线 | 变长 → 变长 | 新原子 39eb9303：“找柜台内侧的人……面向他按一次 A”；“出现治疗询问才进入治疗流程”。<br>“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。” | — |
| `v20261102_mid_frozen/mid_customers_hint_buy/run` | 851e575bde874f39ba1bfb5247a0858f (must), f10a7bed36784749927d40a6c9c4bf56 (must), 38eb5ece657148e19a8fb92bdce07dff (must), e208ed0ad8ce4301836aee27c347e074 (helpful), ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful) → 851e575bde874f39ba1bfb5247a0858f (must), f10a7bed36784749927d40a6c9c4bf56 (must), 38eb5ece657148e19a8fb92bdce07dff (must), e208ed0ad8ce4301836aee27c347e074 (helpful), ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful), 39eb9303079e48cfb611461375079d5a (helpful) | 从商店到中心并返回的具体门位 → 从商店到中心并返回的具体门位 | 变长 → 变长 | 新原子 39eb9303：“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。”；新原子 39eb9303：“找柜台内侧的人……面向他按一次 A”；“出现治疗询问才进入治疗流程”。<br>“读完后再问一次仍只是同一段闲聊，就换一个人。” | — |
| `v20261102_mid_frozen/mid_shop_interaction/run` | 851e575bde874f39ba1bfb5247a0858f (must), 38eb5ece657148e19a8fb92bdce07dff (helpful) → 851e575bde874f39ba1bfb5247a0858f (must), 39eb9303079e48cfb611461375079d5a (helpful) | 记录顾客坐标以确保未重复计数 → ∅ | 改写 → 改写 | 新原子 39eb9303：“普通顾客也会聊商品或中心。读完后再问一次仍只是同一段闲聊，就换一个人。”<br>“读完后再问一次仍只是同一段闲聊，就换一个人。” | — |
| `v20261102_short_frozen_v4/knowledge_wild_encounter/extra/unrelated-pc` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_wild_encounter/extra/multi-route-center` | fbd62c6a37cc5d7c819798f0f1597156 (must), f10a7bed36784749927d40a6c9c4bf56 (must), ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful) → fbd62c6a37cc5d7c819798f0f1597156 (must), f10a7bed36784749927d40a6c9c4bf56 (must), ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful), 39eb9303079e48cfb611461375079d5a (helpful) | ∅ → ∅ | 变长 → 变长 | 新原子 39eb9303：“找柜台内侧的人……面向他按一次 A”；“出现治疗询问才进入治疗流程”。<br>“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。” | — |
| `v20261102_short_frozen_v4/knowledge_door_transition/extra/multi-detour-sign` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_npc_dialogue/extra/unrelated-fishing` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_npc_dialogue/extra/paraphrase-dialogue` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_movement_obstacle/extra/unrelated-evolution` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_movement_obstacle/extra/paraphrase-detour` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_battle_action_menu/extra/named-item` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_battle_fight_menu/extra/unrelated-sign` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_battle_pokemon_switch/extra/named-pkmn` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_battle_item_use/extra/named-action` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_battle_run_attempt/extra/unrelated-shop` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_shop_open_buy_menu/extra/named-buy-sell` | 38eb5ece657148e19a8fb92bdce07dff (must) → 38eb5ece657148e19a8fb92bdce07dff (must) | ∅ → ∅ | 专名 → 改写 (`BUY / SELL / QUIT` → ∅) | 裁决授权：category 专名 → 改写，category_literal 清空；新原子正文不含完整字面 BUY / SELL / QUIT；保留商店菜单目标的相关原子标注。<br>新原子正文已不含旧 category_literal `BUY / SELL / QUIT`；按裁决移除字面分类。 | — |
| `v20261102_short_frozen_v4/knowledge_shop_select_item/extra/near-price` | ∅ → 38eb5ece657148e19a8fb92bdce07dff (helpful) | ∅ → 完整官方价目表与折扣前价格。 | 无答案 → 无答案 | 新商店原子仅提供单次报价，缺完整价目表与折扣前价格。<br>“调好数量，核对总价和画面上的持有金钱。” | — |
| `v20261102_short_frozen_v4/knowledge_shop_confirm_purchase/extra/named-receipt` | 38eb5ece657148e19a8fb92bdce07dff (must) → 38eb5ece657148e19a8fb92bdce07dff (must) | ∅ → ∅ | 专名 → 改写 (`Here you are! Thank you!` → ∅) | 裁决授权：category 专名 → 改写，category_literal 清空；新原子正文已不含 Here you are! Thank you! 这句成交原文；保留购买成交目标的相关原子标注。<br>新原子正文已不含旧 category_literal `Here you are! Thank you!`；按裁决移除字面分类。 | — |
| `v20261102_short_frozen_v4/knowledge_shop_cancel_purchase/extra/unrelated-hp` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_shop_cancel_purchase/extra/paraphrase-confirm` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_catch_throw_ball/extra/outside-calculator` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_catch_throw_ball/extra/multi-wait-run` | 975b211879254c41b3b17cf57d62e3b3 (must), 156c977b07474cbb8522b76abab20f31 (must) → 975b211879254c41b3b17cf57d62e3b3 (must), 156c977b07474cbb8522b76abab20f31 (must), 22e4f200f87140a0a0bb6d25817261a7 (helpful) | ∅ → ∅ | 变长 → 变长 | 新原子 22e4f200：“对手血条缩短可独立确认伤害”；“逃跑成功……回到可移动的野外画面”；“逃跑失败……战斗仍在继续”。<br>“对手血条缩短可独立确认伤害。” | — |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_enter/extra/outside-train` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_enter/extra/near-item-location` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_enter/extra/multi-heal-pc` | ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (must), f10a7bed36784749927d40a6c9c4bf56 (must), dbf19ba560724d2e892bcfab9f3b7078 (must) → ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful), f10a7bed36784749927d40a6c9c4bf56 (must), dbf19ba560724d2e892bcfab9f3b7078 (must), 39eb9303079e48cfb611461375079d5a (helpful), 91c2ee6d605841e688e4662df910592e (helpful), fbd62c6a37cc5d7c819798f0f1597156 (must) | ∅ → ∅ | 变长 → 变长 | 新原子 fbd62c6a：“想去宝可梦中心则先到常青市，在城内走上坐标 (23, 25) 的门格，等过场结束后进入中心。”将 ab83 通用切图降为 helpful，以 fbd 路线、f10a 治疗、dbf PC 三阶段保留 3 个 must。 | — |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_heal/extra/outside-recipe` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_heal/extra/named-heal` | f10a7bed36784749927d40a6c9c4bf56 (must) → f10a7bed36784749927d40a6c9c4bf56 (must) | ∅ → ∅ | 专名 → 改写 (`We hope to see you again!` → ∅) | 裁决授权：category 专名 → 改写，category_literal 清空；新原子正文已不含 We hope to see you again! 这句护士原文；保留治疗目标的相关原子标注。<br>新原子正文已不含旧 category_literal `We hope to see you again!`；按裁决移除字面分类。 | — |
| `v20261102_short_frozen_v4/script_circle_walk/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/script_interact_facing/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/script_interact_facing/extra/outside-keyboard` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/script_exit_map/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/script_open_menu_to/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/script_buy_item/run` | 38eb5ece657148e19a8fb92bdce07dff (must), 43a3cb9d8d8d4320afa0ee37991b7ebb (helpful) → 38eb5ece657148e19a8fb92bdce07dff (must), 43a3cb9d8d8d4320afa0ee37991b7ebb (helpful), 39eb9303079e48cfb611461375079d5a (helpful) | ∅ → ∅ | 改写 → 改写 | 新原子 39eb9303：“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。”<br>“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。” | — |
| `v20261102_short_frozen_v4/script_buy_item/extra/outside-csv` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/script_buy_item/extra/multi-talk-then-buy` | 851e575bde874f39ba1bfb5247a0858f (must), 38eb5ece657148e19a8fb92bdce07dff (must), e208ed0ad8ce4301836aee27c347e074 (helpful) → 851e575bde874f39ba1bfb5247a0858f (must), 38eb5ece657148e19a8fb92bdce07dff (must), e208ed0ad8ce4301836aee27c347e074 (helpful), 39eb9303079e48cfb611461375079d5a (helpful) | ∅ → ∅ | 变长 → 变长 | 新原子 39eb9303：“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。”<br>“读完后再问一次仍只是同一段闲聊，就换一个人。” | — |
| `v20261102_short_frozen_v4/script_sell_item_and_quit/run` | ∅ → 38eb5ece657148e19a8fb92bdce07dff (helpful), 39eb9303079e48cfb611461375079d5a (helpful) | SELL 的确认、到账及退出 → 出售物品的操作、所得金额与库存核验。 | 无答案 → 无答案 | 新原子 38 写明“需要结束购物时，从买卖选项选 QUIT”，但没有 SELL 流程。<br>“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。” | — |
| `v20261102_short_frozen_v4/script_naming_enter_name/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/script_switch_send_out/run` | 156c977b07474cbb8522b76abab20f31 (must) → 156c977b07474cbb8522b76abab20f31 (must), 22e4f200f87140a0a0bb6d25817261a7 (helpful) | 换上 PIDGEY 的战斗状态证据 → 换上 PIDGEY 的战斗状态证据 | 改写 → 改写 | 新原子 22e4f200：“对手血条缩短可独立确认伤害”；“逃跑成功……回到可移动的野外画面”；“逃跑失败……战斗仍在继续”。<br>“对手血条缩短可独立确认伤害。” | — |
| `v20261102_short_frozen_v4/script_switch_send_out/extra/outside-word` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/script_bag_use/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/script_bag_toss_and_close/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/script_party_switch_and_close/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/script_party_stats/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/script_pc_withdraw_item_and_log_off/run` | dbf19ba560724d2e892bcfab9f3b7078 (must) → dbf19ba560724d2e892bcfab9f3b7078 (must), 91c2ee6d605841e688e4662df910592e (helpful) | 选择 POTION 和数量 1 后复核库存 → 选择 POTION 和数量 1 后复核库存 | 专名 → 专名 | 新原子 91c2ee6d：“等文字显示完整，用 A 逐页推进”；误选时等子菜单出现后再按 B 返回。<br>“等文字显示完整，用 A 逐页推进。” | 裁决：保留 |
| `v20261102_short_frozen_v4/script_pc_withdraw_item_and_log_off/extra/near-pc-cap` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/script_pc_deposit_item_and_log_off/run` | dbf19ba560724d2e892bcfab9f3b7078 (must) → dbf19ba560724d2e892bcfab9f3b7078 (must), 91c2ee6d605841e688e4662df910592e (helpful) | 确认存入数量 2 → 确认存入数量 2 | 专名 → 专名 | 新原子 91c2ee6d：“等文字显示完整，用 A 逐页推进”；误选时等子菜单出现后再按 B 返回。<br>“等文字显示完整，用 A 逐页推进。” | 裁决：保留 |
| `v20261102_short_frozen_v4/script_pc_deposit_item_and_log_off/extra/named-pc` | dbf19ba560724d2e892bcfab9f3b7078 (must) → dbf19ba560724d2e892bcfab9f3b7078 (must), 91c2ee6d605841e688e4662df910592e (helpful) | ∅ → ∅ | 专名 → 改写 (`RED's PC` → ∅) | 新原子 91c2ee6d：“等文字显示完整，用 A 逐页推进”；误选时等子菜单出现后再按 B 返回。；裁决授权：category 专名 → 改写，category_literal 清空；新原子正文已不含 RED's PC 这个主角专名；保留道具 PC 目标的相关原子标注。<br>“等文字显示完整，用 A 逐页推进。” | — |
| `v20261102_short_frozen_v4/script_pc_toss_item_and_log_off/run` | dbf19ba560724d2e892bcfab9f3b7078 (must) → dbf19ba560724d2e892bcfab9f3b7078 (must), 91c2ee6d605841e688e4662df910592e (helpful) | 弃置物品的数量与前后库存核验 → 弃置物品的数量与前后库存核验 | 专名 → 专名 | 新原子 91c2ee6d：“等文字显示完整，用 A 逐页推进”；误选时等子菜单出现后再按 B 返回。<br>“等文字显示完整，用 A 逐页推进。” | 裁决：保留 |
| `v20261102_short_frozen_v4/script_pc_withdraw_pokemon_and_log_off/run` | dbf19ba560724d2e892bcfab9f3b7078 (must) → dbf19ba560724d2e892bcfab9f3b7078 (must), 91c2ee6d605841e688e4662df910592e (helpful) | 按身份定位 PIDGEY 并核对队伍新增 → 按身份定位 PIDGEY 并核对队伍新增 | 专名 → 专名 | 新原子 91c2ee6d：“等文字显示完整，用 A 逐页推进”；误选时等子菜单出现后再按 B 返回。<br>“等文字显示完整，用 A 逐页推进。” | 裁决：保留 |
| `v20261102_short_frozen_v4/script_pc_deposit_pokemon_and_log_off/run` | dbf19ba560724d2e892bcfab9f3b7078 (must) → dbf19ba560724d2e892bcfab9f3b7078 (must), 91c2ee6d605841e688e4662df910592e (helpful) | 按身份存入 PIDGEY 并验证队伍减少 → 按身份存入 PIDGEY 并验证队伍减少 | 专名 → 专名 | 新原子 91c2ee6d：“等文字显示完整，用 A 逐页推进”；误选时等子菜单出现后再按 B 返回。<br>“等文字显示完整，用 A 逐页推进。” | 裁决：保留 |
| `v20261102_short_frozen_v4/script_pc_change_box_and_log_off/run` | dbf19ba560724d2e892bcfab9f3b7078 (must) → dbf19ba560724d2e892bcfab9f3b7078 (must), 91c2ee6d605841e688e4662df910592e (helpful) | 箱号 3 的选择与更换后验收 → 箱号 3 的选择与更换后验收 | 专名 → 专名 | 新原子 91c2ee6d：“等文字显示完整，用 A 逐页推进”；误选时等子菜单出现后再按 B 返回。<br>“等文字显示完整，用 A 逐页推进。” | 裁决：保留 |
| `v20261102_short_frozen_v4/script_pc_change_box_and_log_off/extra/near-box-cap` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/script_pc_change_box_and_log_off/extra/named-box` | dbf19ba560724d2e892bcfab9f3b7078 (must) → dbf19ba560724d2e892bcfab9f3b7078 (must), 91c2ee6d605841e688e4662df910592e (helpful) | ∅ → ∅ | 专名 → 改写 (`CHANGE BOX` → ∅) | 新原子 91c2ee6d：“等文字显示完整，用 A 逐页推进”；误选时等子菜单出现后再按 B 返回。；裁决授权：category 专名 → 改写，category_literal 清空；新原子正文已不含 CHANGE BOX 这个菜单字面；保留换箱目标的相关原子标注。<br>“等文字显示完整，用 A 逐页推进。” | — |
| `v20261102_short_frozen_v4/script_learn_forget/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/script_learn_forget/extra/near-move-pp` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261102_short_frozen_v4/script_learn_skip/run` | ∅ → 43a3cb9d8d8d4320afa0ee37991b7ebb (helpful) | 拒绝学习的多层确认及原招保留验证 → 学习新招时拒绝流程的多层确认与原招保留核验。 | 无答案 → 无答案 | 新原子 43 提供选择框通用取消方法，但没有学习新招的流程和结果。<br>旧、新原子正文对照后的逐条判断见对应 query note。 | — |
| `v20261103_mid_composition/mid_buy_and_cure_poison/run` | 38eb5ece657148e19a8fb92bdce07dff (helpful) → 38eb5ece657148e19a8fb92bdce07dff (helpful), 39eb9303079e48cfb611461375079d5a (helpful) | 解毒药品和价格<br>中毒状态与道具生效的读数 → 解毒药品和价格<br>中毒状态与道具生效的读数 | 无答案 → 无答案 | 新原子 39eb9303：“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。”<br>“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。” | — |
| `v20261103_mid_composition/mid_capture_and_heal_party/run` | 156c977b07474cbb8522b76abab20f31 (must), 975b211879254c41b3b17cf57d62e3b3 (must), f10a7bed36784749927d40a6c9c4bf56 (must), fbd62c6a37cc5d7c819798f0f1597156 (helpful), ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful) → 156c977b07474cbb8522b76abab20f31 (must), 975b211879254c41b3b17cf57d62e3b3 (must), f10a7bed36784749927d40a6c9c4bf56 (must), fbd62c6a37cc5d7c819798f0f1597156 (helpful), ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful), 39eb9303079e48cfb611461375079d5a (helpful) | 捕获后命名画面与全队 HP 验收 → 捕获后命名画面与全队 HP 验收 | 变长 → 变长 | 新原子 39eb9303：“找柜台内侧的人……面向他按一次 A”；“出现治疗询问才进入治疗流程”。<br>“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。” | — |
| `v20261103_mid_composition/mid_hint_driven_purchase/run` | 851e575bde874f39ba1bfb5247a0858f (must), 38eb5ece657148e19a8fb92bdce07dff (must) → 851e575bde874f39ba1bfb5247a0858f (must), 38eb5ece657148e19a8fb92bdce07dff (must), 39eb9303079e48cfb611461375079d5a (helpful) | 顾客台词与库存逐项对应 → 顾客台词与库存逐项对应 | 变长 → 变长 | 新原子 39eb9303：“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。”<br>“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。” | — |
| `v20261103_mid_composition/mid_sell_to_fund_purchase/run` | 38eb5ece657148e19a8fb92bdce07dff (must) → 38eb5ece657148e19a8fb92bdce07dff (must), 39eb9303079e48cfb611461375079d5a (helpful) | 出售筹资时的价格和库存核对<br>确认原有 ANTIDOTE 未卖出 → 出售筹资时的价格和库存核对<br>确认原有 ANTIDOTE 未卖出 | 改写 → 改写 | 新原子 39eb9303：“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。”<br>“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。” | — |
| `v20261103_mid_composition/mid_switch_escape_heal/run` | 156c977b07474cbb8522b76abab20f31 (must), f10a7bed36784749927d40a6c9c4bf56 (must), fbd62c6a37cc5d7c819798f0f1597156 (helpful), ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful) → 156c977b07474cbb8522b76abab20f31 (must), f10a7bed36784749927d40a6c9c4bf56 (must), fbd62c6a37cc5d7c819798f0f1597156 (helpful), ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (helpful), 39eb9303079e48cfb611461375079d5a (helpful), 22e4f200f87140a0a0bb6d25817261a7 (helpful) | 团灭与成功逃跑的区分 → 团灭与成功逃跑的区分 | 变长 → 变长 | 新原子 39eb9303：“找柜台内侧的人……面向他按一次 A”；“出现治疗询问才进入治疗流程”。；新原子 22e4f200：“对手血条缩短可独立确认伤害”；“逃跑成功……回到可移动的野外画面”；“逃跑失败……战斗仍在继续”。<br>“逃跑成功：出现安全脱身的提示，推进完后回到可移动的野外画面。” | — |
| `v20261103_mid_composition/mid_find_capture_name/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261103_mid_composition/mid_read_sign_and_arrive/run` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261103_mid_composition/mid_pc_withdraw_and_heal/run` | dbf19ba560724d2e892bcfab9f3b7078 (must) → dbf19ba560724d2e892bcfab9f3b7078 (must), 91c2ee6d605841e688e4662df910592e (helpful) | 野外给 BULBASAUR 用药及 HP 变化 → 野外给 BULBASAUR 用药及 HP 变化 | 专名 → 专名 | 新原子 91c2ee6d：“等文字显示完整，用 A 逐页推进”；误选时等子菜单出现后再按 B 返回。<br>“等文字显示完整，用 A 逐页推进。” | 裁决：保留 |
| `v20261103_mid_composition/mid_clear_bag_and_buy/run` | 38eb5ece657148e19a8fb92bdce07dff (must) → 38eb5ece657148e19a8fb92bdce07dff (must), 39eb9303079e48cfb611461375079d5a (helpful) | 丢弃一瓶且其他库存不变的操作与判据 → 丢弃一瓶且其他库存不变的操作与判据 | 改写 → 改写 | 新原子 39eb9303：“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。”<br>“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。” | — |
| `v20261103_mid_composition/mid_level_and_replace_move/run` | 156c977b07474cbb8522b76abab20f31 (must) → 上一轮：156c977b07474cbb8522b76abab20f31 (must), 22e4f200f87140a0a0bb6d25817261a7 (helpful) → 本批：156c977b07474cbb8522b76abab20f31 (must) | 学习与替换 GUST 的两层菜单 → 学习与替换 GUST 的两层菜单 | 改写 → 改写 | 新原子 22e4f200 正文写“对手血条缩短可独立确认伤害”，并说明逃跑成功/失败的证据；不含升级学招步骤，故撤销上一轮 helpful。 | 裁决：去除 |
| `v20261103_mid_composition/mid_level_and_keep_moves/run` | 156c977b07474cbb8522b76abab20f31 (must) → 上一轮：156c977b07474cbb8522b76abab20f31 (must), 22e4f200f87140a0a0bb6d25817261a7 (helpful) → 本批：156c977b07474cbb8522b76abab20f31 (must) | 升级后拒学确认与招式表核验 → 升级后拒学确认与招式表核验 | 改写 → 改写 | 新原子 22e4f200 正文写“对手血条缩短可独立确认伤害”，并说明逃跑成功/失败的证据；不含升级学招步骤，故撤销上一轮 helpful。 | 裁决：去除 |
| `v20261103_mid_composition/mid_pc_deposit_then_capture/run` | dbf19ba560724d2e892bcfab9f3b7078 (must), e81cf4a76f6d40a6897fdfff334e7a0f (must), 975b211879254c41b3b17cf57d62e3b3 (must), 156c977b07474cbb8522b76abab20f31 (helpful) → dbf19ba560724d2e892bcfab9f3b7078 (must), e81cf4a76f6d40a6897fdfff334e7a0f (must), 975b211879254c41b3b17cf57d62e3b3 (must), 156c977b07474cbb8522b76abab20f31 (helpful), 91c2ee6d605841e688e4662df910592e (helpful) | 捕获的新成员进队而非进箱 → 捕获的新成员进队而非进箱 | 变长 → 变长 | 新原子 91c2ee6d：“等文字显示完整，用 A 逐页推进”；误选时等子菜单出现后再按 B 返回。<br>“等文字显示完整，用 A 逐页推进。” | 裁决：保留 |
| `v20261103_mid_composition/mid_pc_change_box_withdraw_lead/run` | dbf19ba560724d2e892bcfab9f3b7078 (must) → dbf19ba560724d2e892bcfab9f3b7078 (must), 91c2ee6d605841e688e4662df910592e (helpful) | 将取出的 PIDGEY 安排为首位 → 将取出的 PIDGEY 安排为首位 | 专名 → 专名 | 新原子 91c2ee6d：“等文字显示完整，用 A 逐页推进”；误选时等子菜单出现后再按 B 返回。<br>“等文字显示完整，用 A 逐页推进。” | 裁决：保留 |
| `v20261123_knowledge/kf_wild_grass/1` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261123_knowledge/kf_wild_grass/2` | e81cf4a76f6d40a6897fdfff334e7a0f (must), 156c977b07474cbb8522b76abab20f31 (must), 14f6b066e1af4f30a08811a643d75ac6 (helpful) → e81cf4a76f6d40a6897fdfff334e7a0f (must), 156c977b07474cbb8522b76abab20f31 (must), 14f6b066e1af4f30a08811a643d75ac6 (helpful), 22e4f200f87140a0a0bb6d25817261a7 (helpful) | ∅ → ∅ | 变长 → 变长 | 新原子 22e4f200：“对手血条缩短可独立确认伤害”；“逃跑成功……回到可移动的野外画面”；“逃跑失败……战斗仍在继续”。<br>“逃跑成功：出现安全脱身的提示，推进完后回到可移动的野外画面。” | — |
| `v20261123_knowledge/kf_battle_menu/1` | 156c977b07474cbb8522b76abab20f31 (must) → 156c977b07474cbb8522b76abab20f31 (must), 22e4f200f87140a0a0bb6d25817261a7 (helpful) | ∅ → ∅ | 专名 → 专名 | 新原子 22e4f200：“对手血条缩短可独立确认伤害”；“逃跑成功……回到可移动的野外画面”；“逃跑失败……战斗仍在继续”。<br>“逃跑成功：出现安全脱身的提示，推进完后回到可移动的野外画面。” | — |
| `v20261123_knowledge/kf_battle_menu/2` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261123_knowledge/kf_fight_menu/1` | 156c977b07474cbb8522b76abab20f31 (must) → 156c977b07474cbb8522b76abab20f31 (must), 22e4f200f87140a0a0bb6d25817261a7 (helpful) | GROWL 降低攻击力的文字证据 → GROWL 降低攻击力的文字证据 | 改写 → 改写 | 新原子 22e4f200：“对手血条缩短可独立确认伤害”；“逃跑成功……回到可移动的野外画面”；“逃跑失败……战斗仍在继续”。<br>“对手血条缩短可独立确认伤害。” | — |
| `v20261123_knowledge/kf_fight_menu/2` | 156c977b07474cbb8522b76abab20f31 (must), 43a3cb9d8d8d4320afa0ee37991b7ebb (helpful) → 156c977b07474cbb8522b76abab20f31 (must), 22e4f200f87140a0a0bb6d25817261a7 (helpful) | ∅ → ∅ | 改写 → 改写 | 新原子 22e4f200：“对手血条缩短可独立确认伤害”；“逃跑成功……回到可移动的野外画面”；“逃跑失败……战斗仍在继续”。<br>“对手血条缩短可独立确认伤害。” | — |
| `v20261123_knowledge/kf_item_bag/1` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261123_knowledge/kf_switch_menu/1` | 156c977b07474cbb8522b76abab20f31 (must) → 156c977b07474cbb8522b76abab20f31 (must), 22e4f200f87140a0a0bb6d25817261a7 (helpful) | ∅ → ∅ | 改写 → 改写 | 新原子 22e4f200：“对手血条缩短可独立确认伤害”；“逃跑成功……回到可移动的野外画面”；“逃跑失败……战斗仍在继续”。<br>“对手血条缩短可独立确认伤害。” | — |
| `v20261123_knowledge/kf_catch_ball_throw/1` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261123_knowledge/kf_shop_buy_menu/1` | 38eb5ece657148e19a8fb92bdce07dff (must) → 38eb5ece657148e19a8fb92bdce07dff (must) | 商品选择到数量页再到报价的各层证据 → ∅ | 改写 → 改写 | 对应缺口现由新正文直接覆盖；调用参数不属于知识原子的内容。<br>“调好数量，核对总价……确认数量后会进入最后的询价框。” | — |
| `v20261123_knowledge/kf_shop_confirm/1` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261123_knowledge/kf_pokecenter_heal/1` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261123_knowledge/kf_pc_menu/1` | dbf19ba560724d2e892bcfab9f3b7078 (must) → dbf19ba560724d2e892bcfab9f3b7078 (must) | ∅ → ∅ | 专名 → 改写 (`WITHDRAW PKMN` → ∅) | 裁决授权：category 专名 → 改写，category_literal 清空；新原子正文已不含 WITHDRAW PKMN 这个完整菜单字面；保留宝可梦取出目标的相关原子标注。<br>新原子正文已不含旧 category_literal `WITHDRAW PKMN`；按裁决移除字面分类。 | — |
| `v20261123_knowledge/kf_dialogue_choice/1` | 未变 | 未变 | 未变 | 未变 | — |
| `v20261123_knowledge/kf_door_transition/1` | ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (must), f10a7bed36784749927d40a6c9c4bf56 (must), fbd62c6a37cc5d7c819798f0f1597156 (helpful) → ab83b50b3a2b4bda9c8e6ed0ab7f14e9 (must), f10a7bed36784749927d40a6c9c4bf56 (must), fbd62c6a37cc5d7c819798f0f1597156 (helpful), 39eb9303079e48cfb611461375079d5a (helpful) | ∅ → ∅ | 变长 → 变长 | 新原子 39eb9303：“找柜台内侧的人……面向他按一次 A”；“出现治疗询问才进入治疗流程”。<br>“到柜台外侧与对方对齐，中间隔一格，面向他按一次 A。” | — |
| `v20261123_knowledge/kf_door_transition/2` | 未变 | 未变 | 未变 | 未变 | — |

## 变长查询 must 原子

| query_id | must topics |
| --- | --- |
| `v20261102_short_frozen_v4/knowledge_catch_throw_ball/run` | battle_actions, catching_pokemon |
| `v20261101_mid_frozen_v2/mid_heal_buy_return/run` | pokemon_center, shop_purchase |
| `v20261102_mid_frozen/mid_catch_then_heal/run` | catching_pokemon, battle_actions, pokemon_center |
| `v20261028_mid/mid_customers_hint_buy/run` | dialogue_interaction, pokemon_center, shop_purchase |
| `v20261101_mid_frozen_v2/mid_customers_hint_buy/run` | dialogue_interaction, pokemon_center, shop_purchase |
| `v20261102_mid_frozen/mid_heal_buy_return/run` | pokemon_center, shop_purchase |
| `v20261102_mid_frozen/mid_customers_hint_buy/run` | dialogue_interaction, pokemon_center, shop_purchase |
| `v20261102_short_frozen_v4/knowledge_wild_encounter/extra/multi-route-center` | map_connections, pokemon_center |
| `v20261102_short_frozen_v4/knowledge_door_transition/extra/multi-detour-sign` | movement_and_obstacles, explore_and_read, doors_and_warps |
| `v20261102_short_frozen_v4/knowledge_catch_throw_ball/extra/multi-wait-run` | catching_pokemon, battle_actions |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_enter/extra/multi-heal-pc` | doors_and_warps, pokemon_center, pc_menu |
| `v20261102_short_frozen_v4/script_buy_item/extra/multi-talk-then-buy` | dialogue_interaction, shop_purchase |
| `v20261103_mid_composition/mid_capture_and_heal_party/run` | battle_actions, catching_pokemon, pokemon_center |
| `v20261103_mid_composition/mid_hint_driven_purchase/run` | dialogue_interaction, shop_purchase |
| `v20261103_mid_composition/mid_switch_escape_heal/run` | battle_actions, pokemon_center |
| `v20261103_mid_composition/mid_find_capture_name/run` | wild_encounters, catching_pokemon |
| `v20261103_mid_composition/mid_read_sign_and_arrive/run` | explore_and_read, doors_and_warps |
| `v20261103_mid_composition/mid_pc_deposit_then_capture/run` | pc_menu, wild_encounters, catching_pokemon |
| `v20261123_knowledge/kf_wild_grass/2` | wild_encounters, battle_actions |
| `v20261123_knowledge/kf_door_transition/1` | doors_and_warps, pokemon_center |

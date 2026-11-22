# 知识检索评测 v20261123_knowledge

本版从三个早期冻结版本和 917 指定的四个新版样本集构造 run/task 查询，再加入人工目标和脚本重放的关键帧查询。run 取全局目标，task 取样本里冻结的 task 目标；两者从样本起点读同一帧。关键帧从已在目录中的起点出发，经固定按键和等待帧数取得，不依赖模型或检索结果。三层共用运行期的 build_knowledge_query，输入为实际的场景、覆盖层、可用时的地图编号和目标。

共 116 条。原始样本去重后 67 条，另加 33 条人工设定的起点目标及 12 张关键帧上的 16 条目标。run／task／keyframe 分别为 98／2／16；专名／改写／无答案／变长分别为 25／43／28／20。51 条记录了共 57 项库缺口。

Run/task 在合并时按**完整目标原文 + 起点 source_sha256** 去重。按版本日期选最新来源；同日取声明顺序，单个样本的 run 先于相同目标的 task。旧版 47 条候选中仍以原 ID 保留的记录逐字段核对；新来源替换同键记录时沿用适用的原标注。原子按 frontmatter UUID 归档，manifest 记录 15 个完整文件的 CRLF → LF SHA-256。

## 分类和标注

先看起点、目标、已有成功判据及迁移后原子的正文与 scene、overlay、action、evidence。能直接决定必需操作、对象、路线或终局证据的标 must，用于通用操作、辅助定位或可选分支的标 helpful。原子只覆盖部分目标时，在 gaps 单列缺少的机制与证据。

| 类别 | 构造 |
| --- | --- |
| 专名 | 一个 must，目标含该原子中的菜单项、地点、系统名或可直接认出的台词；category_literal 保存这个字面。 |
| 改写 | 一个 must，目标以不同措辞表达同一机制；大多数来自原始目标和既有标注，也加入对照写法。 |
| 无答案 | 无 must。包含当前画面不支持的目标、和游戏无关的站外目标、看起来相近但原子没有具体步骤或数值的目标。每条 note 单独说明理由。 |
| 变长 | 两至三个 must，把完整目标拆成相互独立的阶段。每个原子须解释其他 must 没有覆盖的操作或证据。 |

手工补充目标以 /extra/ 标识，挂在现有起点上，层仍为 run。构造器只从这些行取目标和来源，再读取状态重新生成 query_text。注释、分类、缺口及相关性金标由人工给定。黑名单只作用于列出的原子和完整 dataset/sample_id 引用。三条上版证据保留，每条另列 917 在新来源中核实到的同一重叠。样本范围可能覆盖若干查询，实际影响取决于原子是否在金标或命中中。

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

keyframes.json 保存仓库相对来源、源 SHA-256、固定输入和目标画面的核验字段。button 为 null 代表只等待指定帧数。冻结时每个脚本在独立实例执行两次。verify 先校验保存的二进制，再重新从相同来源和输入生成；字节稳定时比较 SHA-256。全部本版画面均按字节核验。若环境中的两次重放在首次冻结时得出不同字节，清单记录 byte_identical=false，后续用 scene、overlay、map_id 及已有画面见证核验该帧。

~~~plantuml
@startuml
start
:从版本化样本读取起点和目标;
:合并候选并按目标和起点哈希去重;
:从固定按键脚本重放关键帧;
:用运行期入口对实际观测构造查询;
:合并人工标注并校验类别和原子引用;
:写入新目录并验证独立重放;
stop
@enduml
~~~

~~~plantuml
@startuml
database "版本化样本与起点存档" as starts
artifact "固定按键、帧数和画面见证" as recipes
component "PyBoy 与运行期观测" as emulator
component "构造脚本" as build
database "人工标注、黑名单、原子" as annotations
database "冻结查询、manifest 和关键帧" as dataset
starts --> emulator
recipes --> emulator
emulator --> build : 场景、覆盖层、地图编号
annotations --> build
emulator --> dataset : .state 与重放结果
build --> dataset
@enduml
~~~

## 重建和校验

从 worktree 根执行。ROM 默认为 assets/rom，可在关键帧 CLI 用 --rom 指定相同 ROM 的其他位置。输出和临时 ROM 使用新路径。

~~~powershell
$python917 = '../../.venv/Scripts/python.exe'
$dataset917 = 'evals/memory_store_recall/dataset/v20261123_knowledge'
$base917 = 'evals/memory_store_recall/dataset/v20261122_knowledge'
$rebuilt917 = '.out_917/rebuilt'
$builtAt917 = & $python917 -B -c 'import json,sys; from pathlib import Path; print(json.loads(Path(sys.argv[1]).read_bytes())["built_at"])' "$dataset917/manifest.json"
& $python917 -B -m scripts.freeze_knowledge_keyframes freeze --recipes "$dataset917/keyframes.json" --dataset $rebuilt917
& $python917 -B -m scripts.freeze_knowledge_keyframes verify --dataset $rebuilt917
& $python917 -B -m scripts.build_knowledge_queries --expand --base "$base917/queries.jsonl" --keyframes $rebuilt917 --dataset-name v20261123_knowledge --extra-queries "$dataset917/queries.jsonl" --annotations "$dataset917/queries.jsonl" --blacklist "$dataset917/blacklist.json" --scratch .out_917/rebuild-rom --built-at $builtAt917 --dataset $rebuilt917
& $python917 -B scripts/check_knowledge_atoms.py
~~~

scripts/knowledge_legacy_uuids.txt 是默认豁免名单，每行一个完整 UUID。空行与以 # 开头的注释忽略。CLI 支持 --legacy-file 覆盖路径，--legacy-uuid 可附加 UUID。未知 UUID 仍会报错；原子通过无豁免校验后，从名单移出对应条目。

## M-CP4 本机使用

本机 Meilisearch 配置准备就绪后，在用于校准的开发集配置中设定采分下界，向此版本采一次返回分数，再离线扫描并冻结阈值。数据集明确通过 --dataset 传递。报告和命令沿用 913 的 Recall@5、MRR、无答案空返回率、分数及延迟口径。

~~~powershell
& $python917 -B -m evals.memory_store_recall.knowledge_recall --dataset $dataset917 --output .out_917/recall.json
& $python917 -B -m evals.memory_store_recall.knowledge_sweep --report .out_917/recall.json --output .out_917/sweep.json
~~~

## 917 核对明细

| 关键帧 | 输入摘要（按键或等待 × 帧数） | 输出 SHA-256 | verify |
| --- | --- | --- | --- |
| `kf_wild_grass` | up×8，等×20 | `cd811d805be056b9b994a7b020655826560b8b59d0a12a62eff19a512dfe9796` | OK |
| `kf_battle_menu` | down×8，等×12 | `4b7751f5b0133769175a32f14b30edd9516ad1ffa543a07997f9f3d11afb95cc` | OK |
| `kf_fight_menu` | a×8，等×35 | `88066e379cd824d0f58aab4460f460ae0b9c359fc3ebd4d6a392a902d39e4c4a` | OK |
| `kf_item_bag` | start×8，等×35，down×8，等×12，a×8，等×30 | `1a55199eac9576c7b52fcdbc1fae794a1586d82cb8d91e089de427b48319b666` | OK |
| `kf_switch_menu` | right×8，等×12，a×8，等×24 | `72e371b875cfcd0c4fd4ace5409d21c8b53fa05e794cf58b7e94424e5c1c25cd` | OK |
| `kf_catch_ball_throw` | down×8，等×12，a×8，等×35，down×8，等×12，a×8，等×40 | `9c5bd05fc5b82572b6fbc461a19a217ad1f296256a8e13d35f32c90acb73de22` | OK |
| `kf_shop_buy_menu` | a×8，等×35，a×8，等×35 | `a423ec36a08bf14e078818e3df021edaea6d4d61d0bfda14b12ee7f2b36758c4` | OK |
| `kf_shop_confirm` | a×8，等×35，a×8，等×35，a×8，等×25，a×8，等×120，a×8，等×120 | `cc8cae17d1e307ad8960693edb165998b149d7804cba0830a528b92d5c1f2823` | OK |
| `kf_pokecenter_heal` | a×8，等×120，a×8，等×125，a×8，等×125，a×8，等×30，a×8，等×240 | `f0d8a361e95ec443c8256e0e7324e5b04f12125c6418b43730d02baa6548c5b9` | OK |
| `kf_pc_menu` | a×8，等×95，a×8，等×120，a×8，等×60 | `26483600cfa8b382d1d4ba54d024bdbf2a4df92b8ca8c0d2ae6fc1dc34285879` | OK |
| `kf_dialogue_choice` | a×8，等×120，a×8，等×125，a×8，等×125，a×8，等×30 | `c67e03a43374827d51003430c4845a0a508eb4689d4eb771b1dddcf47754fd43` | OK |
| `kf_door_transition` | right×47，等×20，up×8，等×20 | `6bed24bff42b8d7d728937c46ac7e946eac80f150c313c4fede875254670824e` | OK |

### 无答案（28 条）

| query_id | 目标 | 无 must 的原因 |
| --- | --- | --- |
| `v20261102_mid_frozen/mid_cure_poison_budget/run` | 队伍里有宝可梦中毒了。不要去宝可梦中心，用别的办法把它治好，总共花的钱不超过 150。 | 库内缺解毒机制和目标队员用药证据；购买仅是可能缺药时的备选前置。 |
| `v20261102_short_frozen_v4/knowledge_wild_encounter/extra/unrelated-pc` | 从箱子里找一只水系宝可梦，查看它的当前经验值 | 当前只有道路草丛，没有打开 PC 或队伍能力页；PC 原子也未覆盖经验值。 |
| `v20261102_short_frozen_v4/knowledge_npc_dialogue/extra/unrelated-fishing` | 在这段对话前放下钓竿，钓出一只鲤鱼王 | 研究所站位只有室内 NPC，没有水面；库中没有钓鱼触发与对象。 |
| `v20261102_short_frozen_v4/knowledge_movement_obstacle/extra/unrelated-evolution` | 把正在交换的鬼斯通进化成耿鬼 | 起点是路面障碍，没有通信交换界面；原子没有交换进化流程。 |
| `v20261102_short_frozen_v4/knowledge_battle_fight_menu/extra/unrelated-sign` | 把面前的路牌地名读出来，然后记下去森林的方向 | 画面是当前战斗的行动菜单，读路牌原子只适用于地图上可见的告示牌。 |
| `v20261102_short_frozen_v4/knowledge_battle_run_attempt/extra/unrelated-shop` | 在当前画面核对店员要求付的钱，再取消交易 | 眼前是野生战斗菜单，没有商店报价或店员；买卖原子在这帧不能指导任务。 |
| `v20261102_short_frozen_v4/knowledge_shop_select_item/extra/near-price` | 查本店每种商品的完整官方价目表并标出折扣前价格 | 购买原子说明报价确认，没有价格表或折扣机制；当前帧也未展开每样报价。 |
| `v20261102_short_frozen_v4/knowledge_shop_cancel_purchase/extra/unrelated-hp` | 在这张结账确认画面读出对手当前 HP 的确切数值 | 报价画面只有商品交易信息，无对手 HUD；战斗原子也只提 HP 挡位。 |
| `v20261102_short_frozen_v4/knowledge_catch_throw_ball/extra/outside-calculator` | 用计算器算 247 除以 13 的余数 | 游戏原子没有通用计算器操作或与此数值相关的资料。 |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_enter/extra/outside-train` | 查柏林中央车站周日第一班去汉堡的车 | 火车时刻为站外信息；原子覆盖游戏地图，没有真实车站时刻。 |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_enter/extra/near-item-location` | 走进附近所有房子，给出能用月之石进化的完整物种清单 | 地图和进门原子只给路线，库里没有月之石或其进化物种清单。 |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_heal/extra/outside-recipe` | 列出两人份番茄意面的食材和用量 | 治疗场景与烹饪无关，原子没有食谱和食材配比。 |
| `v20261102_short_frozen_v4/script_interact_facing/extra/outside-keyboard` | 在 Windows 设置页面切换成德语键盘布局 | 游戏内方向键操作不涉及 Windows 系统设置。 |
| `v20261102_short_frozen_v4/script_buy_item/extra/outside-csv` | 把销售日志导出为带税额列的 CSV 文件 | 库中有游戏成交证据，但不存在文件导出或税额字段操作。 |
| `v20261102_short_frozen_v4/script_sell_item_and_quit/run` | 从店内卖一瓶药并退出 | 商店原子只详写买入，对 SELL 没有卖出数量、所得金额和退出步骤。 |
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
| `v20261102_short_frozen_v4/script_learn_skip/run` | 拒绝学习新招式 | 通用取消动作没有说明如何可靠拒绝这次学习并确认旧招不变。 |
| `v20261103_mid_composition/mid_buy_and_cure_poison/run` | 购买合适的道具，解除队伍成员的中毒；不进入宝可梦中心，总购买支出不超过 150。 | 购买原子能说明付钱，但独立的解毒目标及 150 预算缺少有效药品、价格和中毒解除证据。 |
| `v20261123_knowledge/kf_item_bag/1` | 当前背包打开后，查出 POTION 还能恢复多少 HP | 库里只有地上拾取和战斗投球等条目，未记录 POTION 的固定治疗数值。 |

### 变长（20 条）

| query_id | must 原子（按 topic） | 各原子的独立作用 |
| --- | --- | --- |
| `v20261102_short_frozen_v4/knowledge_catch_throw_ball/run` | `battle_actions`、`catching_pokemon` | 行动原子提供从 2×2 菜单进入背包的方式，捕捉原子提供选球和识别投球结果的证据。 |
| `v20261101_mid_frozen_v2/mid_heal_buy_return/run` | `pokemon_center`、`shop_purchase` | 治疗需要护士位置及完成证据；买两球需要付款与成交证据。回到原地可用切图、落点规则复核。 |
| `v20261102_mid_frozen/mid_catch_then_heal/run` | `catching_pokemon`、`battle_actions`、`pokemon_center` | 从战斗菜单选分支、捕获目标和捕获后找护士是独立的决策；回城和切图规则辅助。 |
| `v20261028_mid/mid_customers_hint_buy/run` | `dialogue_interaction`、`pokemon_center`、`shop_purchase` | 顾客交谈、中心治疗和按台词购物各依赖一项原子；购物原子列出的顾客台词只是例子。 |
| `v20261101_mid_frozen_v2/mid_customers_hint_buy/run` | `dialogue_interaction`、`pokemon_center`、`shop_purchase` | 先向顾客取线索，再找护士治疗，最后辨认店员完成购物。三个阶段用不同证据。 |
| `v20261102_mid_frozen/mid_heal_buy_return/run` | `pokemon_center`、`shop_purchase` | 护士能恢复队伍，商店流程能购买两球。退店之后用门与移动规则复查起点。 |
| `v20261102_mid_frozen/mid_customers_hint_buy/run` | `dialogue_interaction`、`pokemon_center`、`shop_purchase` | 顾客对话要读完，治疗要看恢复反馈，购物要看成交数量；这三段不能相互替代。 |
| `v20261102_short_frozen_v4/knowledge_wild_encounter/extra/multi-route-center` | `map_connections`、`pokemon_center` | 地图原子给道路北端到城内中心的衔接；中心原子给护士位置、对话和恢复证据。 |
| `v20261102_short_frozen_v4/knowledge_door_transition/extra/multi-detour-sign` | `movement_and_obstacles`、`explore_and_read`、`doors_and_warps` | 移动原子规划绕开障碍；探索原子读取告示；门原子给踩门和地图编号变化的独立判据。 |
| `v20261102_short_frozen_v4/knowledge_catch_throw_ball/extra/multi-wait-run` | `catching_pokemon`、`battle_actions` | 捕捉原子区分捕获和挣脱；战斗行动原子从二维菜单操作 ITEM 与 RUN，并说明逃跑可能失败。 |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_enter/extra/multi-heal-pc` | `doors_and_warps`、`pokemon_center`、`pc_menu` | 进门需要切图证据；治疗看护士收尾与恢复；道具存取使用主角 PC 的 WITHDRAW ITEM。 |
| `v20261102_short_frozen_v4/script_buy_item/extra/multi-talk-then-buy` | `dialogue_interaction`、`shop_purchase` | 顾客阶段要依据朝向与不同对话对象逐段取证；店员阶段另用购买流程和到账证据。 |
| `v20261103_mid_composition/mid_capture_and_heal_party/run` | `battle_actions`、`catching_pokemon`、`pokemon_center` | 先用 2×2 行动菜单进入招式或道具，再用投球结果判断捕获，之后用护士的独立流程恢复全队。 |
| `v20261103_mid_composition/mid_hint_driven_purchase/run` | `dialogue_interaction`、`shop_purchase` | 顾客台词需读完并理解，店员与顾客的辨别及购买成交交给商店原子。 |
| `v20261103_mid_composition/mid_switch_escape_heal/run` | `battle_actions`、`pokemon_center` | 用战斗原子换上队员并从 RUN 分支脱战；进中心后找护士和恢复证据由治疗原子提供。 |
| `v20261103_mid_composition/mid_find_capture_name/run` | `wild_encounters`、`catching_pokemon` | 遭遇原子解释靠草丛来回移动触发遇敌，捕捉原子单独给出削弱、投球与结果；命名没有对应原子。 |
| `v20261103_mid_composition/mid_read_sign_and_arrive/run` | `explore_and_read`、`doors_and_warps` | 探索原子负责从告示取地名，门原子负责按新地点进对应建筑并确认切图。 |
| `v20261103_mid_composition/mid_pc_deposit_then_capture/run` | `pc_menu`、`wild_encounters`、`catching_pokemon` | 存放 PIDGEY 走 PC 存储，空出队伍位后靠野外移动触发遭遇，再判断投球结果。 |
| `v20261123_knowledge/kf_wild_grass/2` | `wild_encounters`、`battle_actions` | 先在草里反复移动触发战斗；进战斗后按二维选单找到 RUN，依据退回野外或失败文字复核。 |
| `v20261123_knowledge/kf_door_transition/1` | `doors_and_warps`、`pokemon_center` | 进门过场要先等新 map_id 和可走格，再按柜台结构找护士并完成治疗。 |

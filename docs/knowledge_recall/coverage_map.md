# 知识覆盖地图（E0）

日期 2026-11-25，状态：已定稿（用户授权设计 session 裁量，见第六节；用户可随时加行、改优先级）。依据 `spec.md` K3、`expansion_intent.md`、`atom_boundaries.md`，以及 `v20261124_knowledge` 里保留下来的 44 项缺口 + 1 项新增缺口、现有 17 个原子的 frontmatter。

## 怎么读这张表

- 一行一个主题单元，一个单元通常对应 1 个原子。**原子数目标是估计值**，写原子时若发现一个主题要两个决策点，就按 `atom_boundaries.md` 拆。
- 优先级：**P0** = 数据集里已经暴露缺口、正在被查询问到的；**P1** = 主线必经、查询里尚未覆盖的；**P2** = 其余。
- 来源：`缺口` = 来自 `v20261124_knowledge` 的 `gaps`（只当主题线索，不当写作素材）；`实机` = PyBoy 实机回放；`资料` = 第三方资料，只作来源，正文自己重写。
- 核实方式：`world` = 脚本化按键的模拟器核实（无模型）；`source` = 只凭资料，操作类可用，**地图编号、门位、菜单项顺序类必须 world**。
- 状态：`已合入` / `未起草` / `起草中` / `待审` / `待用户抽检`。

## 一、已有原子（E1 后，17 个，均已合入）

| topic | uuid 前 8 位 | 族 | verified | 备注 |
|---|---|---|---|---|
| movement_and_obstacles | e208ed0a | 1 基础交互 | world | |
| doors_and_warps | ab83b50b | 1 | world | 门格通用机制 |
| dialogue_interaction | 851e575b | 1 | world | |
| menu_and_choices | 43a3cb9d | 1 | world | 验证集 hub 60%，新增原子不得再抬高 |
| explore_and_read | b4e68608 | 1 | **unverified** | 须 world 核实，见 E2-2 |
| items_and_pickups | a28e7c47 | 1 | world | |
| wild_encounters | e81cf4a7 | 2 战斗 | world | |
| battle_confirmation | 14f6b066 | 2 | world | |
| battle_actions | 156c977b | 2 | world | 开发集 hub 60%，新增原子不得再抬高 |
| battle_result_evidence | 22e4f200 | 2 | world | 922 新增 |
| catching_pokemon | 975b2118 | 3 捕捉 | **unverified** | 须 world 核实，见 E2-2 |
| pokemon_center | f10a7bed | 4 设施 | world | 地图 41 为常青市中心内部 |
| counter_interaction | 39eb9303 | 4 | world | 922 新增 |
| shop_purchase | 38eb5ece | 4 | world | |
| pc_menu | dbf19ba5 | 4 | world | |
| pc_accessed_recovery | 91c2ee6d | 4 | world | 922 新增 |
| map_connections | fbd62c6a | 6 地图与路线 | world | 召回弱（见 `progress.md` 观察 1），E2-3 评估是否改写 |

## 二、待补主题（P0：数据集暴露的缺口）

按"一族一批"建议分三批，批内顺序可调。

### E2-1 界面操作类（商店、背包、队伍、菜单）

| topic（拟） | 涉及 scene | 涉及 action | 优先级 | 原子数目标 | 来源 | 核实方式 | 状态 |
|---|---|---|---|---|---|---|---|
| shop_quantity_and_receipt（买入数量页与确认页、扣款与背包变化核对） | shop_items, shop | select, confirm, buy | P0 | 1 | 缺口、实机 | world | 未起草 |
| shop_sell（出售流程、所得金额与库存核验） | shop, shop_items | select, confirm, cancel | P0 | 1 | 缺口、实机 | world | 未起草 |
| start_menu_navigation（打开 START 菜单并进入队伍、背包等项的键序） | walk, party, bag | open_menu, select, cancel | P0 | 1 | 缺口、实机 | world | 未起草 |
| bag_use_item（野外背包使用恢复类物品、读数核对） | bag | use_item, select, confirm | P0 | 1 | 缺口、实机 | world | 未起草 |
| bag_toss_item（丢弃数量与余额核验） | bag | select, confirm | P0 | 1 | 缺口、实机 | world | 未起草 |
| party_menu_switch_stats（队伍列表里 SWITCH 两个槽位、STATS 显示） | party | select, confirm, observe | P0 | 1–2 | 缺口、实机 | world | 未起草 |
| naming_keyboard（命名键盘的光标与提交） | naming | select, confirm | P0 | 1 | 缺口、实机 | world | 未起草 |

小计约 7–8 个。

### E2-2 PC、学招式、战斗补缺（含两个 unverified 原子的核实）

| topic（拟） | 涉及 scene | 涉及 action | 优先级 | 原子数目标 | 来源 | 核实方式 | 状态 |
|---|---|---|---|---|---|---|---|
| pc_item_quantity（存、取、丢道具的数量页与前后库存核验） | pc | select, confirm | P0 | 1 | 缺口、实机 | world | 未起草 |
| pc_pokemon_storage（按身份定位并存入、取出宝可梦，核对队伍增减与首位排列） | pc | select, confirm | P0 | 1 | 缺口、实机 | world | 未起草 |
| pc_box_select（箱号选择与更换后验收） | pc | select, confirm | P0 | 1 | 缺口、实机 | world | 未起草 |
| learn_move_menus（学习、忘掉、拒绝学习新招式的两层菜单与招式表核验） | learn_move, battle | select, confirm, cancel | P0 | 1–2 | 缺口、实机 | world | 未起草 |
| forced_switch_after_faint（倒下后强制换人的菜单与可战斗状态核验） | battle_switch | select, confirm, switch | P0 | 1 | 缺口、实机 | world | 未起草 |
| wipeout_vs_escape（团灭与成功逃跑的区分证据） | battle, walk | observe | P0 | 1 | 缺口、实机 | world | 未起草 |
| status_poison_and_cure（中毒状态的画面读数、解毒物品生效的证据） | party, bag, battle | use_item, observe | P0 | 1 | 缺口、实机 | world | 未起草 |
| catch_ball_use_submenu（选中精灵球后的 USE 子选单与返回战斗的证据） | battle_menu, bag | select, confirm, catch | P0 | 1 | 缺口、实机 | world | 未起草 |
| post_catch_naming_and_party（捕获后起名与新成员进队还是进箱的证据） | battle, naming, party | select, confirm, observe | P0 | 1 | 缺口、实机 | world | 未起草 |
| 核实 `explore_and_read` 与 `catching_pokemon`（把 unverified 升为 world，不新增原子） | walk, battle | — | P0 | 0（改 verified） | 现有原子 | world | 未起草 |

小计约 9–10 个新增，另 2 个原子的核实。

### E2-3 路线与开场（地图类，必须 world）

| topic（拟） | 涉及 scene | 涉及 action | 优先级 | 原子数目标 | 来源 | 核实方式 | 状态 |
|---|---|---|---|---|---|---|---|
| bedroom_to_pallet_north_exit（地图 38 卧室经楼梯、家门到真新镇北口的衔接） | walk, transition | move | P0 | 1 | 缺口、实机 | world | 未起草 |
| pallet_town_buildings（真新镇各屋门位：蓝的家、大木研究所及进门后的地图） | walk, transition | move | P0 | 1 | 缺口、实机 | world | 未起草 |
| viridian_shop_center_loop（常青市里商店与宝可梦中心的门位及往返路线） | walk, transition | move | P0 | 1–2 | 缺口、实机 | world | 未起草 |
| opening_sequence（首次北上、大木带路、选初始宝可梦、劲敌战的触发顺序与队伍证据） | walk, dialog, battle | move, talk, select | P0 | 1–2 | 缺口、实机 | world | 未起草 |
| `fbd62c6a` 改写评估（让进中心类查询能召回路线） | walk | move | P0 | 0–1（改写现有） | 评测观察 | world | 未起草 |

小计约 4–6 个。

## 三、P1、P2 主题（范围待用户定）

下面只列方向，不列条数，因为"这个 agent 要玩到游戏的哪里"决定了范围，需要用户先划线。划线之前不排期。

| 族 | 方向 | 优先级 | 备注 |
|---|---|---|---|
| 2 战斗 | 战斗结束的经验、升级、进化提示；能力变化文字的证据；训练师战斗与视线 | P1–P2 | 能力变化文字已有一句在 `22e4f200`，是否拆出看批后评测 |
| 5 队伍与物品 | 物品效果表（恢复量、解毒）、技能机、秘传技能与场景障碍 | P1–P2 | **物品效果类原子入库会使现有无答案查询（例如 POTION 回复量）变成有答案，须在对应批的新数据集里改标** |
| 6 地图与路线 | 常青市以外的城镇、道路、洞窟、建筑的逐图原子 | P1 | 逐图、全部 world 核实，量最大 |
| 7 剧情推进 | 关键 NPC、道具、徽章、道馆的触发条件与顺序 | P1–P2 | 依赖地图类先落地 |
| 8 系统 | 存档、设置、步数与计时类提示 | P2 | |

## 四、明确不入库的缺口

下面这些缺口出现在查询里，但按 `atom_boundaries.md` 第 4 节不属于游戏知识，**不写原子**；它们保留为无答案查询，作为"近似干扰"观察分数分布。

| 缺口 | 为什么不入库 | 归谁 |
|---|---|---|
| 用前一 task 的人物位置记录识别尚未交谈的顾客 | 依赖 agent 自己的任务记录，不是游戏事实 | 记忆模块与提示词 |
| 完整官方价目表与折扣前价格 | 站外资料型目标，库内只写操作规律；"买得起"靠游戏内画面核对 | 保留为无答案 |
| 绕圈判据与回绕计数 | 偏策略（怎么发现自己在原地转），不是游戏事实；是否写成"移动的画面证据"待 E2 spec 评审 | 待定，默认不入库 |

## 五、批次建议与上限

- 每批 ≤30 个原子（用户决定），本表建议每批只做 7–10 个，与 `expansion_intent.md` "10–20 条为宜"一致，换来更清晰的前后归因。
- 顺序：E2-1（不需要地图知识，风险低）→ E2-2（含两个 unverified 原子的核实）→ E2-3（地图类，最耗 world 核实）。
- 每批的 spec、验收与合入流程见 `e2_spec.md`；本表只说"做什么主题"，不说"怎么做"。
- 估计合计：P0 新增约 21–24 个原子，加 2 个核实、1 个改写。加上现有 17 个，库约 38–41 个原子，仍在"一个原子一个决策点"的范围内。若 P1 大量补入，要重新评估 hub 与召回，不要无上限线性增加。

## 六、已决定（2026-11-25，用户授权设计 session 裁量）

1. 三批顺序采用 E2-1 → E2-2 → E2-3，地图类放最后。
2. P1、P2 暂不划线、不排期：先做完三批 P0，E2-3 合入后根据评测与实跑再决定向哪里扩；届时用户可加行、改优先级。
3. 第四节三项维持不入库；"绕圈判据"若以后评测显示确有需要，作为新行重新评审。

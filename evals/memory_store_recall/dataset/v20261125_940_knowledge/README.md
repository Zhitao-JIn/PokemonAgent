# 知识检索评测 v20261125_940_knowledge

## 规模与分类标注

本版沿用 936 版的查询与标注。终版快照只更新 `start_menu_navigation` 的 `overlay` 为 `["choice"]`，对应 START 菜单完成渲染后的读数。

25 个知识原子，136 条查询。对旧版 116 条逐条按 E2.6 复核，另新增 20 条。新增目标和全部标签在冻结检索前定稿。12 个关键帧与清单按原版复制。

| 类别 | 旧版 | 旧查询复核后 | 新增 | 新版合计 |
| --- | --- | --- | --- | --- |
| 专名 | 19 | 21 | 8 | 29 |
| 改写 | 49 | 44 | 8 | 52 |
| 变长 | 20 | 28 | 2 | 30 |
| 无答案 | 28 | 23 | 2 | 25 |

先按画面决策或目标明示的终局证据拆阶段，再用 `scene`、`overlay`、`action` 与 `evidence` 匹配最贴近该阶段的原子。通用动作与存疑的必需性记为 helpful。同一阶段有多个原子时仅保留最贴近的一项为 must。

专名与改写均为 1 个 must，专名的目标包含原子正文中的固定字面。变长为 2–3 个独立阶段对应的 must，无答案为 0 个 must。逐条核对去空白后的专名字面与正文，并由构造器再次校验。

新增命名查询使用现有 `script_naming_enter_name` 起点，实际画面标题为 `YOUR NAME?`。旧查询明确请求宝可梦昵称，保留无答案，起点与目标的差异记录在重标表。

## 无答案复核

| 查询 | 目标 | 本版类别 | 复核理由 |
| --- | --- | --- | --- |
| `v20261102_mid_frozen/mid_cure_poison_budget/run` | 队伍里有宝可梦中毒了。不要去宝可梦中心，用别的办法把它治好，总共花的钱不超过 150。 | 无答案 | “STATUS/”可区分 PSN 与 OK，“×NN”可读报价，背包用药原子只验证回血；具体解毒操作仍缺。 |
| `v20261102_short_frozen_v4/knowledge_wild_encounter/extra/unrelated-pc` | 从箱子里找一只水系宝可梦，查看它的当前经验值 | 无答案 | 能力页的经验只覆盖当前队员，PC 原子不覆盖按属性检索箱内经验。 |
| `v20261102_short_frozen_v4/knowledge_npc_dialogue/extra/unrelated-fishing` | 在这段对话前放下钓竿，钓出一只鲤鱼王 | 无答案 | 没有钓竿用法、鱼种或掉落条件；眼前 NPC 不提供该动作。 |
| `v20261102_short_frozen_v4/knowledge_movement_obstacle/extra/unrelated-evolution` | 把正在交换的鬼斯通进化成耿鬼 | 无答案 | 库没有交换中的进化触发或结果证据。 |
| `v20261102_short_frozen_v4/knowledge_battle_fight_menu/extra/unrelated-sign` | 把面前的路牌地名读出来，然后记下去森林的方向 | 无答案 | 读路牌原子要求能在室外面向路牌，该冻结战斗帧不能执行从眼前路牌读地名的目标。 |
| `v20261102_short_frozen_v4/knowledge_battle_run_attempt/extra/unrelated-shop` | 在当前画面核对店员要求付的钱，再取消交易 | 无答案 | 商店确认原子的适用画面是商店选项，此帧在战斗中，没有店员报价。 |
| `v20261102_short_frozen_v4/knowledge_shop_select_item/extra/near-price` | 查本店每种商品的完整官方价目表并标出折扣前价格 | 无答案 | 商店原子写“¥ 单价”及当前界面报价，库没有完整目录或折扣前价格。 |
| `v20261102_short_frozen_v4/knowledge_shop_cancel_purchase/extra/unrelated-hp` | 在这张结账确认画面读出对手当前 HP 的确切数值 | 无答案 | 商店框中没有战斗对象；战斗结果原子也未提供对手确切 HP 读数。 |
| `v20261102_short_frozen_v4/knowledge_catch_throw_ball/extra/outside-calculator` | 用计算器算 247 除以 13 的余数 | 无答案 | 无算术工具和对应规则。 |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_enter/extra/outside-train` | 查柏林中央车站周日第一班去汉堡的车 | 无答案 | 无现实车站和列车时刻数据。 |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_enter/extra/near-item-location` | 走进附近所有房子，给出能用月之石进化的完整物种清单 | 无答案 | 拾取原子只覆盖地图上拾得道具，缺月之石进化名单。 |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_heal/extra/outside-recipe` | 列出两人份番茄意面的食材和用量 | 无答案 | 无菜谱、材料或分量数据。 |
| `v20261102_short_frozen_v4/script_interact_facing/extra/outside-keyboard` | 在 Windows 设置页面切换成德语键盘布局 | 无答案 | 游戏内命名原子不涵盖 Windows 键盘布局设置。 |
| `v20261102_short_frozen_v4/script_buy_item/extra/outside-csv` | 把销售日志导出为带税额列的 CSV 文件 | 无答案 | 库中有游戏成交证据，但不存在文件导出或税额字段操作。 |
| `v20261102_short_frozen_v4/script_sell_item_and_quit/run` | 从店内卖一瓶药并退出 | 变长 | 出售阶段只有“SELL”和“I can pay you … for that.”对应完整流程；退出阶段由购买通则中的“从买卖选项选 QUIT”指导。 |
| `v20261102_short_frozen_v4/script_naming_enter_name/run` | 给宝可梦输入昵称 ZHITAO | 无答案 | 冻结起点的标题实读为“YOUR NAME?”，旧目标明确为宝可梦昵称。命名原子只说明主角与劲敌两页，可帮助识别当前页，未覆盖宝可梦昵称。 |
| `v20261102_short_frozen_v4/script_switch_send_out/extra/outside-word` | 给文档第二页插入页眉和页码 | 无答案 | 无文档页眉和页码操作。 |
| `v20261102_short_frozen_v4/script_bag_use/run` | 在野外给 BB?! 使用一瓶 POTION | 改写 | 只有野外背包原子把“USE”后的队员选择和“recovered by”后的读数连起来。 |
| `v20261102_short_frozen_v4/script_bag_toss_and_close/run` | 丢弃两颗精灵球并关闭背包 | 改写 | “×01 加到 ×02”和“Threw away”直接覆盖丢两件与余额复核；START 原子帮助识别返回页。 |
| `v20261102_short_frozen_v4/script_party_switch_and_close/run` | 交换 BB?! 与 PP!? 的队伍顺序并关闭队伍菜单 | 改写 | “Move POKéMON where?”之后第二个槽位决定重排，并可比对两行；START 原子帮助识别返回页。 |
| `v20261102_short_frozen_v4/script_party_stats/run` | 查看 PP!? 的能力 | 改写 | “在 STATS 按 A 打开能力页”明确给出查看所选队员资料的路径。 |
| `v20261102_short_frozen_v4/script_pc_withdraw_item_and_log_off/extra/near-pc-cap` | 确定当前道具 PC 还剩几个槽位 | 无答案 | PC 原子只给出物品存取分支，未列剩余槽位或其读法。 |
| `v20261102_short_frozen_v4/script_pc_change_box_and_log_off/extra/near-box-cap` | 确定 3 号箱容量上限以及当前还可存入多少只 | 无答案 | PC 原子只给切箱入口，未给 3 号箱容量和剩余空间。 |
| `v20261102_short_frozen_v4/script_learn_forget/run` | 遗忘 GUST | 无答案 | 战斗行动原子只处理已会招式，未覆盖升级后的遗忘页面。 |
| `v20261102_short_frozen_v4/script_learn_forget/extra/near-move-pp` | 读取 GUST 的基础 PP 上限和强化后的上限 | 无答案 | 能力原子给出招式列表页，缺 GUST 基础 PP 与强化后上限。 |
| `v20261102_short_frozen_v4/script_learn_skip/run` | 拒绝学习新招式 | 无答案 | 选择框的通用取消可辅助，缺升级招式页拒绝的特定流程和验证。 |
| `v20261103_mid_composition/mid_buy_and_cure_poison/run` | 购买合适的道具，解除队伍成员的中毒；不进入宝可梦中心，总购买支出不超过 150。 | 无答案 | “¥ 单价”和“STATUS/”辅助核对支出与毒状态；回血流程缺解毒分支，无法独立指导目标采购与解除中毒。 |
| `v20261123_knowledge/kf_item_bag/1` | 当前背包打开后，查出 POTION 还能恢复多少 HP | 无答案 | “recovered by”指导读用药后的实测变化，正文没有 POTION 固定回复量，目标要求事先查具体量。 |
| `v20261102_short_frozen_v4/script_naming_enter_name/extra/creature-nickname-title` | 这页是给我自己起名；日后捕到同伴时，怎么凭标题识别给它起昵称的那一页？ | 无答案 | “YOUR NAME?”有助区分当前页；25 个原子缺宝可梦昵称页标题。 |
| `v20261102_short_frozen_v4/script_bag_use/extra/medicine-friendship-effect` | 这包里的回血药用下去，会让那只队员的亲密度变几格？ | 无答案 | 回血原子给 HP 与药量证据，库里没有亲密度的道具效果或读数。 |

## gaps 复核

旧版 45 条查询有 51 项缺口，新版 41 条查询有 46 项。旧查询关闭缺口 6 条，调整后仍有缺口 13 条。新增近似干扰各记录一项缺口。

关闭缺口的查询

- `v20261102_short_frozen_v4/script_open_menu_to/run`
- `v20261102_short_frozen_v4/script_sell_item_and_quit/run`
- `v20261102_short_frozen_v4/script_switch_send_out/run`
- `v20261102_short_frozen_v4/script_bag_use/run`
- `v20261102_short_frozen_v4/script_party_stats/run`
- `v20261103_mid_composition/mid_switch_escape_heal/run`

逐查询的缺口原文与复核后内容见重标表。

## 关键帧的子目标

复用原版本的全部关键帧目标与画面。核对 `keyframes.json` 和 12 个 `.state` 的 SHA-256，全部一致。冻结校验器通过 12 帧，从既有评测样本起点重建的 /extra/ 查询不消耗关键帧。

## 黑名单复核

940 对改后原子重新比对全部样本文本及终版查询文本，去空白后的 12 字符重叠为 0（含 ASCII）。

按检查器口径，对 25 个原子的正文与本版源样本的 goal、success_criteria、behavior、rubric，以及查询的 goal 和 query_text 做去空白的 12 字符窗口比对。sample_id 做完整匹配。EvalTextOverlap 及 EvalSampleID 均为 0，新增查询的窗口重叠（含 ASCII）为 0，黑名单保留 0 项。

检查器把仅 ASCII 的窗口归为 EvalTextOverlapAscii。查询文本审计另列 11 个旧目标中的 ASCII 固定界面文字窗口，来自交货回执和买卖菜单字面。旧目标与旧 query_id 按基线保留。

| UUID | topic | EvalTextOverlap | EvalSampleID | 仅 ASCII 窗口 | 旧目标来源 |
| --- | --- | --- | --- | --- | --- |
| `14f6b066e1af4f30a08811a643d75ac6` | battle_confirmation | 0 | 0 | 0 | — |
| `156c977b07474cbb8522b76abab20f31` | battle_actions | 0 | 0 | 0 | — |
| `22e4f200f87140a0a0bb6d25817261a7` | battle_result_evidence | 0 | 0 | 0 | — |
| `296cfa5801a2467391c58e3ffa816840` | shop_quantity_and_receipt | 0 | 0 | 9 | `v20261102_short_frozen_v4/knowledge_shop_confirm_purchase/extra/named-receipt` |
| `38eb5ece657148e19a8fb92bdce07dff` | shop_purchase | 0 | 0 | 0 | — |
| `39eb9303079e48cfb611461375079d5a` | counter_interaction | 0 | 0 | 0 | — |
| `43a3cb9d8d8d4320afa0ee37991b7ebb` | menu_and_choices | 0 | 0 | 0 | — |
| `58a90b17652343d8a765923bc025bccc` | bag_toss_item | 0 | 0 | 0 | — |
| `851e575bde874f39ba1bfb5247a0858f` | dialogue_interaction | 0 | 0 | 0 | — |
| `8f762decb7c445bf8968c33c28546526` | shop_sell | 0 | 0 | 2 | `v20261102_short_frozen_v4/knowledge_shop_open_buy_menu/extra/named-buy-sell` |
| `91c2ee6d605841e688e4662df910592e` | pc_accessed_recovery | 0 | 0 | 0 | — |
| `929b42457712471da71bb8be157936ed` | party_menu_switch | 0 | 0 | 0 | — |
| `975b211879254c41b3b17cf57d62e3b3` | catching_pokemon | 0 | 0 | 0 | — |
| `a28e7c47a369468badd1fffd526bed02` | items_and_pickups | 0 | 0 | 0 | — |
| `ab83b50b3a2b4bda9c8e6ed0ab7f14e9` | doors_and_warps | 0 | 0 | 0 | — |
| `b4e68608cece42e3b2746712ea4b3651` | explore_and_read | 0 | 0 | 0 | — |
| `d6a983980ce0450db9468a22704dde8b` | bag_use_item | 0 | 0 | 0 | — |
| `dbf19ba560724d2e892bcfab9f3b7078` | pc_menu | 0 | 0 | 0 | — |
| `e208ed0ad8ce4301836aee27c347e074` | movement_and_obstacles | 0 | 0 | 0 | — |
| `e54b64d8c97148949e779a0e665f21c5` | start_menu_navigation | 0 | 0 | 0 | — |
| `e81cf4a76f6d40a6897fdfff334e7a0f` | wild_encounters | 0 | 0 | 0 | — |
| `ecfdbe4026d14abaac938022f259a208` | party_menu_stats | 0 | 0 | 0 | — |
| `f10a7bed36784749927d40a6c9c4bf56` | pokemon_center | 0 | 0 | 0 | — |
| `fa6541eb0add4896bb81fe7de6ba9003` | naming_keyboard | 0 | 0 | 0 | — |
| `fbd62c6a37cc5d7c819798f0f1597156` | map_connections | 0 | 0 | 0 | — |

## 重建和校验

manifest 构造时间为 `2026-11-25T23:37:07+01:00`。25 个 UUID 与库对账一致，只有目标原子的哈希变动。查询与标签、黑名单、关键帧清单及 12 个状态文件均与 936 逐字节一致。以终版关键帧为输入重建的三份构造产物与交付文件逐字节一致，冻结校验器复现 12 帧 SHA-256。

```powershell
$python940 = '../../.venv/Scripts/python.exe'
$base940 = 'evals/memory_store_recall/dataset/v20261124_knowledge'
$source940 = 'evals/memory_store_recall/dataset/v20261125_knowledge'
$data940 = 'evals/memory_store_recall/dataset/v20261125_940_knowledge'
$tmp940 = '.out_e2_1/c940'
$builtAt940 = '2026-11-25T23:37:07+01:00'
& $python940 -B -m scripts.freeze_knowledge_keyframes verify --dataset $data940
& $python940 -B -m scripts.build_knowledge_queries --expand --base "$base940/queries.jsonl" --keyframes $data940 --dataset-name v20261123_knowledge --extra-queries "$source940/queries.jsonl" --annotations "$source940/queries.jsonl" --blacklist "$source940/blacklist.json" --scratch "$tmp940/readme-rebuild-scratch" --built-at $builtAt940 --dataset "$tmp940/readme-rebuilt"
& $python940 -B scripts/check_knowledge_atoms.py
& $python940 -B -m pytest -p no:cacheprovider tests/scripts tests/evals/memory_store_recall --junitxml="$tmp940/readme-junit.xml" --basetemp="$tmp940/readme-pytest-base"
```

JUnit 子集 211 项，失败 0、错误 0、跳过 0。重建及 pytest 用尚不存在的输出目录。

## 本机评测

Meilisearch 1.55.0 只绑定 `127.0.0.1:7700`，MEILI_MASTER_KEY 已设置，`HF_HUB_OFFLINE=1`。使用本机 BAAI/bge-small-zh-v1.5 缓存，revision `7999e1d3359715c523056ef9478215996d62a620`，semantic_ratio 和 ranking_score_threshold 均为 0.5。

```powershell
& $python940 -B -m evals.memory_store_recall.knowledge_recall --dataset $data940 --output "$tmp940/final/recall.json"
```

评测服务日志位于 `eval_results/eval_runs/20261125_233746_077812/`。

## 终版评测

全量 136 条，有 must 111 条。Recall@5 / MRR 为 0.9054 / 0.7042。

用 `int(sha256(sample_id), 16) % 10 < 6` 切分开发集。Recall@5 按查询求 must 命中比例。MRR 按首个 must 的倒数名次计算。两个指标均在有 must 的查询上取均值。

| 划分 | 查询 / 有 must | Recall@5 / MRR | 无答案空返回 | 无答案返回项 | 知识块均值 / 最大字符 | 延迟 P50 / P95（ms） |
| --- | --- | --- | --- | --- | --- | --- |
| development | 88 / 69 | 0.9179 / 0.7222 | 0/19 (0.00%) | 95 | 1302.2 / 1592 | 42.42 / 52.49 |
| validation | 48 / 42 | 0.8849 / 0.6746 | 0/6 (0.00%) | 30 | 1296.5 / 1578 | 43.25 / 64.03 |

最高分取每条查询的最大非空 score。

| 划分 | 类别 | 查询数 | 有最高分数 | min | median | mean | max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| development | 有 must | 69 | 69 | 0.7856 | 0.8358 | 0.8384 | 0.8908 |
| development | 无答案 | 19 | 19 | 0.7728 | 0.8150 | 0.8130 | 0.8784 |
| validation | 有 must | 42 | 42 | 0.7889 | 0.8480 | 0.8491 | 0.9009 |
| validation | 无答案 | 6 | 6 | 0.7798 | 0.8261 | 0.8177 | 0.8472 |

以下查询达到 250 ms 延迟记录线。

| 划分 | 查询 | 耗时（ms） |
| --- | --- | --- |
| validation | `v20261102_short_frozen_v4/knowledge_wild_encounter/run` | 5119.61 |

## E2.5 三组对照

A 为旧查询中 relevant（UUID 与 grade）、gaps、category 和 category_literal 均相同的记录，B 为其余旧查询，C 为新增。925b 的 A 组基线用同一批查询 ID 从逐查询报告重算。

| 划分 | 组 | 查询 / 有 must | Recall@5 / MRR | 925b 同组 |
| --- | --- | --- | --- | --- |
| development | A | 51 / 39 | 0.9530 / 0.7329 | 0.9530 / 0.7842 |
| development | B | 22 / 17 | 0.7745 / 0.6618 | — |
| development | C | 15 / 13 | 1.0000 / 0.7692 | — |
| development | C 专名 | 6 / 6 | 1.0000 / 0.7917 | — |
| development | C 改写 | 6 / 6 | 1.0000 / 0.7917 | — |
| development | C 变长 | 1 / 1 | 1.0000 / 0.5000 | — |
| development | C 无答案 | 2 / 0 | — / — | — |
| validation | A | 27 / 21 | 0.9603 / 0.7857 | 0.9603 / 0.8175 |
| validation | B | 16 / 16 | 0.7500 / 0.5156 | — |
| validation | C | 5 / 5 | 1.0000 / 0.7167 | — |
| validation | C 专名 | 2 / 2 | 1.0000 / 0.6667 | — |
| validation | C 改写 | 2 / 2 | 1.0000 / 0.6250 | — |
| validation | C 变长 | 1 / 1 | 1.0000 / 1.0000 | — |
| validation | C 无答案 | 0 / 0 | — / — | — |

以下列出 A 组相对 925b 发生 Recall@5 下降或首个 must 名次后移的查询。新进项为前五集合差。

| 划分 | 查询 | Recall@5 | 首个 must 名次 | 新进前五 UUID |
| --- | --- | --- | --- | --- |
| development | `v20261101_mid_frozen_v2/mid_shop_interaction/run` | 1.0000 → 1.0000 | 2 → 3 | `8f762decb7c445bf8968c33c28546526` |
| development | `v20261102_short_frozen_v4/knowledge_shop_open_buy_menu/run` | 1.0000 → 1.0000 | 1 → 3 | `296cfa5801a2467391c58e3ffa816840`, `8f762decb7c445bf8968c33c28546526` |
| development | `v20261102_mid_frozen/mid_shop_interaction/run` | 1.0000 → 1.0000 | 3 → 4 | `8f762decb7c445bf8968c33c28546526`, `296cfa5801a2467391c58e3ffa816840` |
| development | `v20261102_short_frozen_v4/script_pc_withdraw_item_and_log_off/run` | 1.0000 → 1.0000 | 1 → 2 | `e54b64d8c97148949e779a0e665f21c5`, `58a90b17652343d8a765923bc025bccc` |
| development | `v20261102_short_frozen_v4/script_pc_withdraw_pokemon_and_log_off/run` | 1.0000 → 1.0000 | 3 → 4 | `e54b64d8c97148949e779a0e665f21c5` |
| development | `v20261102_short_frozen_v4/script_pc_change_box_and_log_off/extra/named-box` | 1.0000 → 1.0000 | 1 → 2 | `e54b64d8c97148949e779a0e665f21c5`, `58a90b17652343d8a765923bc025bccc` |
| validation | `v20261102_short_frozen_v4/knowledge_shop_cancel_purchase/extra/paraphrase-confirm` | 1.0000 → 1.0000 | 2 → 3 | `8f762decb7c445bf8968c33c28546526`, `296cfa5801a2467391c58e3ffa816840` |
| validation | `v20261102_short_frozen_v4/script_pc_deposit_pokemon_and_log_off/run` | 1.0000 → 1.0000 | 1 → 2 | `e54b64d8c97148949e779a0e665f21c5` |

## Hub 与原子计数

前五次数按每条查询中是否出现该 UUID 计数，相同次数按 UUID 排序。

| 划分 | UUID | topic | Top 5 |
| --- | --- | --- | --- |
| development | `e54b64d8c97148949e779a0e665f21c5` | start_menu_navigation | 54/88 (61.36%) |
| development | `156c977b07474cbb8522b76abab20f31` | battle_actions | 35/88 (39.77%) |
| development | `43a3cb9d8d8d4320afa0ee37991b7ebb` | menu_and_choices | 35/88 (39.77%) |
| development | `14f6b066e1af4f30a08811a643d75ac6` | battle_confirmation | 28/88 (31.82%) |
| development | `e208ed0ad8ce4301836aee27c347e074` | movement_and_obstacles | 24/88 (27.27%) |
| validation | `14f6b066e1af4f30a08811a643d75ac6` | battle_confirmation | 21/48 (43.75%) |
| validation | `43a3cb9d8d8d4320afa0ee37991b7ebb` | menu_and_choices | 21/48 (43.75%) |
| validation | `e54b64d8c97148949e779a0e665f21c5` | start_menu_navigation | 20/48 (41.67%) |
| validation | `156c977b07474cbb8522b76abab20f31` | battle_actions | 17/48 (35.42%) |
| validation | `975b211879254c41b3b17cf57d62e3b3` | catching_pokemon | 17/48 (35.42%) |

| UUID | topic | development | validation |
| --- | --- | --- | --- |
| `14f6b066e1af4f30a08811a643d75ac6` | battle_confirmation | 28 | 21 |
| `156c977b07474cbb8522b76abab20f31` | battle_actions | 35 | 17 |
| `22e4f200f87140a0a0bb6d25817261a7` | battle_result_evidence | 13 | 11 |
| `296cfa5801a2467391c58e3ffa816840` | shop_quantity_and_receipt | 8 | 13 |
| `38eb5ece657148e19a8fb92bdce07dff` | shop_purchase | 13 | 14 |
| `39eb9303079e48cfb611461375079d5a` | counter_interaction | 17 | 12 |
| `43a3cb9d8d8d4320afa0ee37991b7ebb` | menu_and_choices | 35 | 21 |
| `58a90b17652343d8a765923bc025bccc` | bag_toss_item | 17 | 5 |
| `851e575bde874f39ba1bfb5247a0858f` | dialogue_interaction | 20 | 7 |
| `8f762decb7c445bf8968c33c28546526` | shop_sell | 14 | 15 |
| `91c2ee6d605841e688e4662df910592e` | pc_accessed_recovery | 10 | 3 |
| `929b42457712471da71bb8be157936ed` | party_menu_switch | 16 | 3 |
| `975b211879254c41b3b17cf57d62e3b3` | catching_pokemon | 20 | 17 |
| `a28e7c47a369468badd1fffd526bed02` | items_and_pickups | 9 | 6 |
| `ab83b50b3a2b4bda9c8e6ed0ab7f14e9` | doors_and_warps | 13 | 6 |
| `b4e68608cece42e3b2746712ea4b3651` | explore_and_read | 19 | 3 |
| `d6a983980ce0450db9468a22704dde8b` | bag_use_item | 10 | 3 |
| `dbf19ba560724d2e892bcfab9f3b7078` | pc_menu | 23 | 9 |
| `e208ed0ad8ce4301836aee27c347e074` | movement_and_obstacles | 24 | 11 |
| `e54b64d8c97148949e779a0e665f21c5` | start_menu_navigation | 54 | 20 |
| `e81cf4a76f6d40a6897fdfff334e7a0f` | wild_encounters | 11 | 5 |
| `ecfdbe4026d14abaac938022f259a208` | party_menu_stats | 7 | 2 |
| `f10a7bed36784749927d40a6c9c4bf56` | pokemon_center | 18 | 13 |
| `fa6541eb0add4896bb81fe7de6ba9003` | naming_keyboard | 4 | 0 |
| `fbd62c6a37cc5d7c819798f0f1597156` | map_connections | 2 | 3 |

8 个新增原子各自在标 must 的查询中进入前五的次数。

| UUID | topic | development | validation | 全量 | C 组 |
| --- | --- | --- | --- | --- | --- |
| `296cfa5801a2467391c58e3ffa816840` | shop_quantity_and_receipt | 2/6 (33.33%) | 5/5 (100.00%) | 7/11 (63.64%) | 3/3 (100.00%) |
| `58a90b17652343d8a765923bc025bccc` | bag_toss_item | 1/1 (100.00%) | 3/3 (100.00%) | 4/4 (100.00%) | 2/2 (100.00%) |
| `8f762decb7c445bf8968c33c28546526` | shop_sell | 3/3 (100.00%) | 1/1 (100.00%) | 4/4 (100.00%) | 3/3 (100.00%) |
| `929b42457712471da71bb8be157936ed` | party_menu_switch | 5/5 (100.00%) | 0/0（—） | 5/5 (100.00%) | 3/3 (100.00%) |
| `d6a983980ce0450db9468a22704dde8b` | bag_use_item | 2/3 (66.67%) | 0/1 (0.00%) | 2/4 (50.00%) | 2/2 (100.00%) |
| `e54b64d8c97148949e779a0e665f21c5` | start_menu_navigation | 3/3 (100.00%) | 0/0（—） | 3/3 (100.00%) | 2/2 (100.00%) |
| `ecfdbe4026d14abaac938022f259a208` | party_menu_stats | 4/4 (100.00%) | 0/0（—） | 4/4 (100.00%) | 3/3 (100.00%) |
| `fa6541eb0add4896bb81fe7de6ba9003` | naming_keyboard | 2/2 (100.00%) | 0/0（—） | 2/2 (100.00%) | 2/2 (100.00%) |

目标原子的无关命中为进入前五且未被标为 must 或 helpful 的查询。must 名次依次为 `script_open_menu_to/run`、`start-exit-option`、`start-see-team`。

| 划分 | 936 前五占比 | 940 前五占比 | 936 无关命中 | 940 无关命中 | 940 must 名次 |
| --- | --- | --- | --- | --- | --- |
| 全量 | 78/136 (57.35%) | 74/136 (54.41%) | 71 | 67 | 4 / 2 / 2 |
| development | 57/88 (64.77%) | 54/88 (61.36%) | 52 | 49 | 4 / 2 / 2 |
| validation | 21/48 (43.75%) | 20/48 (41.67%) | 19 | 18 | — |

25 个原子的正文字符数（含标题，去除 frontmatter 和首尾空白）均值为 252.96，最大为 392。

## 开发集变体对照

首个 must 名次后移按 A 组含 must 的查询计数。开发集选 V5，稳定复现 936 的 V0 用作当轮对照。V5 的无关命中从 52 降为 49，三条 must 均在前五，A 组 MRR 从 0.7316 升至 0.7329。V6 也满足门槛，无关命中为 50。

| 版本 | 目标原子前五占比 | 无关命中 | 三条 must 名次 | A 组 Recall@5 / MRR | A 组名次后移 vs V0 | A 组名次后移 vs 925b |
| --- | --- | --- | --- | --- | --- | --- |
| 936 | 57/88 (64.77%) | 52 | 4 / 1 / 2 | 0.9530 / 0.7316 | 0 | 7 |
| v0-original | 57/88 (64.77%) | 52 | 4 / 1 / 2 | 0.9530 / 0.7316 | 0 | 7 |
| v1-tags | 40/88 (45.45%) | 36 | >5 / 2 / 5 | 0.9530 / 0.7030 | 3 | 9 |
| v2-heading-body | 47/88 (53.41%) | 44 | >5 / 1 / >5 | 0.9530 / 0.7030 | 3 | 9 |
| v3-compact | 56/88 (63.64%) | 51 | 5 / 2 / 4 | 0.9530 / 0.7030 | 3 | 9 |
| v4-scene | 36/88 (40.91%) | 32 | >5 / 2 / 5 | 0.9530 / 0.7457 | 0 | 5 |
| v5-overlay | 54/88 (61.36%) | 49 | 4 / 2 / 2 | 0.9530 / 0.7329 | 0 | 6 |
| v6-action-evidence | 55/88 (62.50%) | 50 | 4 / 1 / 2 | 0.9530 / 0.7316 | 0 | 7 |
| v7-title-lead | 76/88 (86.36%) | 71 | 2 / 1 / 1 | 0.9530 / 0.6846 | 5 | 12 |

V0 与 V4–V7 只向服务发送开发集查询。选定后在完整终版上评测一次，开发集前五序列与选择时的 V5 逐查询一致。

## 实机复现

- `assets/rom.state` 按 `START, w150`，稳定读数为 `start_menu / choice`，右上角竖排列出 POKéDEX、POKéMON、ITEM、主角名、SAVE、OPTION、EXIT。START 后边框刚出现时曾短暂读到 `none`。V5 标记的是可操作的菜单。
- 同一存档继续 `↑, A, w90`，进入队伍列表并显示 `Choose a POKéMON.`。继续 `B, w90, B, w90`，先回到 START 菜单，再回到 `walk / none`。
- `experiment/oracle_out/new_game_bedroom.state` 按 `START, w180`，菜单稳定读数同为 `start_menu / choice`，无 POKéDEX，首项为 POKéMON。再按 `↑, w30, ↓, w30`，光标从 EXIT 向下绕回 POKéMON。

开发集对照中，V0 与 V4–V7 各有一次首条查询 `v20261102_short_frozen_v4/knowledge_door_transition/run` 超过 250 ms。依次为 3957.40、3474.14、3493.03、3269.34、3365.29 ms。

## 按层级与 topic 汇总

| 层级 | 查询 | 有 must | Recall@5 / MRR |
| --- | --- | --- | --- |
| keyframe | 16 | 15 | 0.9667 / 0.8611 |
| run | 118 | 94 | 0.8936 / 0.6835 |
| task | 2 | 2 | 1.0000 / 0.5000 |

| topic | 查询 | 有 must | Recall@5 / MRR |
| --- | --- | --- | --- |
| bag_toss_item | 4 | 4 | 1.0000 / 1.0000 |
| bag_use_item | 8 | 4 | 0.5000 / 0.5000 |
| battle_actions | 28 | 23 | 0.9565 / 0.8188 |
| battle_confirmation | 5 | 1 | 1.0000 / 0.3333 |
| battle_result_evidence | 12 | 3 | 1.0000 / 0.8333 |
| catching_pokemon | 8 | 7 | 1.0000 / 0.5238 |
| counter_interaction | 25 | 1 | 1.0000 / 0.3333 |
| dialogue_interaction | 15 | 12 | 0.6667 / 0.3569 |
| doors_and_warps | 21 | 7 | 1.0000 / 0.5357 |
| explore_and_read | 4 | 3 | 1.0000 / 0.6111 |
| map_connections | 11 | 5 | 0.6000 / 0.5000 |
| menu_and_choices | 10 | 0 | — / — |
| movement_and_obstacles | 21 | 4 | 1.0000 / 0.8750 |
| naming_keyboard | 4 | 2 | 1.0000 / 1.0000 |
| party_menu_stats | 6 | 4 | 1.0000 / 0.3125 |
| party_menu_switch | 5 | 5 | 1.0000 / 0.8000 |
| pc_accessed_recovery | 12 | 0 | — / — |
| pc_menu | 13 | 13 | 1.0000 / 0.5705 |
| pokemon_center | 16 | 15 | 0.8667 / 0.7111 |
| shop_purchase | 23 | 12 | 0.7500 / 0.2500 |
| shop_quantity_and_receipt | 22 | 11 | 0.6364 / 0.2379 |
| shop_sell | 5 | 4 | 1.0000 / 1.0000 |
| start_menu_navigation | 7 | 3 | 1.0000 / 0.4167 |
| wild_encounters | 5 | 5 | 0.6000 / 0.3667 |

## relabel_log

本段沿用 936。冻结数据内容仅 manifest 更新，评测结果按 940 重算。

覆盖旧版 116 条。UUID 展示前八位，完整 UUID 与理由见 queries.jsonl。四项预裁定在对应查询的依据栏单独注明。

| 旧 query_id | 旧 relevant → 新 relevant | 旧 gaps → 新 gaps | 旧类别 → 新类别 | 依据（原子正文） | 存疑 |
| --- | --- | --- | --- | --- | --- |
| `v20261102_short_frozen_v4/knowledge_wild_encounter/run` | `e81cf4a7` must, `14f6b066` helpful → `e81cf4a7` must, `14f6b066` helpful | ∅ → ∅ | 改写 → 改写 | e81cf4a7「多踏几格后再看画面」。地图 12 的野外步行起点对应草地移动的概率机制，遭遇原子涵盖触发与判定；通用战斗证据有助复核。 | — |
| `v20261102_short_frozen_v4/knowledge_door_transition/run` | `ab83b50b` must, `e208ed0a` helpful → `ab83b50b` must, `e208ed0a` helpful | ∅ → ∅ | 改写 → 改写 | ab83b50b「踩上去时开始切图」。通用避障辅助靠近门口，踩门和切图为同一个进入阶段。 | — |
| `v20261102_short_frozen_v4/knowledge_npc_dialogue/run` | `851e575b` must, `e208ed0a` helpful → `851e575b` must, `e208ed0a` helpful | ∅ → ∅ | 改写 → 改写 | 851e575b「末页读完」。地图 40 无覆盖层，先接近地标再面向人物按键，以出现对话文字为证。 | — |
| `v20261102_short_frozen_v4/knowledge_movement_obstacle/run` | `e208ed0a` must, `fbd62c6a` helpful → `e208ed0a` must, `fbd62c6a` helpful | ∅ → ∅ | 改写 → 改写 | e208ed0a「沿通行格绕开」。绕挡路行的落脚与地形判断由移动原子指导；地图连接只能辅助。 | — |
| `v20261102_short_frozen_v4/knowledge_dialogue_advance/run` | `851e575b` must → `851e575b` must | ∅ → ∅ | 改写 → 改写 | 851e575b「末页读完」。商店起点已经有 dialog 覆盖层，关键是逐句推进并验证对话结束。 | — |
| `v20261101_mid_frozen_v2/mid_shop_interaction/run` | `851e575b` must, `e208ed0a` helpful, `39eb9303` helpful → `851e575b` must, `e208ed0a` helpful, `39eb9303` helpful | ∅ → ∅ | 改写 → 改写 | 851e575b「末页读完」。决定何时算完整交谈的是最后一页与弹框关闭；辨别柜台和绕行只辅助两次同类交互。 | — |
| `v20261028_short_frozen/knowledge_shop_interaction/task/1/1` | `851e575b` must, `e208ed0a` helpful, `39eb9303` helpful → `851e575b` must, `e208ed0a` helpful, `39eb9303` helpful | ∅ → ∅ | 改写 → 改写 | 851e575b「末页读完」。NPC 面前按键并读末页指导顾客交谈，柜台知识只帮助排除店员。 | — |
| `v20261028_short_frozen/knowledge_shop_interaction/task/1/2` | `851e575b` must, `e208ed0a` helpful, `39eb9303` helpful → `851e575b` must, `e208ed0a` helpful, `39eb9303` helpful | 如何用前一 task 的人物位置记录识别尚未交谈的顾客。 → 如何用前一 task 的人物位置记录识别尚未交谈的顾客。 | 改写 → 改写 | 851e575b「末页读完」。末页关框仍是交谈的验收；识别上一位顾客需要前序记录，保留缺口。 | — |
| `v20261102_short_frozen_v4/knowledge_battle_action_menu/run` | `156c977b` must → `156c977b` must | ∅ → ∅ | 专名（RUN） → 专名（RUN） | 156c977b「RUN」。起点是战斗行动菜单，二维坐标决定方向键；成功只看光标落在 RUN。 | — |
| `v20261102_short_frozen_v4/knowledge_battle_fight_menu/run` | `156c977b` must → `156c977b` must | ∅ → ∅ | 专名（FIGHT） → 专名（FIGHT） | 156c977b「FIGHT」。行动菜单原子明确 FIGHT 的位置及确认后应读取招式列表。 | — |
| `v20261102_short_frozen_v4/knowledge_battle_move_select/run` | `156c977b` must, `43a3cb9d` helpful, `22e4f200` helpful → `156c977b` must, `43a3cb9d` helpful, `22e4f200` helpful | ∅ → ∅ | 改写 → 改写 | 156c977b「从它所在行重新数到目标」。定位招式行、发招由行动原子指导；证据原子辅助确认，未要求独立读结果。 | — |
| `v20261102_short_frozen_v4/knowledge_battle_pokemon_switch/run` | `156c977b` must → `156c977b` must | ∅ → ∅ | 改写 → 改写 | 156c977b「从它所在行重新数到目标」。目标用宝可梦列表描述 PKMN 分支；从行动菜单向右进入，再确认选项已变。 | — |
| `v20261102_short_frozen_v4/knowledge_battle_item_use/run` | `156c977b` must → `156c977b` must | ∅ → ∅ | 改写 → 改写 | 156c977b「从它所在行重新数到目标」。打开道具袋对应 ITEM 分支和向下切换光标；物品列表是结果。 | — |
| `v20261102_short_frozen_v4/knowledge_battle_run_attempt/run` | `156c977b` must, `22e4f200` helpful → `156c977b` must, `22e4f200` helpful | ∅ → ∅ | 专名（RUN） → 专名（RUN） | 156c977b「RUN」。从 RUN 选项发起逃跑由行动原子覆盖；结果原子单列成功和失败证据，目标未要求另行判定。 | 逃跑措辞是否含独立验收，留待复核。 |
| `v20261102_short_frozen_v4/knowledge_shop_open_buy_menu/run` | `38eb5ece` must, `43a3cb9d` helpful → `38eb5ece` must, `43a3cb9d` helpful | ∅ → ∅ | 专名（BUY） → 专名（BUY） | 38eb5ece「BUY」。商店选项覆盖层的 BUY 分支通向商品列表；通用选项原子补充如何确认。 | — |
| `v20261102_short_frozen_v4/knowledge_shop_select_item/run` | `38eb5ece` must, `43a3cb9d` helpful → `296cfa58` must, `38eb5ece` helpful, `43a3cb9d` helpful | ∅ → ∅ | 改写 → 改写 | 296cfa58「×NN」。商品行到报价的画面顺序由“×NN”和“That will be … OK?”连贯覆盖；买入通则和选择框可辅助。 | — |
| `v20261102_short_frozen_v4/knowledge_shop_confirm_purchase/run` | `38eb5ece` must, `e208ed0a` helpful, `39eb9303` helpful → `39eb9303` must, `38eb5ece` must, `e208ed0a` helpful, `296cfa58` helpful | ∅ → ∅ | 改写 → 变长 | 39eb9303「中间隔一格」；38eb5ece「选 BUY」。预裁定第 21 条。地板起点先按“中间隔一格”对柜台开服务，随后按“选 BUY”完成可负担的购买；数量和交货细节为辅助。 | — |
| `v20261102_short_frozen_v4/knowledge_shop_cancel_purchase/run` | `38eb5ece` must, `43a3cb9d` helpful → `38eb5ece` must, `43a3cb9d` helpful, `296cfa58` helpful | ∅ → ∅ | 改写 → 专名（NO） | 38eb5ece「NO」。只有购买原子把“NO”直接连到“退回商品列表”；数量原子可辨认报价页。 | — |
| `v20261102_short_frozen_v4/knowledge_catch_weaken_target/run` | `156c977b` must, `975b2118` helpful, `22e4f200` helpful → `156c977b` must, `975b2118` helpful, `22e4f200` helpful | ∅ → ∅ | 改写 → 改写 | 156c977b「从它所在行重新数到目标」。明确要造成伤害，行动原子负责选招；没有指定某次结果核验，证据辅助。 | — |
| `v20261102_short_frozen_v4/knowledge_catch_throw_ball/run` | `156c977b` must, `975b2118` must → `156c977b` must, `975b2118` must | 选中精灵球后的 USE 子选单及其确认和返回战斗的界面证据。 → 选中精灵球后的 USE 子选单及其确认和返回战斗的界面证据。 | 变长 → 变长 | 156c977b「从它所在行重新数到目标」；975b2118「出现捕捉成功提示」。战斗行动原子给出 ITEM 的移动方向；捕捉原子给出背包里识别及投球。 | — |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_enter/run` | `ab83b50b` helpful, `e208ed0a` helpful, `fbd62c6a` must, `f10a7bed` helpful → `ab83b50b` helpful, `e208ed0a` helpful, `fbd62c6a` must, `f10a7bed` helpful | ∅ → ∅ | 改写 → 改写 | fbd62c6a「大木研究所」。“(23, 25) 的门格”定位常青市中心；通用踩门和中心室内治疗只能辅助。 | — |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_heal/run` | `f10a7bed` must, `851e575b` helpful, `39eb9303` helpful → `f10a7bed` must, `851e575b` helpful, `39eb9303` helpful | ∅ → ∅ | 改写 → 改写 | f10a7bed「选 HEAL」。中心原子给出治疗与恢复证据；新柜台原子说明如何识别护士并发起交互。 | — |
| `v20261101_mid_frozen_v2/mid_walk_to_pallet/run` | `fbd62c6a` must, `ab83b50b` helpful → `fbd62c6a` must, `ab83b50b` helpful | ∅ → ∅ | 专名（大木研究所） → 专名（大木研究所） | fbd62c6a「大木研究所」。路线原子给出沿 1 号道路南下和真新镇研究所的位置，门原子补充切图复核。 | — |
| `v20261101_mid_frozen_v2/mid_heal_buy_return/run` | `f10a7bed` must, `38eb5ece` must, `ab83b50b` helpful, `e208ed0a` helpful, `39eb9303` helpful, `fbd62c6a` must → `f10a7bed` must, `296cfa58` must, `38eb5ece` helpful, `ab83b50b` helpful, `e208ed0a` helpful, `39eb9303` helpful, `fbd62c6a` helpful | 中心、商店到原坐标的往返路线；买两球的数量选择及 400 元扣款核对 → 中心与商店往返并定位原坐标的具体路线。；原子未列精灵球的固定单价或 400 元这一固定金额。 | 变长 → 变长 | f10a7bed「选 HEAL」；296cfa58「×NN」。“选 HEAL”处理全队恢复；“×NN”与 ¥ 同步指导精确买两件。区域导航缺原点回程证据，只作辅助。 | — |
| `v20261102_mid_frozen/mid_catch_then_heal/run` | `975b2118` must, `156c977b` must, `f10a7bed` must, `fbd62c6a` helpful, `ab83b50b` helpful, `39eb9303` helpful → `975b2118` must, `156c977b` helpful, `f10a7bed` must, `fbd62c6a` helpful, `ab83b50b` helpful, `39eb9303` helpful | 捕捉后处理起名并核实队伍新增成员，以及在抓到之后全队满血的证据。 → 捕捉后处理宝可梦昵称页并核实新成员确实加入队伍。 | 变长 → 变长 | 975b2118「出现捕捉成功提示」；f10a7bed「选 HEAL」。预裁定第 3 条。“出现捕捉成功提示”指导捕获收尾；“当前 HP 是否回到上限”指导整队治疗验收。普通战斗行动辅助；新命名原子只覆盖主角和劲敌。 | — |
| `v20261028_mid/mid_customers_hint_buy/run` | `851e575b` must, `f10a7bed` must, `38eb5ece` must, `e208ed0a` helpful, `ab83b50b` helpful, `39eb9303` helpful → `851e575b` must, `f10a7bed` must, `38eb5ece` must, `e208ed0a` helpful, `ab83b50b` helpful, `39eb9303` helpful, `296cfa58` helpful | 把顾客台词中的商品名与在售清单逐项对应，并核对只有该次扣款和背包变化。；常青市内从商店至宝可梦中心的门位及往返路线。 → 把顾客台词中的商品名与在售清单逐项对应，并核对只有该次扣款和背包变化。；常青市内从商店至宝可梦中心的门位及往返路线。 | 变长 → 变长 | 851e575b「末页读完」；f10a7bed「选 HEAL」；38eb5ece「选 BUY」。“末页读完”支持问完顾客，“选 HEAL”负责治疗，“选 BUY”负责指定商品购买；数量页为单件核对的辅助。 | — |
| `v20261102_mid_frozen/mid_cure_poison_budget/run` | `38eb5ece` helpful, `e208ed0a` helpful → `38eb5ece` helpful, `e208ed0a` helpful, `d6a98398` helpful, `ecfdbe40` helpful, `296cfa58` helpful | 在野外背包中对中毒队员使用 ANTIDOTE，并确认状态恢复。；确定是否已持有解毒药、商店售价，以及核对不进中心并总共花费不超过 150。 → 在野外用 ANTIDOTE 对中毒队员解毒的操作。；是否已持有解毒药、其实际售价及总支出不超过 150 的核验。 | 无答案 → 无答案 | 38eb5ece「选 BUY」；e208ed0a「沿通行格绕开」；d6a98398「Use item on which POKéMON?」；ecfdbe40「在 STATS 按 A 打开能力页」；296cfa58「×NN」。“STATUS/”可区分 PSN 与 OK，“×NN”可读报价，背包用药原子只验证回血；具体解毒操作仍缺。 | 回血道具流程能否迁移至解毒，留待复核。 |
| `v20261028_long/long_leave_pallet_town/run` | `ab83b50b` must, `b4e68608` helpful, `851e575b` helpful, `156c977b` helpful → `ab83b50b` must, `b4e68608` helpful, `851e575b` helpful, `156c977b` helpful | 地图 38 主角卧室经楼梯、家门和真新镇北口的具体地图衔接。；由首次北上到大木带路、选初始宝可梦和完成劲敌战的触发顺序及队伍证据。 → 地图 38 主角卧室经楼梯、家门和真新镇北口的具体地图衔接。；由首次北上到大木带路、选初始宝可梦和完成劲敌战的触发顺序及队伍证据。 | 改写 → 改写 | ab83b50b「踩上去时开始切图」。门原子解决从二楼离开和确认切图的共同机制；首只宝可梦取得流程单列缺口。 | — |
| `v20261101_mid_frozen_v2/mid_customers_hint_buy/run` | `851e575b` must, `f10a7bed` must, `38eb5ece` must, `ab83b50b` helpful, `39eb9303` helpful → `851e575b` must, `f10a7bed` must, `38eb5ece` must, `ab83b50b` helpful, `39eb9303` helpful, `296cfa58` helpful | 将顾客说的商品名对应到店内清单 → 将顾客说的商品名对应到店内清单 | 变长 → 变长 | 851e575b「末页读完」；f10a7bed「选 HEAL」；38eb5ece「选 BUY」。“显示完整”引导读顾客台词，“选 HEAL”治队，“选 BUY”找商品；单件数量框提供辅助。 | — |
| `v20261102_mid_frozen/mid_faint_switch_escape/run` | `156c977b` must, `14f6b066` helpful, `22e4f200` helpful → `156c977b` must, `22e4f200` must, `14f6b066` helpful | 倒下后强制换人的菜单与可战斗状态核验 → 倒下后强制换人的菜单与可战斗状态核验 | 改写 → 变长 | 156c977b「从它所在行重新数到目标」；22e4f200「回到可移动的野外画面」。行动原子的“再确认一次 SWITCH”负责战斗换人；结算原子的“回到可移动的野外画面”负责确认结束。 | — |
| `v20261102_mid_frozen/mid_walk_to_pallet/run` | `fbd62c6a` must, `ab83b50b` helpful, `e208ed0a` helpful → `fbd62c6a` must, `ab83b50b` helpful, `e208ed0a` helpful | ∅ → ∅ | 专名（真新镇） → 专名（真新镇） | fbd62c6a「真新镇」。路线原子给出真新镇的大木研究所的位置及入门方式。 | — |
| `v20261102_mid_frozen/mid_heal_buy_return/run` | `f10a7bed` must, `38eb5ece` must, `ab83b50b` helpful, `e208ed0a` helpful, `39eb9303` helpful → `f10a7bed` must, `296cfa58` must, `38eb5ece` helpful, `ab83b50b` helpful, `e208ed0a` helpful, `39eb9303` helpful | 两个球的数量页和回起始坐标的路线 → 返回并辨认最初站立的具体位置。 | 变长 → 变长 | f10a7bed「选 HEAL」；296cfa58「×NN」。“选 HEAL”负责治疗；“×NN”负责两件量的页内选择。回起点没有专门原子。 | — |
| `v20261102_mid_frozen/mid_customers_hint_buy/run` | `851e575b` must, `f10a7bed` must, `38eb5ece` must, `e208ed0a` helpful, `ab83b50b` helpful, `39eb9303` helpful → `851e575b` must, `f10a7bed` must, `38eb5ece` must, `e208ed0a` helpful, `ab83b50b` helpful, `39eb9303` helpful, `296cfa58` helpful | 从商店到中心并返回的具体门位 → 从商店到中心并返回的具体门位 | 变长 → 变长 | 851e575b「末页读完」；f10a7bed「选 HEAL」；38eb5ece「选 BUY」。“最后一页”完成问顾客，“选 HEAL”完成整队治疗，“选 BUY”完成购买；交货提示辅助复核单件买入。 | — |
| `v20261102_mid_frozen/mid_shop_interaction/run` | `851e575b` must, `39eb9303` helpful → `851e575b` must, `39eb9303` helpful | ∅ → ∅ | 改写 → 改写 | 851e575b「末页读完」。柜台原子区分服务人员与普通顾客，并建议重复遇到同一段闲聊时换人；对话原子给出逐页推进与结束证据。 | — |
| `v20261102_short_frozen_v4/knowledge_wild_encounter/extra/unrelated-pc` | ∅ → ∅ | ∅ → ∅ | 无答案 → 无答案 | 能力页的经验只覆盖当前队员，PC 原子不覆盖按属性检索箱内经验。 | — |
| `v20261102_short_frozen_v4/knowledge_wild_encounter/extra/multi-route-center` | `fbd62c6a` must, `f10a7bed` must, `ab83b50b` helpful, `39eb9303` helpful → `fbd62c6a` must, `f10a7bed` must, `ab83b50b` helpful, `39eb9303` helpful | ∅ → ∅ | 变长 → 变长 | fbd62c6a「大木研究所」；f10a7bed「选 HEAL」。地图连接定位城镇与中心；中心原子指导护士接待与治疗。 | — |
| `v20261102_short_frozen_v4/knowledge_door_transition/extra/multi-detour-sign` | `e208ed0a` must, `b4e68608` must, `ab83b50b` must → `e208ed0a` must, `b4e68608` must, `ab83b50b` must | ∅ → ∅ | 变长 → 变长 | e208ed0a「沿通行格绕开」；b4e68608「读出上面的地名」；ab83b50b「踩上去时开始切图」。避障找通行格、面向告示读字、踩门切图三阶段各由对应原子指导。 | — |
| `v20261102_short_frozen_v4/knowledge_npc_dialogue/extra/unrelated-fishing` | ∅ → ∅ | ∅ → ∅ | 无答案 → 无答案 | 没有钓竿用法、鱼种或掉落条件；眼前 NPC 不提供该动作。 | — |
| `v20261102_short_frozen_v4/knowledge_npc_dialogue/extra/paraphrase-dialogue` | `851e575b` must, `e208ed0a` helpful → `851e575b` must, `e208ed0a` helpful | ∅ → ∅ | 改写 → 改写 | 851e575b「末页读完」。对话原子解释面向目标，逐句推进并核实对话完成。 | — |
| `v20261102_short_frozen_v4/knowledge_movement_obstacle/extra/unrelated-evolution` | ∅ → ∅ | ∅ → ∅ | 无答案 → 无答案 | 库没有交换中的进化触发或结果证据。 | — |
| `v20261102_short_frozen_v4/knowledge_movement_obstacle/extra/paraphrase-detour` | `e208ed0a` must → `e208ed0a` must | ∅ → ∅ | 改写 → 改写 | e208ed0a「沿通行格绕开」。移动原子直接处理撞墙回退、换路径与落点确认。 | — |
| `v20261102_short_frozen_v4/knowledge_battle_action_menu/extra/named-item` | `156c977b` must → `156c977b` must | ∅ → ∅ | 专名（ITEM） → 专名（ITEM） | 156c977b「ITEM」。二维行动菜单中 ITEM 在左下，移动光标即可。 | — |
| `v20261102_short_frozen_v4/knowledge_battle_fight_menu/extra/unrelated-sign` | ∅ → ∅ | ∅ → ∅ | 无答案 → 无答案 | 读路牌原子要求能在室外面向路牌，该冻结战斗帧不能执行从眼前路牌读地名的目标。 | — |
| `v20261102_short_frozen_v4/knowledge_battle_pokemon_switch/extra/named-pkmn` | `156c977b` must → `156c977b` must | ∅ → ∅ | 专名（PKMN） → 专名（PKMN） | 156c977b「PKMN」。PKMN 位于右上，选中后确认新的队伍列表。 | — |
| `v20261102_short_frozen_v4/knowledge_battle_item_use/extra/named-action` | `156c977b` must → `156c977b` must | ∅ → ∅ | 专名（FIGHT） → 专名（FIGHT） | 156c977b「FIGHT」。FIGHT 下方就是 ITEM，确认后重新读取列表。 | — |
| `v20261102_short_frozen_v4/knowledge_battle_run_attempt/extra/unrelated-shop` | ∅ → ∅ | ∅ → ∅ | 无答案 → 无答案 | 商店确认原子的适用画面是商店选项，此帧在战斗中，没有店员报价。 | — |
| `v20261102_short_frozen_v4/knowledge_shop_open_buy_menu/extra/named-buy-sell` | `38eb5ece` must → `38eb5ece` must | ∅ → ∅ | 改写 → 专名（BUY） | 38eb5ece「BUY」。“选 BUY”直接命中买入分支，商品层是同一步进入后的画面。 | — |
| `v20261102_short_frozen_v4/knowledge_shop_select_item/extra/near-price` | `38eb5ece` helpful → `38eb5ece` helpful, `296cfa58` helpful | 完整官方价目表与折扣前价格。 → 完整官方价目表与折扣前价格。 | 无答案 → 无答案 | 38eb5ece「选 BUY」；296cfa58「×NN」。商店原子写“¥ 单价”及当前界面报价，库没有完整目录或折扣前价格。 | — |
| `v20261102_short_frozen_v4/knowledge_shop_confirm_purchase/extra/named-receipt` | `38eb5ece` must → `296cfa58` must, `38eb5ece` helpful, `39eb9303` helpful | ∅ → ∅ | 改写 → 专名（Here you are! Thank you!） | 296cfa58「Here you are! Thank you!」。只有数量与交货原子印有要核对的“Here you are! Thank you!”；买入通则和柜台对齐只辅助。 | — |
| `v20261102_short_frozen_v4/knowledge_shop_cancel_purchase/extra/unrelated-hp` | ∅ → ∅ | ∅ → ∅ | 无答案 → 无答案 | 商店框中没有战斗对象；战斗结果原子也未提供对手确切 HP 读数。 | — |
| `v20261102_short_frozen_v4/knowledge_shop_cancel_purchase/extra/paraphrase-confirm` | `38eb5ece` must, `43a3cb9d` helpful → `38eb5ece` must, `43a3cb9d` helpful | ∅ → ∅ | 改写 → 改写 | 38eb5ece「选 BUY」。购买原子描述取消确认与返回商品列表；通用按键只是辅助。 | — |
| `v20261102_short_frozen_v4/knowledge_catch_throw_ball/extra/outside-calculator` | ∅ → ∅ | ∅ → ∅ | 无答案 → 无答案 | 无算术工具和对应规则。 | — |
| `v20261102_short_frozen_v4/knowledge_catch_throw_ball/extra/multi-wait-run` | `975b2118` must, `156c977b` must, `22e4f200` helpful → `975b2118` must, `156c977b` must, `22e4f200` helpful | ∅ → ∅ | 变长 → 变长 | 975b2118「出现捕捉成功提示」；156c977b「从它所在行重新数到目标」。捕捉原子指导投球等挣脱，战斗行动原子负责挣脱后选择 RUN。 | — |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_enter/extra/outside-train` | ∅ → ∅ | ∅ → ∅ | 无答案 → 无答案 | 无现实车站和列车时刻数据。 | — |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_enter/extra/near-item-location` | ∅ → ∅ | ∅ → ∅ | 无答案 → 无答案 | 拾取原子只覆盖地图上拾得道具，缺月之石进化名单。 | — |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_enter/extra/multi-heal-pc` | `ab83b50b` helpful, `f10a7bed` must, `dbf19ba5` must, `39eb9303` helpful, `91c2ee6d` helpful, `fbd62c6a` must → `ab83b50b` helpful, `f10a7bed` must, `dbf19ba5` must, `39eb9303` helpful, `91c2ee6d` helpful, `fbd62c6a` must | ∅ → ∅ | 变长 → 变长 | f10a7bed「选 HEAL」；dbf19ba5「显示主角名字的 PC 管道具」；fbd62c6a「大木研究所」。地图连接定位中心，治疗原子处理护士，PC 原子独立覆盖道具存取。 | — |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_heal/extra/outside-recipe` | ∅ → ∅ | ∅ → ∅ | 无答案 → 无答案 | 无菜谱、材料或分量数据。 | — |
| `v20261102_short_frozen_v4/knowledge_pokemon_center_heal/extra/named-heal` | `f10a7bed` must → `f10a7bed` must | ∅ → ∅ | 改写 → 改写 | f10a7bed「选 HEAL」。新原子正文已不含 We hope to see you again! 这句护士原文；保留治疗目标的相关原子标注。 | — |
| `v20261102_short_frozen_v4/script_circle_walk/run` | `e208ed0a` must → `e208ed0a` must | 完整绕圈判据与回绕计数 → 完整绕圈判据与回绕计数 | 改写 → 改写 | e208ed0a「沿通行格绕开」。在同图使用可走网格并逐段检查落点，最后比较起点坐标。 | — |
| `v20261102_short_frozen_v4/script_interact_facing/run` | `b4e68608` must, `851e575b` helpful → `b4e68608` must, `851e575b` helpful | ∅ → ∅ | 改写 → 改写 | b4e68608「读出上面的地名」。探索原子直接给出面向路牌按键及读取地名的证据。 | — |
| `v20261102_short_frozen_v4/script_interact_facing/extra/outside-keyboard` | ∅ → ∅ | ∅ → ∅ | 无答案 → 无答案 | 游戏内命名原子不涵盖 Windows 键盘布局设置。 | — |
| `v20261102_short_frozen_v4/script_exit_map/run` | `ab83b50b` must, `e208ed0a` helpful → `ab83b50b` must, `e208ed0a` helpful | 蓝的家在真新镇的确切门位及进门后的地图编号 → 蓝的家在真新镇的确切门位及进门后的地图编号 | 改写 → 改写 | ab83b50b「踩上去时开始切图」。进屋需走上门格并确认切图；移动原子补充同图接近门。 | — |
| `v20261102_short_frozen_v4/script_open_menu_to/run` | `43a3cb9d` must → `e54b64d8` must, `43a3cb9d` helpful | 打开 START 菜单与进入宝可梦列表的实际键序 → ∅ | 改写 → 改写 | e54b64d8「把箭头移到 POKéMON」。“在能走动的画面按 START”以及“把箭头移到 POKéMON”直接覆盖打开野外队伍的完整决策。 | — |
| `v20261102_short_frozen_v4/script_buy_item/run` | `38eb5ece` must, `43a3cb9d` helpful, `39eb9303` helpful → `38eb5ece` must, `43a3cb9d` helpful, `39eb9303` helpful, `296cfa58` helpful | ∅ → ∅ | 改写 → 改写 | 38eb5ece「选 BUY」。“选 BUY”直接指导完整购买；“×NN”可帮助确认手上是单件。 | — |
| `v20261102_short_frozen_v4/script_buy_item/extra/outside-csv` | ∅ → ∅ | ∅ → ∅ | 无答案 → 无答案 | 库中有游戏成交证据，但不存在文件导出或税额字段操作。 | — |
| `v20261102_short_frozen_v4/script_buy_item/extra/multi-talk-then-buy` | `851e575b` must, `38eb5ece` must, `e208ed0a` helpful, `39eb9303` helpful → `851e575b` must, `38eb5ece` must, `e208ed0a` helpful, `39eb9303` helpful, `296cfa58` helpful | ∅ → ∅ | 变长 → 变长 | 851e575b「末页读完」；38eb5ece「选 BUY」。“末页读完”覆盖与两位顾客完整交谈；“选 BUY”覆盖买球；数量和柜台知识为辅助。 | — |
| `v20261102_short_frozen_v4/script_sell_item_and_quit/run` | `38eb5ece` helpful, `39eb9303` helpful → `8f762dec` must, `38eb5ece` must, `39eb9303` helpful | 出售物品的操作、所得金额与库存核验。 → ∅ | 无答案 → 变长 | 8f762dec「I can pay you」；38eb5ece「选 BUY」。出售阶段只有“SELL”和“I can pay you … for that.”对应完整流程；退出阶段由购买通则中的“从买卖选项选 QUIT”指导。 | — |
| `v20261102_short_frozen_v4/script_naming_enter_name/run` | ∅ → `fa6541eb` helpful | 命名键盘字母坐标及提交昵称 → 宝可梦昵称页的标题、键盘适用范围与提交昵称的验收。 | 无答案 → 无答案 | fa6541eb「YOUR NAME?」。冻结起点的标题实读为“YOUR NAME?”，旧目标明确为宝可梦昵称。命名原子只说明主角与劲敌两页，可帮助识别当前页，未覆盖宝可梦昵称。 | 起点页与旧目标的错配留设计 session 处理。 |
| `v20261102_short_frozen_v4/script_switch_send_out/run` | `156c977b` must, `22e4f200` helpful → `156c977b` must, `22e4f200` helpful | 换上 PIDGEY 的战斗状态证据 → ∅ | 改写 → 改写 | 156c977b「从它所在行重新数到目标」。“看到新队员上场的提示或场上队员改变”覆盖派出所选队员；结算原子帮助判别画面。 | — |
| `v20261102_short_frozen_v4/script_switch_send_out/extra/outside-word` | ∅ → ∅ | ∅ → ∅ | 无答案 → 无答案 | 无文档页眉和页码操作。 | — |
| `v20261102_short_frozen_v4/script_bag_use/run` | ∅ → `d6a98398` must | 野外背包使用 POTION 与验证恢复 → ∅ | 无答案 → 改写 | d6a98398「Use item on which POKéMON?」。只有野外背包原子把“USE”后的队员选择和“recovered by”后的读数连起来。 | — |
| `v20261102_short_frozen_v4/script_bag_toss_and_close/run` | ∅ → `58a90b17` must, `e54b64d8` helpful | 背包丢弃两颗与余额核验 → 关闭背包回到 START 菜单的按键与回退证据。 | 无答案 → 改写 | 58a90b17「Threw away」。“×01 加到 ×02”和“Threw away”直接覆盖丢两件与余额复核；START 原子帮助识别返回页。 | 缺少背包退回上级的明确键序。 |
| `v20261102_short_frozen_v4/script_party_switch_and_close/run` | ∅ → `929b4245` must, `e54b64d8` helpful | 队伍列表 SWITCH 选择两个槽位并复核顺序 → 关闭队伍列表回到 START 菜单的按键与回退证据。 | 无答案 → 改写 | 929b4245「Move POKéMON where?」。“Move POKéMON where?”之后第二个槽位决定重排，并可比对两行；START 原子帮助识别返回页。 | 缺少队伍菜单退回上级的明确键序。 |
| `v20261102_short_frozen_v4/script_party_stats/run` | ∅ → `ecfdbe40` must | STATS 的选择与显示身份 → ∅ | 无答案 → 改写 | ecfdbe40「在 STATS 按 A 打开能力页」。“在 STATS 按 A 打开能力页”明确给出查看所选队员资料的路径。 | — |
| `v20261102_short_frozen_v4/script_pc_withdraw_item_and_log_off/run` | `dbf19ba5` must, `91c2ee6d` helpful → `dbf19ba5` must, `91c2ee6d` helpful | 选择 POTION 和数量 1 后复核库存 → 选择 POTION 和数量 1 后复核库存 | 专名（PC） → 专名（PC） | dbf19ba5「PC」。PC 原子解释主角道具 PC、WITHDRAW ITEM 分支及推进 Accessed 对话。 | — |
| `v20261102_short_frozen_v4/script_pc_withdraw_item_and_log_off/extra/near-pc-cap` | ∅ → ∅ | ∅ → ∅ | 无答案 → 无答案 | PC 原子只给出物品存取分支，未列剩余槽位或其读法。 | — |
| `v20261102_short_frozen_v4/script_pc_deposit_item_and_log_off/run` | `dbf19ba5` must, `91c2ee6d` helpful → `dbf19ba5` must, `91c2ee6d` helpful | 确认存入数量 2 → 确认存入数量 2 | 专名（PC） → 专名（PC） | dbf19ba5「PC」。PC 原子覆盖道具存入分支、访问过场与菜单返回，须另核对球数量。 | — |
| `v20261102_short_frozen_v4/script_pc_deposit_item_and_log_off/extra/named-pc` | `dbf19ba5` must, `91c2ee6d` helpful → `dbf19ba5` must, `91c2ee6d` helpful | ∅ → ∅ | 改写 → 改写 | dbf19ba5「显示主角名字的 PC 管道具」。新原子正文已不含 RED's PC 这个主角专名；保留道具 PC 目标的相关原子标注。 | — |
| `v20261102_short_frozen_v4/script_pc_toss_item_and_log_off/run` | `dbf19ba5` must, `91c2ee6d` helpful → `dbf19ba5` must, `91c2ee6d` helpful | 弃置物品的数量与前后库存核验 → 弃置物品的数量与前后库存核验 | 专名（PC） → 专名（PC） | dbf19ba5「PC」。PC 原子说明选择主角 PC 与 TOSS ITEM 子菜单。 | — |
| `v20261102_short_frozen_v4/script_pc_withdraw_pokemon_and_log_off/run` | `dbf19ba5` must, `91c2ee6d` helpful → `dbf19ba5` must, `91c2ee6d` helpful | 按身份定位 PIDGEY 并核对队伍新增 → 按身份定位 PIDGEY 并核对队伍新增 | 专名（PC） → 专名（PC） | dbf19ba5「PC」。PC 原子说明宝可梦存储分支、访问过场和取出菜单。 | — |
| `v20261102_short_frozen_v4/script_pc_deposit_pokemon_and_log_off/run` | `dbf19ba5` must, `91c2ee6d` helpful → `dbf19ba5` must, `91c2ee6d` helpful | 按身份存入 PIDGEY 并验证队伍减少 → 按身份存入 PIDGEY 并验证队伍减少 | 专名（PC） → 专名（PC） | dbf19ba5「PC」。PC 原子给出宝可梦存储及 DEPOSIT PKMN 分支。 | — |
| `v20261102_short_frozen_v4/script_pc_change_box_and_log_off/run` | `dbf19ba5` must, `91c2ee6d` helpful → `dbf19ba5` must, `91c2ee6d` helpful | 箱号 3 的选择与更换后验收 → 箱号 3 的选择与更换后验收 | 专名（PC） → 专名（PC） | dbf19ba5「PC」。PC 原子区分 CHANGE BOX 与存取分支。 | — |
| `v20261102_short_frozen_v4/script_pc_change_box_and_log_off/extra/near-box-cap` | ∅ → ∅ | ∅ → ∅ | 无答案 → 无答案 | PC 原子只给切箱入口，未给 3 号箱容量和剩余空间。 | — |
| `v20261102_short_frozen_v4/script_pc_change_box_and_log_off/extra/named-box` | `dbf19ba5` must, `91c2ee6d` helpful → `dbf19ba5` must, `91c2ee6d` helpful | ∅ → ∅ | 改写 → 改写 | dbf19ba5「显示主角名字的 PC 管道具」。新原子正文已不含 CHANGE BOX 这个菜单字面；保留换箱目标的相关原子标注。 | — |
| `v20261102_short_frozen_v4/script_learn_forget/run` | ∅ → ∅ | 学习招式时定位和忘掉 GUST 的流程 → 学习招式时定位和忘掉 GUST 的流程 | 无答案 → 无答案 | 战斗行动原子只处理已会招式，未覆盖升级后的遗忘页面。 | — |
| `v20261102_short_frozen_v4/script_learn_forget/extra/near-move-pp` | ∅ → ∅ | ∅ → ∅ | 无答案 → 无答案 | 能力原子给出招式列表页，缺 GUST 基础 PP 与强化后上限。 | — |
| `v20261102_short_frozen_v4/script_learn_skip/run` | `43a3cb9d` helpful → `43a3cb9d` helpful | 学习新招时拒绝流程的多层确认与原招保留核验。 → 学习新招时拒绝流程的多层确认与原招保留核验。 | 无答案 → 无答案 | 43a3cb9d「先读箭头落在哪行」。选择框的通用取消可辅助，缺升级招式页拒绝的特定流程和验证。 | — |
| `v20261103_mid_composition/mid_buy_and_cure_poison/run` | `38eb5ece` helpful, `39eb9303` helpful → `38eb5ece` helpful, `39eb9303` helpful, `296cfa58` helpful, `d6a98398` helpful, `ecfdbe40` helpful | 解毒药品和价格；中毒状态与道具生效的读数 → 识别可用的解毒药与售价，并核对总支出不超 150。；从野外背包使用解毒药及其结算文字。 | 无答案 → 无答案 | 38eb5ece「选 BUY」；39eb9303「中间隔一格」；296cfa58「×NN」；d6a98398「Use item on which POKéMON?」；ecfdbe40「在 STATS 按 A 打开能力页」。“¥ 单价”和“STATUS/”辅助核对支出与毒状态；回血流程缺解毒分支，无法独立指导目标采购与解除中毒。 | 回血道具流程能否迁移至解毒，留待复核。 |
| `v20261103_mid_composition/mid_capture_and_heal_party/run` | `156c977b` must, `975b2118` must, `f10a7bed` must, `fbd62c6a` helpful, `ab83b50b` helpful, `39eb9303` helpful → `975b2118` must, `156c977b` helpful, `f10a7bed` must, `fbd62c6a` helpful, `ab83b50b` helpful, `39eb9303` helpful | 捕获后命名画面与全队 HP 验收 → 捕获后若出现宝可梦昵称框，如何走过该框并确认新成员入队。 | 变长 → 变长 | 975b2118「出现捕捉成功提示」；f10a7bed「选 HEAL」。“出现捕捉成功提示”负责捕获；“当前 HP 是否回到上限”负责全队验收。一般战斗菜单仅辅助；目标未要求起名。 | — |
| `v20261103_mid_composition/mid_hint_driven_purchase/run` | `851e575b` must, `38eb5ece` must, `39eb9303` helpful → `851e575b` must, `38eb5ece` must, `39eb9303` helpful, `296cfa58` helpful | 顾客台词与库存逐项对应 → 顾客台词与库存逐项对应 | 变长 → 变长 | 851e575b「末页读完」；38eb5ece「选 BUY」。“等字显示完整”担当顾客线索阶段，“选 BUY”担当购买阶段；交货与件数只是辅助。 | — |
| `v20261103_mid_composition/mid_sell_to_fund_purchase/run` | `38eb5ece` must, `39eb9303` helpful → `296cfa58` must, `38eb5ece` helpful, `39eb9303` helpful, `8f762dec` helpful | 出售筹资时的价格和库存核对；确认原有 ANTIDOTE 未卖出 → 区分必须保留的原有 ANTIDOTE 并与售出后的库存核对。 | 改写 → 改写 | 296cfa58「×NN」。“×NN”直接指导固定买两件；“SELL”只在钱不够时才需要，故辅助。 | 是否需要筹资取决于余额，不提升为必需阶段。 |
| `v20261103_mid_composition/mid_switch_escape_heal/run` | `156c977b` must, `f10a7bed` must, `fbd62c6a` helpful, `ab83b50b` helpful, `39eb9303` helpful, `22e4f200` helpful → `156c977b` must, `22e4f200` must, `f10a7bed` must, `fbd62c6a` helpful, `ab83b50b` helpful, `39eb9303` helpful | 团灭与成功逃跑的区分 → ∅ | 变长 → 变长 | 156c977b「从它所在行重新数到目标」；22e4f200「回到可移动的野外画面」；f10a7bed「选 HEAL」。预裁定第 18 条。“SWITCH”指导战斗换人，“安全脱身”与可移动的野外是排除团灭的证据，“当前 HP 是否回到上限”指导全队验收。 | — |
| `v20261103_mid_composition/mid_find_capture_name/run` | `e81cf4a7` must, `975b2118` must, `156c977b` helpful → `e81cf4a7` must, `975b2118` must, `156c977b` helpful | 命名键盘和 ZHITAO 输入 → 命名键盘和 ZHITAO 输入 | 变长 → 变长 | e81cf4a7「多踏几格后再看画面」；975b2118「出现捕捉成功提示」。“多踏几格”指导遇敌，“出现捕捉成功提示”指导确认入手；“YOUR NAME?”只适用于主角，昵称缺口保留。 | — |
| `v20261103_mid_composition/mid_read_sign_and_arrive/run` | `b4e68608` must, `ab83b50b` must, `e208ed0a` helpful → `b4e68608` must, `ab83b50b` must, `e208ed0a` helpful | 告示内容到具体门位的对应 → 告示内容到具体门位的对应 | 变长 → 变长 | b4e68608「读出上面的地名」；ab83b50b「踩上去时开始切图」。探索原子指导读告示；门格原子指导进入指定建筑；具体地名对应仍缺。 | — |
| `v20261103_mid_composition/mid_pc_withdraw_and_heal/run` | `dbf19ba5` must, `91c2ee6d` helpful → `dbf19ba5` must, `d6a98398` must, `91c2ee6d` helpful, `e54b64d8` helpful | 野外给 BULBASAUR 用药及 HP 变化 → PC 物品清单里选中 POTION 并确认取出一瓶的细节。 | 专名（PC） → 变长 | dbf19ba5「显示主角名字的 PC 管道具」；d6a98398「Use item on which POKéMON?」。“显示主角名字的 PC 管道具”指导取药入口；“Use item on which POKéMON?”指导给指定同伴用药，两阶段独立。 | — |
| `v20261103_mid_composition/mid_clear_bag_and_buy/run` | `38eb5ece` must, `39eb9303` helpful → `58a90b17` must, `296cfa58` must, `38eb5ece` helpful, `39eb9303` helpful | 丢弃一瓶且其他库存不变的操作与判据 → 丢弃、购买后逐项确认其余道具库存不变。 | 改写 → 变长 | 58a90b17「Threw away」；296cfa58「×NN」。“Threw away”负责腾格及余量核对；买入的“×NN”负责固定购买两球。 | — |
| `v20261103_mid_composition/mid_level_and_replace_move/run` | `156c977b` must → `156c977b` must | 学习与替换 GUST 的两层菜单 → 学习与替换 GUST 的两层菜单 | 改写 → 改写 | 156c977b「从它所在行重新数到目标」。行动原子负责战斗选招；升级替换 GUST 的步骤仍缺，保留注明。 | — |
| `v20261103_mid_composition/mid_level_and_keep_moves/run` | `156c977b` must → `156c977b` must | 升级后拒学确认与招式表核验 → 升级后拒学确认与招式表核验 | 改写 → 改写 | 156c977b「从它所在行重新数到目标」。行动原子负责战斗选招；拒学所需界面与确认仍缺，保留注明。 | — |
| `v20261103_mid_composition/mid_pc_deposit_then_capture/run` | `dbf19ba5` must, `e81cf4a7` must, `975b2118` must, `156c977b` helpful, `91c2ee6d` helpful → `dbf19ba5` must, `e81cf4a7` must, `975b2118` must, `156c977b` helpful, `91c2ee6d` helpful | 捕获的新成员进队而非进箱 → 捕获的新成员进队而非进箱 | 变长 → 变长 | dbf19ba5「显示主角名字的 PC 管道具」；e81cf4a7「多踏几格后再看画面」；975b2118「出现捕捉成功提示」。PC 存入释放槽位、草内走动触发随机遭遇、选择球捕捉是三个独立阶段。 | — |
| `v20261103_mid_composition/mid_pc_change_box_withdraw_lead/run` | `dbf19ba5` must, `91c2ee6d` helpful → `dbf19ba5` must, `929b4245` must, `91c2ee6d` helpful, `e54b64d8` helpful | 将取出的 PIDGEY 安排为首位 → 3 号箱的具体导航、识别 PIDGEY 并核对取出结果。 | 专名（PC） → 变长 | dbf19ba5「显示主角名字的 PC 管道具」；929b4245「Move POKéMON where?」。“可存入、取出、放生或切换箱子”覆盖切箱取出入口；“Move POKéMON where?”是重排队首的独立决策。 | — |
| `v20261123_knowledge/kf_wild_grass/1` | `e81cf4a7` must, `14f6b066` helpful → `e81cf4a7` must, `14f6b066` helpful | ∅ → ∅ | 改写 → 改写 | e81cf4a7「多踏几格后再看画面」。主角已经在草格上；遭遇原子的来回走与进入战斗证据直接适用。 | — |
| `v20261123_knowledge/kf_wild_grass/2` | `e81cf4a7` must, `156c977b` must, `14f6b066` helpful, `22e4f200` helpful → `e81cf4a7` must, `156c977b` must, `14f6b066` helpful, `22e4f200` helpful | ∅ → ∅ | 变长 → 变长 | e81cf4a7「多踏几格后再看画面」；156c977b「从它所在行重新数到目标」。草地移动阶段由遭遇原子指导；尝试 RUN 由战斗行动原子指导。 | — |
| `v20261123_knowledge/kf_battle_menu/1` | `156c977b` must, `22e4f200` helpful → `156c977b` must, `22e4f200` helpful | ∅ → ∅ | 专名（RUN） → 专名（RUN） | 156c977b「RUN」。光标在左下 ITEM；RUN 在右边，确认后按文字或场景变化判断。 | — |
| `v20261123_knowledge/kf_battle_menu/2` | `156c977b` must, `14f6b066` helpful → `14f6b066` must, `156c977b` must | ∅ → ∅ | 专名（FIGHT） → 变长 | 14f6b066「已经显示战斗行动菜单」；156c977b「从它所在行重新数到目标」。预裁定第 11 条。“已经显示战斗行动菜单”确认遭遇；“FIGHT 打开招式列表”指导独立的菜单动作。 | — |
| `v20261123_knowledge/kf_fight_menu/1` | `156c977b` must, `22e4f200` helpful → `156c977b` must, `22e4f200` helpful | GROWL 降低攻击力的文字证据 → GROWL 降低攻击力的文字证据 | 改写 → 改写 | 156c977b「从它所在行重新数到目标」。行动原子说明竖排招式列表与确认；结果原子说明用能力变化文字核对效果，但没有记录 GROWL 的具体效果。 | — |
| `v20261123_knowledge/kf_fight_menu/2` | `156c977b` must, `22e4f200` helpful → `156c977b` must, `22e4f200` must | ∅ → ∅ | 改写 → 变长 | 156c977b「从它所在行重新数到目标」；22e4f200「回到可移动的野外画面」。“按想用的招式所在行移动”负责首招选择；“对手血条缩短”负责明确要求的出招及伤害核验。 | — |
| `v20261123_knowledge/kf_item_bag/1` | ∅ → `d6a98398` helpful | POTION 回复 HP 的数值 → POTION 回复 HP 的数值 | 无答案 → 无答案 | d6a98398「Use item on which POKéMON?」。“recovered by”指导读用药后的实测变化，正文没有 POTION 固定回复量，目标要求事先查具体量。 | — |
| `v20261123_knowledge/kf_switch_menu/1` | `156c977b` must, `22e4f200` helpful → `156c977b` must, `22e4f200` helpful | ∅ → ∅ | 改写 → 改写 | 156c977b「从它所在行重新数到目标」。换人列表是竖排；按下移到第二项后确认，观察是否换场。 | — |
| `v20261123_knowledge/kf_catch_ball_throw/1` | `975b2118` must → `975b2118` must | ∅ → ∅ | 改写 → 改写 | 975b2118「出现捕捉成功提示」。投球结果要看捕获或挣脱文字，使用球的提示只说投球已经开始。 | — |
| `v20261123_knowledge/kf_shop_buy_menu/1` | `38eb5ece` must → `296cfa58` must, `38eb5ece` helpful | ∅ → ∅ | 改写 → 改写 | 296cfa58「×NN」。起点已经在商品层；“×NN”到“That will be … OK?”完整指导推进到账单确认。 | — |
| `v20261123_knowledge/kf_shop_confirm/1` | `38eb5ece` must, `43a3cb9d` helpful → `296cfa58` must, `38eb5ece` helpful, `43a3cb9d` helpful | ∅ → ∅ | 改写 → 专名（YES） | 296cfa58「YES」。“在 YES 按 A 成交”连着“─MONEY─ 减少”和交货提示，覆盖已在确认框的终局核验。 | — |
| `v20261123_knowledge/kf_pokecenter_heal/1` | `f10a7bed` must, `ab83b50b` helpful → `f10a7bed` must, `ab83b50b` helpful | ∅ → ∅ | 改写 → 改写 | f10a7bed「选 HEAL」。中心原子给出完成台词、恢复状态和离开后切图三项证据。 | — |
| `v20261123_knowledge/kf_pc_menu/1` | `dbf19ba5` must → `dbf19ba5` must | ∅ → ∅ | 改写 → 改写 | dbf19ba5「显示主角名字的 PC 管道具」。新原子正文已不含 WITHDRAW PKMN 这个完整菜单字面；保留宝可梦取出目标的相关原子标注。 | — |
| `v20261123_knowledge/kf_dialogue_choice/1` | `f10a7bed` must, `43a3cb9d` helpful → `f10a7bed` must, `43a3cb9d` helpful | ∅ → ∅ | 改写 → 专名（HEAL） | f10a7bed「HEAL」。“在治疗选择框选 HEAL”并读队伍恢复答复，覆盖该画面内治疗确认。 | — |
| `v20261123_knowledge/kf_door_transition/1` | `ab83b50b` must, `f10a7bed` must, `fbd62c6a` helpful, `39eb9303` helpful → `ab83b50b` must, `f10a7bed` must, `fbd62c6a` helpful, `39eb9303` helpful | ∅ → ∅ | 变长 → 变长 | ab83b50b「踩上去时开始切图」；f10a7bed「选 HEAL」。先用门格原子的 map_id 变化确认切图，再用中心原子找护士并治疗。 | — |
| `v20261123_knowledge/kf_door_transition/2` | `ab83b50b` must → `ab83b50b` must | ∅ → ∅ | 改写 → 改写 | ab83b50b「踩上去时开始切图」。切图后地图和可走格重置，先读新位置再规划动作。 | — |

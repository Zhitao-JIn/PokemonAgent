# 中期任务模拟器核实（按裁决继续）

## 1. 结论

包裹 flag 差分定位到 `0xD74E` bit 1，但从 M1 派生起点只清该位后仍未触发托付；V2 因依赖 item 70 暂缓。V3/M4 起点首次店员交互确认未触发包裹，顾客—治疗—购买 oracle 通过；M3、M5、M2 oracle 也通过。

## 2. V1b–V7 总表

| 项 | 状态 | 一句话证据 |
|---|---|---|
| V1b 诊断 | 不成立 | `D74E` bit1 在托付对话完成时与 item 70 同步出现；清除后从 map 1 (20,26) 进 map 42 (3,7)，600 帧仍为 shop、无 item 70。 |
| V2 交付 | 无法判断 | V1 未取得包裹，按用户裁决暂缓。 |
| V3 顾客 | M4 成立 | 两句台词、治疗和购买通过；M4 起点首次店员交互进入普通商店菜单，无 item 70。 |
| V4 中毒 / M5 | 成立 | 队伍显示 PSN；15→7 HP 往返未倒下；POTION 后仍 PSN，ANTIDOTE 后 `ok`。 |
| V5 抓捕 / M3 | 成立 | 抓捕、拒绝起名、回城治疗完成；回城 25 次均无随机遇敌。 |
| V6 M2 oracle | 成立 | 治疗、买 2 球、回 `(1,20,26)`；钱 2000→1600，球 4→6，队伍满血。 |
| V7 估算对照 | 部分可判断 | M2/M3/M4/M5 有完整 oracle；M1/V2 暂缺。 |

## 3. 不成立或意外前提：现象、证据、影响、最小建议

### 包裹标志差分与 V1b

从 `knowledge_dialogue_advance.state` 推完对话后，背包从 POTION×1 变为 POTION×1、OAK's PARCEL×1；全量事件区 `0xD747–0xD886` 的差异含 `0xD74E: 0x00→0x02`（bit 1）。M1 起点 `0xD74E=0x03`，bit1 已置位。仅将它清除后保存派生 state，sha256=`ed35e44cef1b074c443fe66fc5c840be701ab7781cb7d90db2c1d50ef82d437e`；重新进店后 map42 `(3,7)`、scene `shop`、屏幕解码为空、无托付台词、无 item70；`wait_until_scene(dialog,10s)` 超时 600 帧。说明 bit1 的单独状态不足以使该起点触发；不继续猜其他触发条件。最小建议：由设计侧审视 M1 起点或触发步骤，当前不改判据。

完整 22 个存档的候选位、地图坐标、背包与 item70：

| 存档 | 地图 (x,y) | D74E | bit1 | item70 | 背包 |
|---|---:|---:|---:|---|---|
| `knowledge_battle_action_menu.state` | 12 (12,24) | 0x00 | 0 | 否 | POTION×1 |
| `knowledge_battle_fight_menu.state` | 12 (12,24) | 0x00 | 0 | 否 | POTION×1 |
| `knowledge_battle_item_use.state` | 12 (12,24) | 0x00 | 0 | 否 | POTION×1 |
| `knowledge_battle_move_select.state` | 12 (12,24) | 0x00 | 0 | 否 | POTION×1 |
| `knowledge_battle_pokemon_switch.state` | 12 (13,7) | 0x03 | 1 | 否 | POTION×1, POKé BALL×4 |
| `knowledge_battle_run_attempt.state` | 12 (12,24) | 0x00 | 0 | 否 | POTION×1 |
| `knowledge_catch_throw_ball.state` | 12 (13,7) | 0x03 | 1 | 否 | POTION×1, POKé BALL×4 |
| `knowledge_catch_weaken_target.state` | 12 (13,7) | 0x03 | 1 | 否 | POTION×1, POKé BALL×4 |
| `knowledge_dialogue_advance.state` | 42 (3,7) | 0x00 | 0 | 否 | POTION×1 |
| `knowledge_door_transition.state` | 0 (10,2) | 0x00 | 0 | 否 | 空 |
| `knowledge_movement_obstacle.state` | 12 (9,12) | 0x00 | 0 | 否 | POTION×1 |
| `knowledge_npc_dialogue.state` | 40 (4,4) | 0x00 | 0 | 否 | 空 |
| `knowledge_pokemon_center_enter.state` | 1 (20,26) | 0x03 | 1 | 否 | POTION×1, POKé BALL×4 |
| `knowledge_pokemon_center_heal.state` | 41 (3,3) | 0x03 | 1 | 否 | POTION×1, POKé BALL×4 |
| `knowledge_pokemon_center_heal_injured.state` | 41 (3,3) | 0x03 | 1 | 否 | POTION×1, POKé BALL×4 |
| `knowledge_shop_cancel_purchase.state` | 42 (2,5) | 0x03 | 1 | 否 | POTION×1, POKé BALL×4 |
| `knowledge_shop_cancel_purchase_confirm.state` | 42 (2,5) | 0x03 | 1 | 否 | POTION×1 |
| `knowledge_shop_confirm_purchase.state` | 42 (2,5) | 0x03 | 1 | 否 | POTION×1 |
| `knowledge_shop_interaction.state` | 42 (3,5) | 0x03 | 1 | 否 | POTION×1 |
| `knowledge_shop_open_buy_menu.state` | 42 (2,5) | 0x03 | 1 | 否 | POTION×1 |
| `knowledge_shop_select_item.state` | 42 (2,5) | 0x03 | 1 | 否 | POTION×1 |
| `knowledge_wild_encounter.state` | 12 (13,8) | 0x03 | 1 | 否 | POTION×1, POKé BALL×4 |

### M3 回城路径与起点 HP 读数

捕获后拒绝命名成功：对话 `give a nickname to PIDGEY?`，YES/NO 光标从 YES 按 `down, a`，解码帧回 `scene=walk`，`in_battle=false`，队伍第三只为 PIDGEY 10/15。初次用 `exit_map` 北向只到 `(13,6)` 后 `blocked`；用现有 `walk_to(13,0)` 到达 map1 `(21,35)`，再 `walk_to(23,25)` 进入 map41，`heal_at_center` 通过，队伍全满。派生存档按 `injured_start.py` 只改队伍 HP：队伍 RAM 显示 Bulbasaur 12/25，但同一 battle frame 画面显示 25/25，说明战斗缓存 HP 与队伍 HP 起点不一致；本轮未改第二组地址。若设计要求战斗画面也呈现半血，应另核准 active battle HP 的注入方式；不影响本次终局满血判据。

V3 两句解码台词：固定顾客在玩家 `(3,4)` 朝北：`No! POTIONs are all sold out.`；移动顾客在玩家 `(5,6)` 朝南：`This shop sells many ANTIDOTEs.`。先 `walk_to(5,6)` 抵近、朝南交互，再按 A 关闭台词画面后继续行动。`talk_to_adjacent_npc` 返回 `no_response`，但该调用 observation 解码出完整台词；机械判据据逐帧解码文本判断。移动周期未测出；空转 0–240 帧时 sprite id 4 坐标保持 `(5,7)`。M4 起点首次店员交互另行复核：从 map42 `(3,5)` 到 `(2,5)` 朝西执行 `interact_facing`，解码 `Hi there! May I help you?` 并进入 `shop_items`；`D74E=0x03` 不变，背包无 item 70。故该 M4 存档首次店员交互未触发包裹。

## 4. Oracle 计数、自然边界与随机性

| 任务 | 结果 | oracle_steps | 脚本调用 | 内部按键 | 自然边界 / 备注 |
|---|---|---:|---:|---:|---|
| M1 / V1b | 未通过 | 18 | 2 | 16 | map1→42；停于 shop；V2 未跑。 |
| M2 / V6 | 通过 | 83 | 9 | 74 | map1→41→1→42→1；三个目标边界依次为治疗完成、购买完成、回到起点。 |
| M3 / V5 | 通过 | 61 | 5 | 56 | map12→1→41；抓捕后拒绝起名，队伍治疗至满血。 |
| M4 / V3 | 通过 | 108 | 20 | 88 | 首先店员交互无包裹，后 map42→1→41→1→42；两句台词、满血、ANTIDOTE +1、钱 −100。 |
| M5 / V4 | 通过 | 76 | 9 | 67 | map1→42→1；返回起点再用 POTION 与 ANTIDOTE；未进中心。 |

M3 随机取样（每个空转帧数 5 次）：对手 Pidgey L3，最大 HP 15；25 次 Tackle 的 RAM bytes 均 `[00,0F]→[00,0A]`，即 15→10、伤害 5；样本里回合反击令我方 Bulbasaur HP 12→22（20 次）或 12→21（5 次）。捕获以对话逐字出现 `PIDGEY was caught!` 计成功：空转 0 帧 5/5、7 帧 0/5、13 帧 0/5、29 帧 0/5、53 帧 5/5，总计 10/25。另对捕获后回城治疗路线按空转 0、7、13、29、53 帧各跑 5 次：25/25 完成，随机遇敌 0 次；每组 oracle_steps 分别均为 61、64、64、64、64。以上仅是固定起点与现行 RNG 状态的样本频率，不外推为总体概率。

V4 中毒轨迹：M5 派生起点 Pidgey 15/15 PSN；去店地图42后 11/15，购买 ANTIDOTE 后仍 PSN；离店到 map1 10/15，回到起点 `(20,26)` 为 7/15，无倒下；POTION 后 15/15 但仍 PSN；ANTIDOTE 后 15/15 `ok`。购买花 ¥100，钱 2000→1900，未进入地图41。

## 5. 派生存档

| 路径 | SHA256 | RAM 改动 |
|---|---|---|
| `experiment/mid_verify/states/m1_parcel_flag_cleared.state` | `ed35e44cef1b074c443fe66fc5c840be701ab7781cb7d90db2c1d50ef82d437e` | `0xD74E` bit1：byte `03→01`，bit `1→0`。 |
| `experiment/mid_verify/states/m5_pidgey_poison.state` | `57d61ce0d06f04ed8c1c0393ab12c8504c98ba69c449a8d1b702fe0362c8e934` | `0xD19B`：`00→08`（第二只队伍状态字节）。 |
| `experiment/mid_verify/states/m2_bulbasaur_half_hp.state` | `b3a58c3b4e673d24c8a72aed561cad4e0a3d8916bf781912068ed45dc78981fd` | `0xD16D`：`19→0C`（HP 小端低字节，25→12）。 |
| `experiment/mid_verify/states/m3_bulbasaur_half_hp.state` | `21d8d501f8a2793fe12fd80aa12ff7e3b71c039ceee157d6e808cb081fb65455` | `0xD16D`：`19→0C`（HP 小端低字节，25→12）。 |

## 6. 与 intent 必要下限估算的偏差

- M1：估算 5 次换图、移动≥100步与店内/研究所对话；只测到入店 1 次换图、16 个按键，包裹任务其余无法对照。
- M2：估算 4 次换图、移动≥60步、对话菜单按键≥20；实测 4 次地图切换、74 内部按键、83 oracle_steps，回到精确起点。
- M3：估算 g1 约15–25个 agent 动作、g2 移动约20–30步；完整 oracle 为 61 steps / 56 按键、2 次地图切换；回城样本 25 次均无遇敌。
- M4：估算 4 次换图、移动约35步、对话菜单按键≥25；含首次店员无包裹检查的完整 oracle 实测 4 次换图、108 steps / 88 按键。
- M5：估算 1–2 次换图、移动≥20步、购买/使用菜单按键≥12；实测 map1→42→1 共2次切换，去店16步、离店4步、返起点15步，最终 oracle 76 steps / 67按键。

## 7. max_steps 与 run 预算取值依据

本轮仅报告实测数据，不代设计侧给预算值：M2 为 83 oracle_steps / 74 按键 / 4 地图切换；M3 为 61 / 56 / 2；M4 含首次店员交互检查为 108 / 88 / 4；M5 为 76 / 67 / 2。M3 返程不同空转设置的 oracle_steps 范围为 61–64。M1 自动触发与 V2 无完整数值。

## 8. 与指示有出入处

未调用真实模型；未改动已跟踪文件；未提交或使用 git add。模拟器实例均以 `world._pyboy.stop(False)` 关闭。V2 暂缓；V3 移动顾客周期未测出。

所有结果基于现行等待；世界侧改动合入后需用最终参数复核战斗与治疗段的步数与自然 episode 边界。

证据原始记录：`event_flags.json`、`v1b_result.json`、`independent_probes.json`、`continue_m3_m4.json`、`m4_nonparcel_verification.json`、`m4_clerk_oracle.json`。

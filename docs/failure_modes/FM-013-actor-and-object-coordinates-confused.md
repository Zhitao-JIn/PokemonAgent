# FM-013 执行者站位与交互对象坐标混淆

- 整理日期：2026-10-25（Europe/Berlin）
- 分类：P 规划·拆解与编排 / 规划/对象归属
- 状态：动态 NPC 实例已确认；导航与拆解提示词联合冒烟 3/3 通过，稳定性与独立贡献待测
- 适用边界：本文记录给定版本下的失败模式；历史存在不等于当前仍存在，候选或单次通过不等于稳定修复。

## 现象与触发

把主角相邻站位写成NPC所在格，导致走错位置、转错向或重新规划。
动态对象移动后，先前可站立的相邻格也可能变成对象占用格。
即使执行器收到新地标、N 通行标记和 blocked 返回值，仍可能重复执行旧坐标导航。

## 证据与定位

iter06后续规划纠正第二NPC在(5,7)，原来当成(5,6)；额外移动和拆解导致ACT6→11。

## 根因与确认边界

地图物体坐标、actor所在格、交互触发位置没有分角色解释。
本次动态顾客实例确认了“信息已传入，动作未更新”；上层 task 固定旧坐标与该现象同时存在，
但尚未通过对照实验分离其影响，不能认定它是唯一原因。

## 处理方向与取舍

知识区分对象/主角/交互位置；prompt只写通用角色与证据归属方法，不植入特定样本路线。

## 验收要点

核对对象格、相邻执行格、朝向及实际交互对象，不能以主角站位代替对象身份。
模型回归还需核对同一输入条件下的无进展重复动作数、blocked 后首次改变动作的时机、
最终是否与正确对象完成对话。与本次原始 trace 对比时，分别记录工具和提示词版本；
仅脚本机械测试通过不等于模型已停止重复。

## 原始记录

### 2026-11-02：动态顾客占据原先规划的相邻格

中期单 episode 商店冒烟 time 3：上层把另一顾客写为固定坐标 (5,7)，
执行器原先选择走到 (5,6)。顾客移动至 (5,6) 后，choose 的当前地标、通行图 N
以及上次 blocked 结果均已更新，模型仍重复调用 walk_to(5,6)。
本次证据排除了 choose 没拿到新地图的解释；不能据 blocked 推断货架使整条路不可达。

| 时间点 | 输入中的客观信息 | 模型实际选择 |
|---|---|---|
| 首次接近 | 顾客在 (5,7)，拟站位 (5,6) 尚可走 | walk_to(5,6) |
| 顾客移动后 | 当前地标显示顾客在 (5,6)，该格为 N；玩家在 (3,5) | 仍选 walk_to(5,6) |
| 后续重复 | 历史含 blocked、steps_used=0；当前占用信息持续可见 | 相同调用重复，最终触发 task stalled |

这里没有真实发生玩家与 NPC 重叠：后来玩家到 (5,6) 时，顾客已在 (5,5)。
玩家朝东按 a 无响应，改朝北后出现顾客台词；这是后续朝向问题，需与先前 NPC 占用格导致的 blocked 区分。

修正：walk_to 对当前观测的 N 目标寻找到可达相邻格并返回 adjacent_to_target，
显式提供 target、target_cell、reached_target=false 与实际 final_pos；每步重读地形，
不通过坐标跟踪对象身份，不自动转向或交谈。目标格空出后按原坐标寻路。
decompose v12 要求目标描述动态对象和交互结果，不把临时坐标或按键路线写成硬验收。

验证：静态 NPC、NPC 移入/移出目标、相邻零按键、无可达邻格均有机械测试；
真实商店存档验证了静态/动态目标旁停与墙格 blocked。未重跑模型，
不能据此宣称重复动作率或 judge 准确率已经改善。

### 联合冒烟与 MCP 契约补齐

第一轮模型冒烟 `.tmp/mid_shop_npc_fix_smoke_20261102/` 的正式结果为 3/3 成功，
但 time 1 有三次工具错误：`unknown outcome code: 'adjacent_to_target'`。
原因是 world 的新结果码未同步加入 MCP 信封词表，旁停后的世界状态已改变，但结果被转换为 isError。
这轮保留为缺陷发现记录，不能作为无工具错误的验证。

补齐 MCP 词表及 `ok=true` 语义，增加真实 MCP 会话回归测试后，
复测 `.tmp/mid_shop_npc_fix_mcp_smoke_20261102/`：

| time | act 数 | task 数 | 机械结果 | NPC 旁停返回次数 | MCP 错误 | walk_to blocked |
|---|---:|---:|---|---:|---:|---:|
| 1 | 9 | 2 | pass | 1 | 0 | 0 |
| 2 | 7 | 2 | pass | 1 | 0 | 0 |
| 3 | 10 | 2 | pass | 1 | 0 | 0 |

三次均有 RUN_END，模型为 deepseek-flash，scorer 的重复动作数均为 0，
没有 task/episode/run 错误事件。world/MCP/D9 回归为 347 tests、0 failures、0 errors、0 skipped。
导航与 decompose v12 同时变化，本结果仅验证组合可运行，不分配独立收益，不外推稳定成功率。
完整核对结果见复测目录的 verification.json；两轮 trace 均保留。

证据：`.tmp/mid_single_episode_shop_smoke_20261102/`、
`.tmp/shop_stale_choose_01a19974-cf1d-7045-9a6f-3b4313f2adbd.txt`、
`.tmp/walk_npc_verify_20261102_005635/report.json`。

- [eval_results/overnight3/iter06/ROUND_REPORT.md](../../eval_results/overnight3/iter06/ROUND_REPORT.md)
- [eval_results/overnight3/iter11/ROUND_REPORT.md](../../eval_results/overnight3/iter11/ROUND_REPORT.md)

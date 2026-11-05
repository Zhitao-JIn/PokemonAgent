# FM-065 分层上下文未按 task 补齐静态知识与动态背景

- 整理日期：2026-11-04（Europe/Berlin）
- 分类：M 记忆·上下文与收尾 / 记忆/分层上下文
- 状态：M05 trace 已确认 task9 未收到宝可梦中心位置；分层单次装配已在 main 的 850–853 实现并通过定向验证，M05 原样本尚未重跑
- 适用边界：episode 级信息应支持整局规划；task 级信息应匹配当前子目标。不能把静态地图知识与动态执行历史混为一类，也不能仅凭本次检索无命中断定知识库全局缺条目。

## 现象

M05 的 task9 目标是从 ROUTE_1 前往 Viridian City 的宝可梦中心。task9 有当前坐标 (14,7)、局部 walk map 和同 episode 前序 task 的背景摘要。摘要说明先前向北出图被挡、触发 PIDGEY 战斗；未提供正确出口或中心位置。task9 没有抵达城镇，之后路线尝试耗尽 task 预算。

## Trace 核对

- 本次全部执行在同一个 episode 中；换人、逃跑、寻路期间没有新开 episode。
- episode 在派发 task9 前做了 perceive。task memory 检索返回 task1–task8；task background 使前序寻路失败摘要出现在 task9 的 choose prompt。
- task9 choose prompt 收到局部地图与坐标、前一寻路 task 的失败摘要，以及工具说明。知识检索账的 `refs` 为 `dialogue_interaction.md`、`battle_confirmation.md`、`wild_encounters.md`、`movement_and_obstacles.md`、`menu_and_choices.md`，没有宝可梦中心位置或地图出口路由资料。
- 因而可确认“task9 实际上下文没有可执行的中心定位信息”；不能仅凭此 trace 推断整个记忆库绝无该知识。

## 静态知识与动态背景

- **静态 knowledge**：地图连接、地图/建筑身份、宝可梦中心所在地图、中心入口与护士柜台交互方式等跨 run 仍成立的事实。适合 knowledge 检索；应带地图或场景适用范围，避免把不同版本、起点或地图的路线混用。
- **动态背景索引**：本次 run/episode/task 中实际到过的位置、试过的出口、返回码、遭遇与逃跑结果、当前队伍状态，以及此前 task 的结算摘要。它随执行变化，来源应是本次记录及 TaskMemory / EpisodeMemory，而非静态 knowledge。
- **当前观测**：角色此刻坐标、局部 walk map、scene 与队伍 RAM。每个 task/action 的新鲜观测优先于历史摘要；背景只补历史，不覆盖当前状态。

位置本身也可能有两部分：中心坐标或地图连接是静态事实；本次角色离入口还有多远、哪些路段已经走过则是动态状态。Knowledge 与 background 应通过来源和时间范围区分，不能只按“位置”关键词合并。

## 设计判断与实现

已实现的分层方案为 episode 与 task 装配用途不同的上下文：episode 层首圈装载整局 knowledge 与 episode/task 背景；每个新 task 首次 perceive 时，按“当前 observation + 当前 task goal”检索一次 task 相关 knowledge，并读取一次该 task 的背景索引。task action step 沿用结果，只刷新当前观测并增量归并 task 内工作集；run、episode 层也按作用域只首次装载并吸收子层结算携带的记忆。具体实现与测试记录见 CHANGELOG 850–853。

这可避免长 episode 的全局 query 把导航 task 所需知识挤掉，同时不增加逐键检索开销。检索结果仍须受 `kind`、来源、地图适用条件约束；动态失败经验留在本次 task/episode 背景里，不蒸馏成跨 run 的静态规则。

## 调用成本

task 层的背景索引当前已由 `background_loaded` 保证每个 task 只读一次；其 `read_background_with_directory` 在有候选时会调用 `SelectExpansionPort`，可能产生 selector 模型调用。episode 层的跨 episode 背景读取发生在每次 episode perceive，候选非空时也可能调用 selector；若改为本 episode 只装配一次，反而可能减少重复 selector 调用。新增 task scoped knowledge recall 本身走 memory recall 接口，是否触发远程模型取决于 embedding/reranker provider 配置，不能一概计为一次 LLM 调用。task 级检索还会增加 prompt 素材长度，需统计 token 成本。

## 验证边界

CP1–CP4 的实现有对应 state/trace 契约、各层一次装载测试、工作集增量吸收测试和读账审计；这些证明了实现的调用边界，不证明 M05 task9 的具体 query 一定命中正确地图 knowledge。M05 原始 episode 没有重跑，因此不能声称该样本已修复或任务成功率改善。后续若重跑，应核对 task-scoped query 的 refs 与 choose prompt 是否包含适用地图的中心位置/出口连接信息。

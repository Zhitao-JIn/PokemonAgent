# FM-058 把红家楼层切换误判为已经离开房子

- 整理日期：2026-10-31（Europe/Berlin）
- 分类：J 判定·证据与假阳 / 目标判定/地图语义；次分类：W 世界·观测与脚本
- 状态：723 五分钟探针中已复现；726 增加 map_name 供观察使用，未以同一探针目标复测
- 适用边界：此模式是“真正离开建筑”的假阳性；不是 scene 等待超时本身，也不是 FM-056 中 `exit_map` 的 unsupported_map。

## 现象与触发

探针目标是从阁楼开场并离开房子。角色从 map 38（`REDS_HOUSE_2F`，红家二楼）移动到 map 37（`REDS_HOUSE_1F`，红家一楼）。run judge 把这次 map_id 变化解释成“从房屋内部进入外部”，返回 `goal_done`，于是 harness 正常结束了 run。

但探针定义的完成条件要求到达房子外部地图；实际报告的唯一地图变化是 38→37，`outside_map_id` 仍为 `None`。结束原因因此是 `unexpected_normal_harness_return`，不满足探针的合法结束条件，不能据此认定角色离开了房子。

## 证据与定位

- [probe_723_report.json](../../.worktrees/long-run1-v2/probe_723_report.json)：`initial_map_id=38`、`outside_map_id=null`、唯一变化为 `step=3, 38→37`；`map_id_names` 将 38/37 分别记为红家二楼/红家一楼。
- 同一报告的 `run_end.termination=goal_done`；`run_end.judge_reason` 把 map 37 称为“外部 37”，并以地图编号变化作为离屋证据。
- probe trace 的 run-level `judge_verdict` 在第二个 episode 后给出 `achieved/goal_done`，随后写入 `run_end`；没有观测到外部地图 ID。
- 该版本的 `TaskScene.WALK` 只表示可走动场合，室内和室外均可为 `walk`，不能用它区分房屋内部与户外。

## 根因与确认边界

判定把“地图 ID 发生变化”过度泛化成“已经离开建筑”。当时 judge 输入没有可直接辨认地图含义的 `map_name`，而 `scene=walk` 也不区分室内外，于是内部楼层切换被误认成户外地图。

错误终止发生在 `wait_until_scene(scene=field)` 超时之后；该 timeout 本身没有卡死 harness，但也不能把后续的 `goal_done` 当成正确结论。当前证据可确认假阳性与终止结果，不进一步推断具体 prompt token 如何导致误判。

## 处理方向与取舍

用地图语义或经过验证的室外地图集合判定“离开房子”，不能只依赖 map_id 变化；把 `map_name` 作为观测提供给 judge，有助于区分 `REDS_HOUSE_2F`、`REDS_HOUSE_1F` 与 `PALLET_TOWN`。对探针而言，外部地图 ID 应由证据确认，内部楼层变化不能触发成功退出。726 新增了 map_name 字段，但此失败模式尚未用同一探针目标复验。

## 验收要点

- map 38→37（红家二楼到一楼）继续判为未离屋。
- 从 map 37 到确认的户外地图（例如 map 0，`PALLET_TOWN`）才满足离屋条件。
- 报告中的 `outside_map_id` 与判定依据一致；harness 因 judge `goal_done` 返回但探针条件未满足时，应显式记为探针异常终止，而非成功。

## 原始记录

- [probe_723_report.json](../../.worktrees/long-run1-v2/probe_723_report.json)
- [map-name 字段实现](../../.worktrees/map-name/pokemon_agent/world/interface/domain/map_names.py)

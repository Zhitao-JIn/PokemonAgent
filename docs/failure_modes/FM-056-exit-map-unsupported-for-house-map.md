# FM-056 室内地图未进入 exit_map 白名单导致反复换图失败

- 整理日期：2026-10-31（Europe/Berlin）
- 分类：W 世界·观测与脚本 / 世界脚本/地图切换
- 状态：723 首次长程运行中已复现；根因定位为地图出口表缺项，未验证修复
- 适用边界：这是 `exit_map` 在特定 map_id 上的能力覆盖缺口，不等同于地图切换判定器把一次成功切图误判为失败（见 FM-010）。

## 现象与触发

从真新镇红家一楼（pret/pokered map 37，`REDS_HOUSE_1F`）尝试离开时，模型多次调用 `exit_map()` 或 `exit_map(target_warp=-1)`。脚本每次都返回 `ok=false, code=unsupported_map`，前后 map_id、坐标、scene 与 overlay 不变。失败后同一地图上的后续规划又重复尝试该脚本。

同一长程运行曾通过按键/等待过场从 map 37 转到 map 0（`PALLET_TOWN`），随后又从 map 0 返回 map 37。这说明外部地图确实短暂可见，不能据此推断 `exit_map` 在 map 37 上可用。

## 证据与定位

- 运行：`723-run1-retry1`，trace 位于 `.worktrees/long-run1/.run1_723_retry1/trace/`；对应 act 记录在 `memory/step_memory/`。
- 共 8 次 `exit_map` 调用，分布于 episode 4、7、9、10；参数为空或 `target_warp=-1`。8 次均为 `unsupported_map`，前后状态未变化。
- 这 8 次来自 `.worktrees/long-run1/.run1_723_retry1` 长程运行；5 分钟探针 `.worktrees/long-run1-v2/probe_723_report.json` 没有 `exit_map` 调用。两份记录不能混为同一运行。
- `navigation.py` 通过 `WARPS[map_id]` 查出口表；地图不在表中或出口列表为空时返回 `unsupported_map`。
- 该运行版本的 `warps.json` 没有 `"37"` 项，因此该脚本无从为红家一楼查到出口。失败不是 `target_warp=-1` 选错出口；空参数和该参数都触发同一缺表路径。
- trace 中可见 map 37 → map 0 → map 37 的状态变化：从红家向下并等待场景切换后到达室外，再向上并等待后返回红家。随后 `exit_map` 失败仍发生在 map 37。

## 根因与确认边界

`exit_map` 是依赖静态出口表的白名单脚本，地图 37 未配置。动作能力列表允许模型选择通用 `exit_map`，却没有在当前地图过滤不可用脚本；模型只从运行结果得知不支持，但后续分解仍重复生成该动作。

证据确认了表缺项与脚本返回码。尚未确认红家门口在该工具版本中应配置何种 warp/触发坐标，也未验证在地图外手动走门的通用路线；不可凭记忆补写出口数据。

## 处理方向与取舍

先从 pret/pokered 出口定义与模拟器实测确认 map 37 的出口类型、触发方向和坐标，再补齐 `warps.json` 并加真实状态变化测试。如果设计上不支持该地图，动作空间应明确暴露能力边界，或让 `unsupported_map` 成为规划层停止重复调用的显式负反馈。单独增加 `map_name` 能解释 map_id 对应地点，但不会自动给 `exit_map` 增加出口实现。

## 验收要点

- 表项来源可追溯，目标出口经过 ROM 或模拟器验证。
- 对 map 37 调用 `exit_map` 后，结果要么是依据配置真实切图并返回 `ok`，要么动作空间/反馈能阻止同一不支持调用跨 task 反复出现。
- 验证前后帧的 map_id 和坐标，不以 `scene=walk`、等待结束或“看见室外”代替切图证据。

## 原始记录

- `723-run1-retry1`：`.worktrees/long-run1/.run1_723_retry1/`
- `navigation.py`
- `warps.json`

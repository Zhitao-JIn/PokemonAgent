# FM-057 wait_until_scene 使用了另一套场景词表的 field

- 整理日期：2026-10-31（Europe/Berlin）
- 分类：W 世界·观测与脚本 / 世界脚本/场景词表
- 状态：723 五分钟探针中已复现；脚本等待超时，未改词表或加别名
- 适用边界：`wait_until_scene` 比较的是 `WorldConsole.scene()` 返回的 `TaskScene.value`，不是 episode 观测里的 `Facts.Scene`。

## 现象与触发

探针 step 2 调用了 `wait_until_scene(scene="field")`。该脚本按帧等待场景字符串相等；这次调用返回 `code=timeout`，决策结束时观测到的 scene 是 `transition`，而不是 `field`。

## 证据与定位

- [探针报告](../../.worktrees/long-run1-v2/probe_723_report.json)：最后一个决策为 `wait_until_scene(scene=field)`，记录 scene 为 `transition`。
- 同一探针 trace 的 `act_call` 账记录该调用 `ok=false`、`code=timeout`；探针全 trace 的解析错误数为 0。
- 运行版本的 `TaskScene.WALK` 值为 `walk`；`WorldConsole.scene()` 返回 `classify_scene(...).value`；`wait_until_scene` 对 `console.scene() == scene` 做严格相等比较，超时默认值为 10 秒。
- `Facts.Scene.FIELD = "field"` 属于另一套词表（面向 episode 的事实分类），不是 `TaskScene` 的自由行走值。两套类型名称相近但消费者不同。

## 根因与确认边界

调用方把另一套 scene 方言里的 `field` 传给只接受 task 层场景值的等待脚本。由于参数只是普通字符串且没有枚举校验，错误词项可以进入运行时，直到等待结束才以 timeout 暴露。

此超时没有让 harness 卡住；该探针随后以 `goal_done` 结束。但它不是探针任务成功的证据：报告显示实际结束原因是对 map 38→37 的室内楼层变化判成了完成（见 FM-058）。

## 处理方向与取舍

等待目标应使用当前 `TaskScene` 分类器实际返回的值（自由行走用 `walk`）。不要为了接受错误的 `field` 输入，把 episode 的 `Facts.Scene` 词表混入 task 脚本接口。可在后续接口设计中用受限枚举避免任意字符串静默进入等待循环；本记录不代表已经实施该修复。

## 验收要点

- 在自由行走帧传入 `walk`，等待脚本按预期返回或按真实状态变化停止。
- 传入不属于 `TaskScene` 的字符串时应有明确结果，不应被误解成野外别名。
- 对超时与 harness 终止原因分别记账，不能把脚本 timeout 误记为目标达成。

## 原始记录

- [probe_723_report.json](../../.worktrees/long-run1-v2/probe_723_report.json)
- 运行版本：`.worktrees/long-run1-v2/pokemon_agent/world/scripts/flow.py`、`world/scripts/console_adapter.py`、`world/interface/domain/task_scene.py`、`world/interface/domain/facts.py`

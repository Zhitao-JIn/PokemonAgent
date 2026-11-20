# 单跑 tests/mcpclient/ 的收集路径伪影（intent + spec + plan 合一）

状态：设计（2026-11-20），来源：908 验收时登记的观察（changelog 看板"未做"一行）。

编号：909（一个检查点）。分支 `feat/test-import-fix-909`，worktree `.worktrees/test-import-fix-909`，起点 tag `before-test-import-fix-909-20261120`（c10a930）。

## 一、意图

单独运行 `tests/mcpclient/` 时，`tests/mcpclient/world_tool/test_mcp_world_tool.py` 的两个用例（`test_shop_quit_returns_its_report_over_real_mcp_transport`、`test_shop_quit_rejects_wrong_scene_with_a_named_report`）报 `ModuleNotFoundError: No module named 'test_script_run'`；全量运行时通过。

根因：这两个用例在函数体内写 `from test_script_run import FakeConsole`，即测试文件之间的跨目录 import。`FakeConsole` 早已搬到 `tests/_doubles/world_console.py`（该文件头写明"测试文件之间不许互相 import，共用的替身一律放这里"，`test_script_run.py` 自己也从 `_doubles.world_console` 导入），旧写法只在全量收集恰好把 `tests/world/scripts` 放进 `sys.path` 时才碰巧能解析。`pyproject.toml` 已有 `pythonpath = [".", "tests"]`，`_doubles` 在任何运行方式下都能解析，不需要新增配置。

不做什么：不新增或修改 conftest / pytest 配置；不移动或修改任何替身；不触被测代码；不处理同目录内 `test_evals_checks` 被 6 个文件互相 import 的情况（同目录下能解析，不是本次故障，另行登记）。

## 二、规格

- T1 `tests/mcpclient/world_tool/test_mcp_world_tool.py` 中两处 `from test_script_run import FakeConsole` 改为 `from _doubles.world_console import FakeConsole`；其余内容（含函数体内导入的位置、其它 import 与用例逻辑）不变。
- T2 改后单独运行 `tests/mcpclient/world_tool/` 与 `tests/mcpclient/`，两个 `test_shop_quit_*` 不再出现 `ModuleNotFoundError`；全量用例数与基线相同（本次不增不减），失败名单与基线一致。
- T3 注释只放文件头与函数头；变更原因不写进代码，进 changelog。

## 三、计划（一个检查点）

允许清单（超出即停）：
- `tests/mcpclient/world_tool/test_mcp_world_tool.py`

验证：用项目根 venv，分别单跑 `tests/mcpclient/world_tool/` 和 `tests/mcpclient/`，贴 JUnit 数字（读 `<testsuite>` 属性）；全量 JUnit 对照当时 main 的基线（用例数相同）。执行方沙箱里 `test_timeout_discards_the_session_before_the_next_call` 的 0.5 s 时序失败与 eval 服务护栏失败是已知环境因素，记录后继续。

停止条件：立即停——清单外任何文件需要改动（哪怕只改文字或机械后果，也必须先报、等回复再做）；改完仍出现 `ModuleNotFoundError`（贴原始输出）；出现模型请求；git 写操作。

冲突与契约：不触任何契约；当前无在途事项。真实模型 0。

## 四、登记（不在本次范围）

`tests/evals/agent_goal_run/` 下 `test_battle_results.py`、`test_evals_scoring.py`、`test_mechanical_run_scope.py`、`test_npc_interactions.py`、`test_run_stream_isolation.py`、`test_shop_quantity.py` 6 个文件 import `test_evals_checks`（同目录），违反"测试文件之间不许互相 import"，但目前任何运行方式下都能解析。是否把其中共用的帧 / 事件构造函数搬进 `tests/_doubles/` 另行决定。

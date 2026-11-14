# 审查修复工作线（2026-11-09）

把 `2026-11-09_module_review.md` 的发现拆成可独立立项的工作线。每条线单独走 intent → spec → plan → 派工。reviewer 不在内（整体重写）。

| 线 | 名称 | 覆盖的总表项 | 主要触及 | 依赖 / 待定 |
|---|---|---|---|---|
| L1 | 模型调用失败语义与降级留痕 | 3、5，§11 summary 解析，warning 账 | `brain/providers.py`、`brain/brain.py`、`direct/brain_tool.py` | 无，先做 |
| L2 | 记录身份与跨 run 隔离 | 1 | `build.py`、`settings`、`memory/recall.py`、`harness/*/dispatch*`、`absorb_task` | 已确认本地生产 run 前会清库：降为缺防护，排在后面；仍需定 run_id 生成口径 |
| L3 | trace 退出控制路径 | 2，§6 trace id 进 prompt | `harness/episode/act/settle_task_error.py`、`harness/run/review_and_judge`、`harness/run/run_entry.py`、judge prompt | 复核依据那一处随 reviewer 重写 |
| L4 | world 与 MCP 通道 | 6、6a、10、17、17a | `mcp_servers/world_server.py`、`world/pyboy_world.py`、`mcpclient/*` | 需定 reset/load_state 帧口径 |
| L5 | P-2 清理（ROADMAP CP5） | 7、13、13b，P3 死代码 | prompt 旧版本、schemas、trace、direct、world 兼容逻辑、verify 链、render_history | 按 ROADMAP 既定顺序；与几乎所有线冲突，须在 L1 之后、其余之前串行 |
| L6 | 配置单一来源 | 8、9、11 | `settings`、各工厂与构造函数、ExecutorBridge、eval spaces | L5 之后 |
| L7 | 类型化契约 | 13a，ModelCall | `FromHarnessToGameToolExecuteResp`、trace 请求、`ModelCall` 三份 | L5 之后 |
| L8 | memory 读写代价 | 14、15 | `memory/store.py`、`memory/recall.py` | L2 之后（判重键会变） |
| L9 | 模型输入措辞归位 | 6b、12 | harness 兜底文字、`prompt/budget.py` | L5 之后 |
| L10 | choose 单键契约 | 4 | `harness/task/plan_task`、`Chooser._normalize`、decide_action prompt | 待你判断 `_normalize` 三条规则去留 |

建议顺序：L1 → L5 → L3 → L4 → L10 → L2 → 其余。

## 状态（设计侧维护）

| 线 | 状态 | 备注 |
|---|---|---|
| L1 | 已完成并合入 | 880–882 |
| L5 | 已完成并合入 | 884–886，`docs/p2_cleanup/` |
| L3 | 已完成并合入 | 887–888，`docs/trace_exit/`；`reviewing.py` 的 `read_events` 留给 Companion 线 |
| L4 | 已完成（889 合入 2d1a7ce，890 合入 17e3a47） | `docs/world_mcp/`；总表 17 决定"不改，接受现状"，不并入；Windows 冒烟 A 待用户跑，B 因脚本自 754/802 起过时不跑 |
| L10 | 已完成（891 合入 c78ad74，892 合入 dad52c9，893 合入 2411bd4） | `docs/choose_single_key/`；`Action` 与 world `step`/`press` 单键，删 `action_limits`；当前接口文档已同步，历史派工文档已标注；Windows 冒烟 A 待用户跑 |
| L2 | 已完成（894 合入 3af6bf4，895 合入 cad50be） | `docs/run_identity/`；run_id 重名守卫（`MemoryToolPort.run_exists`、`RunIdConflict`，`run_run` 入口）+ 记忆判重/单调性/读取点带完整路径；L8 里"判重键会变"这部分已由 L2 覆盖；合入后须重启本机记忆服务，旧库按约定清库；Windows 冒烟待用户跑 |
| L6 | 已完成（896–900，最终合入 da4e17f） | 配置显式化、移除运行期知识库写入及 ExecutorBridge；memory_store_recall 旧数据集按用户决定删除，后续重建 |
| L7 | 已完成（901，合入 d11a0b1） | 脚本结果、模型调用账和 trace 请求类型化；trace 事件格式保持不变；`docs/typed_contracts/`（事后补写） |
| L9 | 已完成（902，合入 70eac4d） | 模型输入文案归位；异常原始详情留在错误账和日志，不再送入摘要素材；`docs/prompt_boundaries/`（事后补写） |
| L8 | 已完成（903，合入 2115a07） | 索引增量、目录轻量读取和批量刷新；判重键部分已由 L2 覆盖；`docs/memory_cost/`（事后补写） |

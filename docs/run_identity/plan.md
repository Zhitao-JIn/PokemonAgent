# 记录身份与跨 run 隔离（L2）plan

## CP1（编号 894）：存在性探针与入口守卫
允许清单（执行时以派工为准，初稿）：
- `pokemon_agent/errors.py`
- `pokemon_agent/schemas/harness/` 与 `pokemon_agent/schemas/memory/` 下对应的 RunExists 请求 / 响应模型及出口
- `pokemon_agent/direct/interface/ports.py`
- `pokemon_agent/memory/recall.py`、记忆 MCP 服务与本地 / tool 适配文件
- `pokemon_agent/harness/run/run_entry.py`
- 对应测试文件
验收：`tests/memory`、`tests/harness`、`tests/direct`、`tests/mcp*` 目录 JUnit；Linux 基线失败不算回归。

## CP2（编号 895）：完整路径判重与补读
- `pokemon_agent/memory/recall.py`（D3、D4）
- `pokemon_agent/harness/memory_reads.py`、`absorb_task.py`、`absorb_episode.py`、`leave_chapter.py`、`retrieve_task_memories.py`、`read_plan_context.py`、`retrieve_act_memories.py`（D5）
- 对应测试文件
验收：同 CP1 + 双 run 同库的构造用例。

## 顺序
CP1 → 合入 → CP2。其后 L6–L9；L8 中与 D3–D5 重叠的部分划掉。

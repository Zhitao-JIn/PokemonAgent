# 配置单一来源（L6）intent

> 状态：CP1–CP5（896–900）已合入；下文的问题描述与当时决定保留为历史背景。当前行为以实现及对应模块规格为准。

来源：`docs/audit/2026-11-09_module_review.md` 总表 8、9、11，§1、§4、§5、§7、§11（规则 B2、B3、A4）；`docs/audit/fix_lines.md` L6。

## 问题
1. **隐式缺省与回退**（违反"值从哪来只看配置文件"）：`ModelsConfig.inherit_retrieve_from_plan` 在未写 `retrieve` 时静默复制 plan 链路；`ModelLink.thinking=False`、`cache_marker=None` 带默认值，与 `AppConfig` 的"零缺省"矛盾；`services.memory_server_url` / `world_server_url` 允许 None，基础 `config.json` 为 null，默认配置不可运行，build 时才报错；`Brain.__init__` 的 `summary_llm or judge_llm`、`plan_llm or judge_llm`，`provider_for` 的 `timeout=45`、`max_tokens=None`、`thinking=False`；各处 `root=None`、`registry=None`、`fuse_multiplier` 等构造默认值。
2. **绕过 settings 的环境变量**（第三配置来源）：`POKEMON_EVAL_MEMORY_SPACE`（`mcpclient/memory_local.py`）、`MCP_WORLD_CLIENT_ID`（`mcpclient/world_tool.py`）、`EXECUTOR_BRIDGE_DIR` / `EXECUTOR_BRIDGE_TIMEOUT_S`（`brain/providers.py`）。
3. **死字段**（2026-11-12 复核：`retry.perception_max_retries`、`ThinkingNode` 的 `episode.verify` / `task.verify` 已不存在；`debug.image_dump_dir` 仍有读取方，保留）。
4. **运行期可写知识库**：`memorize kind="knowledge"` 与 `StoreKnowledge*` 信封，全仓无调用方，与"知识库只由人维护"冲突。
5. **评测辅助混在生产选型表里**：`ExecutorBridgeProvider`（707 号加的开发辅助），只被它自己的测试、两个脚本和 `docs/eval/executor_bridge/spec.md` 使用，配置与数据集都没引用。

## 目标
- 配置值只来自配置文件；缺省值一律删除，缺项即加载失败。
- 环境变量不再是配置来源（API key 与 Langfuse 凭据除外，它们是密钥，按既有做法留在环境变量）。
- 死字段与零调用的运行期写知识库路径、ExecutorBridge 整条删除。

## 已决定（用户，2026-11-12）
- `inherit_retrieve_from_plan` 删除；`config.json` 显式写 retrieve，**与现状等效**（当前实际是复制 plan 链路：deepseek-flash、thinking=on）。
- `ExecutorBridge` **整条删除**（provider、`_executor_role` 回溯、环境变量、两个脚本、它的测试）；原规格现已标为历史文档。
- 评测专用面：**只把环境变量改成配置**（`POKEMON_EVAL_MEMORY_SPACE`、`MCP_WORLD_CLIENT_ID`）；`--eval-spaces`、`x-eval-space` 头、`POKEMON_EVAL_CONTROL_SECRET` 与主配置里的 `eval_*` 键整体搬出生产，**不在本线**，留给后续独立一条。
- 运行期写知识库（审计 11）**放进本线删除**。

## 检查点
- CP1：settings 清理——`inherit_retrieve_from_plan`、`ModelLink` 缺省、`services` URL 必填、死字段。
- CP2：环境变量改配置——`POKEMON_EVAL_MEMORY_SPACE`、`MCP_WORLD_CLIENT_ID`。
- CP3：构造默认值——`root=None`、`registry=None`、`fuse_*`、MCP `recall` 的 `limit`、`select_expansion` 的 `max_ids` 等隐式缺省。
- CP4：brain 隐式回退与 ExecutorBridge 删除——`summary_llm or judge_llm` 等、`provider_for` 缺省、ExecutorBridge 整条。
- CP5：删运行期写知识库。
严格串行；每个检查点独立全绿。

## 不做
- 不改 prompt 与 `registry.json` 的内容；不碰 `reviewer/`（含 `reviewer/__main__.py` 的构造调用，若必须适配先停）。
- 不改 `eval_*` 配置键与 eval spaces / `x-eval-space` / `POKEMON_EVAL_CONTROL_SECRET`（见上）。
- 不动 `LANGFUSE_*`、各厂商 API key 环境变量。
- 不改 `docs/eval/executor_bridge/spec.md`。
- 不留兼容：不保留旧键别名、不为旧配置加容忍。

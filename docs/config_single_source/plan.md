# 配置单一来源（L6）plan

编号：CP1–CP5 = 896–900。五个检查点均已合入；逐项验收相对基线无新增失败。旧 memory_store_recall 数据集已按用户决定删除，待后续重建。

## CP1（896）settings 清理
允许清单（初稿，派工以最终为准）：`pokemon_agent/settings/schema/{models,deployment,loop,app_config,...}.py`（按 rg 判定）、`pokemon_agent/settings/__init__.py`、`pokemon_agent/build.py`、`config.json`、`evals/common/overlay.py`、`tests/_harness_fixtures/app_config.py` 与 `tests/settings/` 及其它因 `ModelLink` 缺省 / services URL / 死字段删除而需机械适配的测试与夹具（类别授权）。
验收：`tests/settings`、`tests/direct`、`tests/brain`、`tests/harness`、`tests/prompt` 目录；`load_config()` 用仓库 config.json 加载；每个 profile 合并后的 `retrieve` 与删除前一致的证明。

## CP2（897）环境变量改配置
`pokemon_agent/mcpclient/memory_local.py`、`mcpclient/world_tool.py`、`pokemon_agent/build.py`、`settings/schema/deployment.py`、`config.json`、`evals/common/{eval_services,shared_memory,world_case,overlay}.py` 及相关测试（类别授权）。

## CP3（898）构造默认值
`direct/trace/`（LocalTrace）、`memory/{store,recall}.py`、`mcp_servers/memory_server.py`、`prompt/` 网关与 `active_versions`、`direct/brain_tool.py`、`select_expansion` 相关文件，及其调用方与测试（类别授权，机械适配）。

## CP4（899）brain 回退与 ExecutorBridge
`brain/brain.py`、`brain/providers.py`、`direct/brain_tool.py`（装配点）、`harness/` 中装配 Brain 的位置；删除：`scripts/bridge_next.py`、`scripts/bridge_reply.py`、`tests/brain/providers/test_executor_bridge.py`（仅此三个文件，用户授权整条删除）。

## CP5（900）删运行期写知识库
`memory/recall.py`、`mcp_servers/memory_server.py`、`mcpclient/memory_{tool,local}.py`、`schemas/harness/` 与 `schemas/memory/` 中的 `StoreKnowledge*` 及出口、`direct/interface/ports.py`、`tests/_doubles/knowledge.py` 及相关测试。

## 顺序
CP1 → CP2 → CP3 → CP4 → CP5；每个合入后再派下一个。之后 L7、L9、L8。

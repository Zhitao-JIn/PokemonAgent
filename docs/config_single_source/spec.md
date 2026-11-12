# 配置单一来源（L6）spec

> 状态：CP1–CP5（896–900）已合入。下文保留派工时的条款；`memory_store_recall` 的旧数据集按用户决定删除，待后续重建。

修订：2026-11-12。依据 `intent.md`。以下条款中凡写"先 rg 判定"的，执行方按全仓扫描确认调用方；拿不到判定依据或需要超出清单改动即停。

## CP1：settings 清理
- **D1**：`pokemon_agent/settings/schema/models.py` 删除 `ModelsConfig.inherit_retrieve_from_plan`。`config.json`（含其中所有已写 `plan` 链路的叠加层 / profile）显式写 `retrieve`，**值与删除前的有效值逐字段相同**（即复制该处 plan 链路）。基础层与每个叠加层各自判定：叠加层改写了 `models.plan` 而未写 `retrieve` 的，补一份同值 `retrieve`，保证删除前后每个 profile 合并后的 `retrieve` 不变；补了哪些处在汇报里逐个列出。
- **D2**：`ModelLink.thinking`、`ModelLink.cache_marker` 去掉默认值，改必填；`config.json` 所有链路显式写出（`thinking` 现状为 false 的写 `false`，`cache_marker` 现状为 None 的写 `null`）。`PlanModelLink` 等子类与 docstring 同步（删除"其余三个位置可以省略"一类描述）。
- **D3**：`services.memory_server_url`、`services.world_server_url` 改为必填 `str`（`min_length=1`，不再允许 None）。基础 `config.json` 填本地开发地址（与 config.json 中现有 profile 使用的 `http://127.0.0.1:18766`（memory）、`http://127.0.0.1:18767`（world）一致）。`build.py` 里因 None 而报的两处"为空"分支随之删除（加载即校验）；`evals/common/overlay.py` 用环境变量给 URL 写 `None` 的写法改为"未设置则不写该键"。`mcpclient` 的构造期 `ValueError` 空串检查保留（外部入口守卫）。
- **D4**：审计列的死字段，复核后现状如下：`retry.perception_max_retries` 与 `ThinkingNode` 里的 `episode.verify` / `task.verify` 在代码与 `config.json` 里**已不存在**（无需处理）；`debug.image_dump_dir` 仍有读取方（`build.py` → `BrainTool.build` → `providers._MultimodalMixin`，`Brain` 带图路径仍可达），**保留不动**。本条只做：`PromptSection.registry` 加 `min_length=1`；`models.py` 模块文档"四个位置"改为实际链路数；`ModelLink` docstring 同步 D2。

## CP2：环境变量改配置
- **D5**：`POKEMON_EVAL_MEMORY_SPACE`（`mcpclient/memory_local.py`）改为 `MemoryTool.build(..., memory_space: str | None)` 的显式形参，值来自新增配置键 `services.memory_space: str | None`（必填键，基础 `config.json` 写 `null`）；`build.py` 把配置值传下去；评测侧原先设环境变量的地方（先 rg 判定：`evals/common/eval_services.py`、`evals/common/shared_memory.py` 等）改为在配置叠加里写 `services.memory_space`。不再读 `os.environ`。
- **D6**：`MCP_WORLD_CLIENT_ID`（`mcpclient/world_tool.py`）：`WorldMcpTool.build(..., client_id: str)` 改必填形参，删掉 `env_str` 回落；`build.py`（唯一装配点）在构造处生成 `f"harness-{os.getpid()}"` 传入；`evals/common/world_case.py` 删除 `os.environ.setdefault("MCP_WORLD_CLIENT_ID", "eval")`，改为显式传 `"eval"`。租约语义不变。

## CP3：构造默认值
- **D7**：删除以下隐式缺省，使调用方必须显式传入（生产装配点本来都传）：`LocalTrace(root=None)`、`LocalMemoryStore` / `MemoryCapability` 的 `root=None`、`fuse_multiplier=3` / `fuse_floor=10`、memory server `recall` tool 的 `limit` 默认 8（改为必填，值由调用方按 `memory.recall_limit` 传）、`PromptGateway(None)` 与 `active_versions(None)` 回落随包 `registry.json`、`BrainTool.build` 的 `prompt_registry=None` 回落及其 `parents[2]` 自推仓库根（改用 `settings.paths.REPO_ROOT` 或由装配点传入）、`select_expansion` 的 `max_ids=2` 默认。每项先 rg 判定调用方；测试里依赖缺省的调用点按机械适配（显式传值）。
- 范围判据：凡"生产总是显式传入"的才删；若发现生产路径依赖某缺省 → 停，报给设计侧裁决。

## CP4：brain 隐式回退与 ExecutorBridge
- **D8**：`Brain.__init__` 删除 `summary_llm or judge_llm`、`plan_llm or judge_llm`，装配点（`BrainTool.build` / `NodeBrainFactory`）显式传入；`provider_for` 删除 `timeout=45`、`max_tokens=None`、`thinking=False` 缺省，调用方显式传。
- **D9**：整条删除 `ExecutorBridgeProvider`：`brain/providers.py` 中的类、选型表 `("executor", ExecutorBridgeProvider)` 项、`_executor_role` 及 `inspect.stack()` 回溯、两个 `EXECUTOR_BRIDGE_*` 环境变量；`scripts/bridge_next.py`、`scripts/bridge_reply.py`、`tests/brain/providers/test_executor_bridge.py`（这是本线唯一允许删除文件的检查点，只限这三个文件）；`Brain` 里与 `_executor_role` 相关的 `"verify"` 角色名一并清理。`docs/` 下的文字不动。

## CP5：删运行期写知识库
- **D10**：删除 `MemoryCapability._memorize_knowledge`、`memorize` 对 `kind="knowledge"` 的分支与 knowledge 判重（`stored` 的 docstring 同步）、MCP `memorize` 工具对 knowledge 的接受、`StoreKnowledge*` 信封及出口、`FromHarnessToMemoryToolMemorizeReq` 中 knowledge 的判别分支。读侧（`recall` 对 knowledge 的语义检索与 `index` / `expand`）不动；知识库仍由人维护的 md 文件提供。测试里用 `memorize` 播种 knowledge 的地方（先 rg，典型 `tests/_doubles/knowledge.py` 的 `seed_knowledge`）改为直接写盘播种，只许机械适配；若无法改 → 停。

## 通则
- **D11 不兼容**：不保留旧键别名；合并后的完整配置含被删键或缺必填键时加载报错（`Section` 为 `extra="forbid"`）。稀疏覆盖按深合并继承基础配置中未覆盖的键；用户替换完整配置时须补齐必填键。
- **D12 hash**：prompt 与 `registry.json` 无改动。
- **D13 验收口径**：每个检查点的完成判据由 plan 与派工消息逐条给出；每个检查点后 `load_config()` 用仓库 `config.json` 加载通过。

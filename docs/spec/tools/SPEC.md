# tools —— 模块规格（P7 拆分后：`direct/` + `mcpclient/`）

> 最后更新：2026-10-01 ｜ 活文档：跟随代码更新，与代码冲突时以代码为准
>
> **P7 拆分定案**（2026-09-30，CHANGELOG 342/344）：原 `pokemon_agent/tools/`
> 一个包拆成两半——**`direct/`**（brain / trace 半边：BrainTool、TraceTool、
> 四张 Port 协议）与 **`mcpclient/`**（memory / world 半边：进程内
> 实现 + MCP 远程门面 + client）。文件名 `tools/SPEC.md` 沿用，讲的是这整个
> 门面层。历史文档里的 `tools/...` 路径引用一律按映射读：
> `tools/brain_tool`→`direct/brain_tool`、`tools/trace`→`direct/trace`、
> `tools/prompts`→`direct/prompts`（595 后已迁至 `prompt/`）、`tools/interface`→`direct/interface`、
> `tools/game_tools`→`mcpclient/game_tools`、`tools/memory_tool`→`mcpclient/memory_local`、
> `tools/backoff`→`backoff`（顶层）。

## 一、职责与边界

门面层是 Harness 与四个独立第三方模块（`brain` / `world` / `memory` / `trace`）
之间**唯一**的一层。它守两条边界：

- **第一跳（harness → 门面）永远是信封**：入参 `FromHarnessToXxxTool*Req`、
  返回 `*Resp`；两半都放发起方（harness），实体住在
  `pokemon_agent/schemas/harness/communication/`。
- **第二跳（门面 → 模块）走裸参数、返回模块自己的类型**，不造第二个信封
  （`GameToolPort.perceive_task` 连 Req 都没有；
  `from pokemon_agent.world import …` 那一跳见各实现文件）。

**跨模块的双向转换只在门面层做**：信封里的领域对象（`Observation` /
`ActionSpace` / `ActMemory`）+ 模块的原生输入（prompt 文本 + 一撮裸字段），
只有 tool 同时认识。四个模块对门面层零 import、`schemas.harness` 对门面层
也没有反向依赖。

**拆分的依赖方向**：`direct/` 认识 brain 与 trace 的形状；`mcpclient/` 认识
world 与 memory 的形状。两半之间**零互相依赖**（唯一的共享件 `backoff.py`
在顶层，只依赖 `config.py`）。装配点 `build.py` 只从两半各 import 工厂。

## 二、目录结构

```
pokemon_agent/direct/                brain / trace 半边（原 tools/ 的上半）
├── brain_tool.py                    BrainTool（容器）＋ 八个能力对象 Planner/Decomposer/Chooser/
│                                    Judger/Reflector/Verifier/Summarizer/TaskSummarizer
├── trace/
│   ├── __init__.py                  TraceTool + _RENDERERS 分派表 + _to_trace_event
│   ├── render.py                    每种账的正文渲染（纯函数）+ _body/_CALL_LINK
│   ├── content.py                   render 的镜像（读侧结构化解析）
│   ├── parse.py / lineage.py / live_feed.py
├── prompts/                         决策 / 判定 / 拆解 / 蒸馏的全部模板与组装函数
│   └── calls/…（.md 模板树）
└── interface/
    ├── __init__.py                  只导出协议
    └── ports.py                     八张单方法大脑口 + GameToolPort / MemoryToolPort / TraceToolPort

pokemon_agent/mcpclient/             memory / world 半边（原 tools/ 的下半）
├── client.py                        McpClient（同步外观 / 异步内核）+ 端点与健康探针
├── world_tool.py                    WorldMcpTool（GameToolPort 的 MCP 远程门面）
├── memory_local.py                  MemoryTool（MemoryToolPort 的 MCP 信封适配层）
├── memory_tool.py                   MemoryMcpTool（MemoryToolPort 的 MCP 远程门面）
└── world_server / memory_server     （住 mcp_servers/，不在本包——列在这里对位）

共享件：
└── backoff.py                       backoff_seconds()（模型重试退避）
```

## 三、四张门面与信封清单

四张协议都在 `direct/interface/ports.py`（`@runtime_checkable Protocol`）。

**大脑能力口（实现是 `direct/brain_tool.py` 的 `BrainTool` 八个能力对象）**——
一口一个方法，重试循环下沉到本层：`plan` / `decompose` / `choose` / `judge` /
`reflect` / `verify` / `summarize` / `summarize_task`，每条签名
`(req: FromHarnessToBrainTool<X>Req) -> …<X>Resp`。各层 runtime 只拿自己用得到的那几个口。
`Chooser` 把动作空间里的脚本条目（world 的 `ActionEntry`，脚本条目统一形状）
转成 brain 的 `ScriptSignature` 随 `keys` 交给 `Brain.choose`；脚本调用
不过 `_normalize` 的按键规则，语义校验归 world 执行器。

**`GameToolPort`（唯一实现 `mcpclient/world_tool.py::WorldMcpTool`，只经 MCP 访问世界）**：

WorldMcpTool 验回 server 的掩码与能力条目后直接返回；按键说明、连按用法与地图规则由
`prompt/` 的注册表版本渲染，客户端不再补文案。
execute 在任何 MCP 调用前按请求观测校验单键掩码或脚本条目，断言执行前置契约；
键动作把 server 的 `data.event` 原样带入 `resp.event`（缺失或 null 为 None），脚本事件仍在 report 中。

| 方法 | 签名 | 信封文件 |
|---|---|---|
| `get_action_space` | `(req: …GetActionSpaceReq) -> …GetActionSpaceResp` | 开放按键的场合按 overlay 给键 + 按场合给脚本条目，所有场合开放方向键、a、b；脚本接管场合另给本场合脚本、关闭 start/select |
| `execute` | `(req: …ExecuteReq) -> FromHarnessToGameToolExecuteResp` | 两形分流：键 → `world/object_events.observe_step`，`event` 带本键裸事件；脚本（统一调用）→ 掩码校验后跑脚本层，`report` 是终态报告（`{ok, code, data, events, calls}`）。MCP 门面调用同名工具并保留报告事件 |
| `reset` | `(req: …ResetReq) -> None` | 只有 Req；绑定起点时额外传 state_base64，未绑定则不加该键 |
| `use_start_state` | `(path: Path \| None) -> None` | WorldMcpTool 扩展入口：读取非空起点字节，每次 reset 持续生效；None 清除 |
| `read_wram` | `() -> bytes` | WorldMcpTool 扩展入口：只读 WRAM，经 MCP 解码并断言长度 8192 |
| `press` | `(segments: list[tuple[str, int]], *, settle=True) -> None` | WorldMcpTool 评测直连口：直接调 server 的 step、带 client_id，不做掩码断言 |
| `call_script` | `(name: str, args: dict) -> dict` | WorldMcpTool 评测直连口：直接调同名脚本 tool、带 client_id，返回完整信封；脚本失败码不抛、server 侧异常上抛 |
| `perceive_task` | `() -> …PerceiveTaskResp` | run / episode / task 统一使用，不调模型、不失败 |
| `evolve` | `(req: …EvolveReq) -> None` | 只有 Req（MCP 面不提供） |
| `save_state` / `load_state` | Req（+Resp） | 路径由 harness 给，本层原子写文件 |

**`MemoryToolPort`（MCP 信封适配层 `mcpclient/memory_local.py::MemoryTool`；
远程委托 `mcpclient/memory_tool.py::MemoryMcpTool`）**——四个方法：
`recall` / `memorize` / `snapshot_memory` / `restore_memory`，Port 信封不变。
服务端默认只注册 recall / memorize，带 `--enable-admin` 才注册 snapshot_memory /
restore_memory；`/health.admin` 报告开关，未开放时门面抛 MemoryAdminDisabled。
管理面传 base64 zip 内容、sha256 与大小，原始 zip 上限 256 MiB；客户端 memory_root
只管本地 snapshots，服务端根由 --memory-root 指定，不依赖共享路径。
服务端 snapshot / restore / memorize 共用一把锁；共用的 MemoryCapability.restore
在删除前拒绝不安全路径，库保持不变，无害杂散条目仍跳过。
详见 `docs/mcp/memory-admin-spec.md` 与 `docs/spec/memory/API.md`。

**`TraceToolPort`（实现 `direct/trace/__init__.py::TraceTool`）**：
`append(req: FromHarnessToTraceToolAppendReq) -> None`（写口唯一）+
`read_events(meta) -> list[TraceEvent]`（分支血缘拼接见 `direct/trace/lineage.py`）。

**信封清单**（`pokemon_agent/schemas/harness/communication/`，一个类一个文件）：

| 门面 | Req 文件 | Resp 文件 |
|---|---|---|
| brain | `FromHarnessToBrainTool{ChooseOnce,Judge,Reflect,Verify,Summarize,SummarizeTask,PlanOnce,Decompose}Req.py` | 同前缀八个 `…Resp.py` |
| game | `FromHarnessToGameTool{GetActionSpace,Execute,Reset,Evolve}Req.py` | `…GetActionSpaceResp.py`、`…PerceiveTaskResp.py`、`…SaveStateResp.py` |
| memory | 14 个 `FromHarnessToMemoryTool*Req.py`（清单见 memory/API.md） | 除三个纯写口外各有 `…Resp.py` |
| trace | `FromHarnessToTraceToolAppendReq.py` | 无（返回 None） |

`ExecuteResp` 带两个可空结果位：`report`（脚本终态报告）/ `event`（本键裸事件，P6）。
`AppendReq` 相应带 `action` / `report` 素材位。

## 四、接线工厂

四个工厂，"这个技能接哪家厂商"的接线知识全收在门面层，装配点
（`pokemon_agent/build.py`）对 `brain`/`world`/`memory`/`trace` 零 import：

| 工厂 | 造什么 | 住哪 |
|---|---|---|
| `BrainTool.build(*, text=…, judge=…, verify=…, plan=…, max_tokens=…)` | `BrainLlmConfig` + providers + `Brain` | `direct/brain_tool.py` |
| `WorldMcpTool.build(*, world_server_url, client_id=None)` | 连接 world server，地址必填；缺地址在装配期抛 `McpTransportError`；`client_id` 缺省优先级 = 参数 > `MCP_WORLD_CLIENT_ID` > `harness-<pid>` | `mcpclient/world_tool.py` |
| `MemoryTool.build(*, memory_server_url, memory_root=None)` | 只经 MCP；地址必填（装配点可读 env `MCP_MEMORY_SERVER_URL`），缺地址即报错 | `mcpclient/memory_local.py` |
| `TraceTool.build(*, run_id, trace_root)` | `LocalTrace` | `direct/trace/__init__.py` |

返回值直接进三个 runtime，大脑按层各造一份（`run_brain` / `episode_brain` /
`task_brain`）。world server 不依赖模型或 prompt。

## 五、跨模块转换规则

- **账的方言搬运**：`direct/brain_tool.py::_adopt()` 把 `brain.interface` 的
  `ModelCall` 转成 `schemas.harness` 的 `ModelCall`；反方向
  `direct/trace/__init__.py::_to_trace_event()`。
- **世界语义 + 存储形状**：`_normalize()`（键链规则，脚本原样放行）、
  `reflect()` 组装 `ActMemory`（`result` 字段 P5 起带脚本结局码）、
  `summarize_task()` / `summarize()` / `decompose()`。
- **记忆过滤**：`_blind()`（剥离 `SNAPSHOT_BLIND`）；`Reflector` 直接用结构化观测组装 `ActMemory`，不再做旧文本投影。
- **动作空间**：`mcpclient/game_tools.py::_action_space()` 调 world 的 `compute_action_space`
  取 `names` / `mask` / `entries`（掩码只由 world 给出，本层不改）；按键帮助、脚本签名与
  静态地图规则由 `prompt/` 的注册表版本渲染，本层不补展示文案。
- **trace 正文**：`direct/trace/render.py` 每渲染函数收 `AppendReq` 吐 `Rendered`；
  `act_call` 按 key / script 两形分支（P5）。
- **文字化**：统一由 `prompt/` 的 `PromptGateway` 按注册表版本渲染；`direct/brain_tool.py`
  只负责把原始对象转成各任务的入参字段，不拼措辞。
- **object 事件（P6）**：判定唯一裁判是 `world/object_events.py::judge_press`；
  逐键路径事件随 `step` 响应（`observe_step`）回 harness，脚本路径随终态报告
  `events[]` 批量——两路在 `store_object_semantic_memory` 汇合，
  `rules.stamp_events` 只补章，不再判定。

## 六、prompts（`prompt/`）

prompt 的唯一出口是 `pokemon_agent/prompt/`：`PromptGateway.render(task, params)` 返回
`RenderedPrompt{text, task, version, hash}`。`pokemon_agent/prompt/registry.json` 决定每个任务 / 片段唯一生效的
版本（`config.json` 的 `prompt.registry` 只指向它，不直接控制版本；要对比就直接改注册表）；任务与片段按版本目录存放（`prompt.md` + `assemble.py`），没有 `version=` 参数，也没有
模块级 prompt 常量。每次模型调用的账带 `prompt_task` / `prompt_version` / `prompt_hash`。
world 与记忆对象只返回字段，措辞和渲染全部在 prompt 模块；`BrainTool` 负责把原始对象转成
入参字段。`decide_action` 的重试段是独立任务 `output_retry`（三条规划/决策链路共用）。

## 七、当前状态与已知缺口

- **四张门面**：`CheckpointToolPort` 已解散；`TraceToolPort` 只剩通用读口
  `read_events`；MCP 面上 world server 共 45 个 tool（原子 7 + release_lease
  + 脚本 37），脚本一次调用占 harness 账一步。
- **模型重试循环在门面层**：`direct/brain_tool.py::_attempt_loop()`；内存观测不调用模型。
- **`render.py` 里的墓碑**：`plan_failed()` / `human_note_injected()`
  `raise AssertionError`，不在 `_RENDERERS` 表。
- **prompt 模块是唯一渲染出口**：`mcpclient` 不再读取 prompt 文案，旧
  `mcpclient.game_tools` 的文案耦合已随 595 删除。

## 八、发现的不一致

1. **`meta` 由谁拼**。`TraceTool.append` 不拼：`direct/trace/__init__.py`
   assert `"run_id" not in req.meta`，`source`/`episode_id`/`task_id`/`step`
   由 harness 一次交齐（`run_id` 由落盘层盖）。
2. **接线工厂的数量与住址**。四个工厂分布在 direct / mcpclient 两处
   （见四）；`docs/spec/memory/PORTS.md` 若仍写"三个"以本文件为准。
3. **world 无 prompt**：模型调用的模板由发起方持有，brain 的多模态图片通道保留。
4. **历史文档冻结**：`docs/checkpoint` / `docs/eval` / `docs/experiences` /
   `docs/perceive` / `docs/web_reviewer` / `docs/HANDOFF_*` / `docs/roadmap/*_archive.md`
   里的 `tools/` 路径引用是过去时的记录，不改——按本文件头部的映射表读。

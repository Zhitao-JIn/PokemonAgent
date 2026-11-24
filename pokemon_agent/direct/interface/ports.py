"""tools 层的对外契约：`GameToolPort`/`MemoryToolPort`/`TraceToolPort` 三张整口，
外加 brain 那族按能力拆开的**七张单方法口**（`PlanPort`/`DecomposePort`/`ChoosePort`/`JudgePort`/
`ReflectPort`/`SummarizePort`/`TaskSummarizePort`）——harness 认识的工具门面。

（曾是五张整口：旧恢复专用 Port 已在步 5b 解散；`BrainToolPort` 七方法总口
0922 185 按能力拆开——一个接口方法超 6 个就该拆，且"按消费方切口"后，runtime 字段
能写成 `planner: PlanPort` 这类窄类型，"不属于本层的方法"在类型上就调不出来。）

原来分别放在顶层 `pokemon_agent/interfaces/tools/`，跟 `memory/ports.py`
同一个道理搬到了这里：这四张 Port 全部只依赖 `schemas.harness` 的信封类型，
没有自己专属的 domain schema（跟 `world`/`trace`/`providers`/`brain` 不同，
不需要开一个 `interface/` 子包分协议和数据形状），所以走扁平的 `ports.py`，
跟实现文件（`brain_tool.py`/`game_tools.py`/`memory_tool.py`）同住 `tools/`
包顶层（trace 那一个已收成 `direct/trace/` 包，分派器 + `render.py`，
见 D8-③；批量账文件 `model_calls.py` 0916 随写口统一删除）。

零循环依赖风险：`schemas.harness` 对 `tools/` 没有反向依赖，这四张 Port
可以放心立即加载，不需要懒加载。

**上面那段的后半截已经过期（2026-09-12）。** 事实部分今天依然成立——只依赖
信封、没有专属 domain schema、仍然不预建 `interface/domain/`；过期的是**结论**：
当时把"扁平"当成了"协议与实现平级、同一个出口一起导出"，而问题从来不在文件
放在哪一级，在**出口**。`tools/__init__.py` 是"进这一层的门"，出口同时导出
协议和实现，就意味着拿一张协议也会把五个插件全带上（实测 146 个
`pokemon_agent` 模块）。所以本文件搬进了 `direct/interface/`——**内容零改动，
只换了住址和出口**：协议改由 `direct/interface/__init__.py` 单独导出，实现改由
收窄且懒加载的 `tools/__init__.py` 导出。

那句"零循环依赖、不需要懒加载"今天**仍然有效**，而且正是这次搬家的安全保证
——`schemas.harness` 不会回头要 `tools/` 的任何东西，所以本包仍然全部立即
导入，不做 `__getattr__`（对照 `harness/interface` 与 `world/interface`
为什么必须懒加载：那两个都有真的回环）。现状见 `docs/spec/tools/SPEC.md` 一、二节。
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolChooseOnceReq,
    FromHarnessToBrainToolChooseOnceResp,
    FromHarnessToBrainToolDecomposeReq,
    FromHarnessToBrainToolDecomposeResp,
    FromHarnessToBrainToolJudgeReq,
    FromHarnessToBrainToolJudgeResp,
    FromHarnessToBrainToolPlanOnceReq,
    FromHarnessToBrainToolPlanOnceResp,
    FromHarnessToBrainToolReflectReq,
    FromHarnessToBrainToolReflectResp,
    FromHarnessToBrainToolSelectExpansionReq,
    FromHarnessToBrainToolSelectExpansionResp,
    FromHarnessToBrainToolSummarizeReq,
    FromHarnessToBrainToolSummarizeResp,
    FromHarnessToBrainToolSummarizeRunReq,
    FromHarnessToBrainToolSummarizeRunResp,
    FromHarnessToBrainToolSummarizeTaskReq,
    FromHarnessToBrainToolSummarizeTaskResp,
    FromHarnessToGameToolExecuteReq,
    FromHarnessToGameToolExecuteResp,
    FromHarnessToGameToolGetActionSpaceReq,
    FromHarnessToGameToolGetActionSpaceResp,
    FromHarnessToGameToolLoadStateReq,
    FromHarnessToGameToolPerceiveTaskResp,
    FromHarnessToMemoryToolExpandReq,
    FromHarnessToMemoryToolExpandResp,
    FromHarnessToMemoryToolIndexReq,
    FromHarnessToMemoryToolIndexResp,
    FromHarnessToMemoryToolMemorizeReq,
    FromHarnessToMemoryToolMemorizeResp,
    FromHarnessToMemoryToolRecallReq,
    FromHarnessToMemoryToolRecallResp,
    FromHarnessToMemoryToolRunExistsReq,
    FromHarnessToMemoryToolRunExistsResp,
    TraceEvent,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToMemlabToolIngestReq,
    FromHarnessToMemlabToolIngestResp,
    FromHarnessToMemlabToolRetrieveReq,
    FromHarnessToMemlabToolRetrieveResp,
    FromHarnessToMemlabToolUnitsNoteReq,
    FromHarnessToMemlabToolUnitsNoteResp,
    TraceAppendReq,
)


@runtime_checkable
class PlanPort(Protocol):
    """run 层的规划口：`BrainTool.build(plan=…)` 组装的 `Planner` 满足它。"""

    def plan(self, req: FromHarnessToBrainToolPlanOnceReq) -> FromHarnessToBrainToolPlanOnceResp:
        """一次完整规划（含重试）。失败：重试用尽时抛 `MaxRetriesExceeded`（账在异常里）。"""
        ...


@runtime_checkable
class DecomposePort(Protocol):
    """拆解口：`Decomposer` 满足它。episode 层 `plan_episode` 在任务链空时问一次。"""

    def decompose(
        self, req: FromHarnessToBrainToolDecomposeReq
    ) -> FromHarnessToBrainToolDecomposeResp:
        """把本局目标拆成一版任务链：渲染 → 重试 → 解析。

        失败：重试用尽时抛 `MaxRetriesExceeded`（账在异常里）。
        """
        ...


@runtime_checkable
class ChoosePort(Protocol):
    """决策口：`Chooser` 满足它。episode 层用全量 space；task 层的 `plan_task`
    是同一个方法、受限 space（`TaskRuntime.chooser` 是独立实例，可换策略）。"""

    def choose(
        self, req: FromHarnessToBrainToolChooseOnceReq
    ) -> FromHarnessToBrainToolChooseOnceResp:
        """一次完整决策：渲染 → 重试 → 规范化。

        失败：重试用尽时抛 `MaxRetriesExceeded`（账在异常里）。
        """
        ...


@runtime_checkable
class JudgePort(Protocol):
    """判定口：`Judger` 满足它。"""

    def judge(self, req: FromHarnessToBrainToolJudgeReq) -> FromHarnessToBrainToolJudgeResp:
        """转发一次判定。永远返回 resp，不抛异常。"""
        ...


@runtime_checkable
class ReflectPort(Protocol):
    """反思口：`Reflector` 满足它。本链路不调模型、无重试。"""

    def reflect(self, req: FromHarnessToBrainToolReflectReq) -> FromHarnessToBrainToolReflectResp:
        """一次反思：过滤存储盲区，用结构化观测 + 坐标组装 `ActMemory`（不经大脑）。"""
        ...


@runtime_checkable
class SummarizePort(Protocol):
    """蒸馏口：`Summarizer` 满足它。"""

    def summarize(
        self, req: FromHarnessToBrainToolSummarizeReq
    ) -> FromHarnessToBrainToolSummarizeResp:
        """把本局过滤后的正样本 step 记忆蒸馏成一条摘要，并组装 `EpisodeMemory`。
        永远返回 resp，不抛异常。"""
        ...


@runtime_checkable
class TaskSummarizePort(Protocol):
    """task 蒸馏口：`TaskSummarizer` 满足它。task 层的 `task_done` 用。"""

    def summarize_task(
        self, req: FromHarnessToBrainToolSummarizeTaskReq
    ) -> FromHarnessToBrainToolSummarizeTaskResp:
        """把本 task 过滤后的可信 ActMemory 蒸馏成一条 TaskMemory。永远返回 resp。"""
        ...


@runtime_checkable
class GameToolPort(Protocol):
    """Harness 操作世界的接口：执行、开局、感知与世界状态读写。

    这是第一跳（harness → 门面），入参与返回一律是信封；门面往里调 world
    走裸参数，那一跳不造信封。

    `load_state` 从 harness 给定的起点文件读取模拟器状态，文件操作在本层。
    """

    def get_action_space(
        self, req: FromHarnessToGameToolGetActionSpaceReq
    ) -> FromHarnessToGameToolGetActionSpaceResp:
        """按当前 overlay 给出此刻能按的键。

        req.observation：当前观测。
        后置条件：resp.action_space.names 非空。
        """
        ...

    def execute(self, req: FromHarnessToGameToolExecuteReq) -> FromHarnessToGameToolExecuteResp:
        """执行一个动作，推进世界。**不感知**——调用方另调 `perceive_task()` 拿新观测。

        req.action：要执行的动作。**执行粒度是一个键**（单段、`times=1`）——
            连按已经在 Harness 的循环里展开成一步一步；或**一条脚本**，world 执行到底。
        req.observation：这个动作据以选出的那份观测。
        req.settle：按完要不要等世界把过场走完（链中间的键不等，见该字段说明）。
        前置条件：键动作只有一个段；world 在执行时按当前帧校验能力掩码。
        后置条件：键动作的 `resp.settled` 是 server 稳定性结果、`report` 为 None；脚本动作的
            `settled` 为 None、`report` 是标准 MCP `CallToolResult`。
        失败：服务端拒绝按键时抛 McpToolError；脚本结果（含 MCP `isError`）由标准
        `CallToolResult` 表达。
        """
        ...

    def reset(self) -> None:
        """开新一局。**不感知**——调用方另调 `perceive_task()` 拿第一帧。

        后置条件：世界已重置到绑定起点；服务端拒绝时抛 McpToolError，不得继续存档。
        """
        ...

    def load_state(self, req: FromHarnessToGameToolLoadStateReq) -> None:
        """从 `req.path` 读回模拟器完整状态。**不推进世界**。

        前置条件：`req.path` 是本次运行使用的有效起点状态文件。
        失败：文件不存在或读失败原样抛出；服务端拒绝读档时抛 McpToolError。
        """
        ...

    def perceive_task(self) -> FromHarnessToGameToolPerceiveTaskResp:
        """感知当前这一帧（task 层）：**不调视觉模型**，只读内存与屏幕缓冲，观测带场合（`scene`）。

        不会失败、不重试、没有模型调用记录。
        后置条件：resp.observation 非空、`perceived=False`；step 未盖章（Harness 的事）。
        """
        ...


@runtime_checkable
class MemoryToolPort(Protocol):
    """Harness 读写记忆的接口：recall、memorize、index、run_exists 与 expand。

    **MCP 化定案（2026-09-29）**：查询侧与写侧各收敛为一个口——调用方**不显式
    指定记忆种类**，种类由产生方天然决定、由底层分族规则圈定（同 chooser 的
    统一动作掩码：一个命名空间，调用方不选类型）。

    - `recall`：统一回忆口。`conditions` 只放上下文 hint（episode_id / map_id /
      place / run_id），**不放 kind**——hint 命中族（act/task/object 的近因序）
      在前，语义族（episode/knowledge 的相关性）在后；
    - `memorize`：统一记忆口。records 按 kind 判别落族（act/task/episode/
      object/knowledge），种类由产生方天然决定（判定层产 object 事件、蒸馏产
      summary、act 环产 act 记忆）——调用方不猜种类，只报身份；
    前置/后置条件详见各方法与 `FromHarnessToMemoryToolRecall*` /
    `FromHarnessToMemoryToolMemorize*` 信封定义。
    """

    def recall(self, req: FromHarnessToMemoryToolRecallReq) -> FromHarnessToMemoryToolRecallResp:
        """检索 knowledge 语义记忆，返回带来源与正文的条目。

        前置条件：`req.query` 非空，`req.limit` 为正整数或 None。
        后置条件：`resp.items` 只含 knowledge，数量不超过 limit（None 表示不截断）。
        """
        ...

    def memorize(
        self, req: FromHarnessToMemoryToolMemorizeReq
    ) -> FromHarnessToMemoryToolMemorizeResp:
        """统一记忆口：records 按 kind 判别落族，返回实际落库清单。

        前置条件：每条 record 的 payload 通过对应 schema 校验；act / object 的
        step >= 该局已有最大 step（违反 = 调用方伪造时序）。
        后置条件：`resp.stored` 是实际落库记录的子序列，顺序一致；判重命中列入
        `resp.existing`。
        """
        ...

    def index(self, req: FromHarnessToMemoryToolIndexReq) -> FromHarnessToMemoryToolIndexResp:
        """List direct children for exactly one non-empty supported hierarchy key.

        Caller guarantees the scope shape. The response omits malformed disk records,
        which the capability counts and logs.
        """
        ...

    def expand(self, req: FromHarnessToMemoryToolExpandReq) -> FromHarnessToMemoryToolExpandResp:
        """Expand UUIDs in request order; absent UUIDs are returned in `missing`.

        Caller guarantees string ids. Found items use the recall item shape and are
        returned without truncation.
        """
        ...

    def run_exists(
        self, req: FromHarnessToMemoryToolRunExistsReq
    ) -> FromHarnessToMemoryToolRunExistsResp:
        """Check whether any run-owned memory record has the requested run id.

        Missing records return ``exists=False``; storage or transport failures still propagate.
        Caller guarantees a non-empty ``req.run_id``.
        """
        ...


@runtime_checkable
class TraceToolPort(Protocol):
    """事件流的记账与读取——**harness 认识 trace 的唯一入口**。

    写只有 `append` 一个口——**harness 只组装信封（挑字段、声明账名与来源），
    拆解规则全在 tool 层**：一笔账 → 按 `kind` 渲染正文，必要时一拆多；
    调用账的 `calls` 交**整条重试链**（每次尝试一条），渲染时逐条落成
    `*_call` 账。批量口 `append_model_calls` 0916 删了：它与 `append`
    落盘效果相同，两套并存只是写法漂移。

    **读方法也在这张端口上**：`read_events`。**边界从此对称**——
    写者与读者都只有 tool 层，harness / api 一律不 import `pokemon_agent.trace`。
    原 `cursor` / `read_disk_events` / `void_after` 三件已随恢复链一起删掉了
    （见 `CHANGELOG.md` 2026-09-13 第 57 条）；
    `read_screenshot` 随截图副本删（0913 晚）；`read_event(id)` 随
    `frame_png` 一起删（0914 封套改造——画面真源已是 `memory/step_memory/`）。
    剩下的一条是**通用读**，不做掩码、不做游标、不打标。

    **trace backend 是唯一真相**：`RunDataCenter` 的内存事件槽已删，
    run 内的节点（`plan`/`review`）现在读这里的 `read_events`，不再有
    "内存一份、存储一份"的双写。若 backend 最终一致，读结果可以暂时缺少新事件。

    **签名只用信封与契约层类型，不用任何模块的领域类型**：这是本文件所有
    端口共守的边界（见模块 docstring 与 `docs/spec/tools/SPEC.md`）。
    调用账在签名里是类型化 trace 请求（`calls` 字段交
    `list[ModelCall]`，裸类型只作为它出现在签名里）；返回的事件是
    `TraceEvent`（契约层），而不是 trace 自己的 `Event`。
    """

    def append(self, req: TraceAppendReq) -> None:
        """记一笔账（一笔 req 可能展开成多条事件）。

        前置条件：`req.meta` 带 `source`/`episode_id`/`step` 三件（签名信息由
            harness 一次交齐）、`req.kind` 对应渲染所需
            字段非空（tool 入口 assert）。
        后置条件：渲染出的全部事件已交给所选 trace backend；每条的封套 `kind` 就是 `req.kind`
            ——**例外是连带产出的错误账**（某个调用失败的尝试会补一条
            `call_failed`，`type=error`）。
        """
        ...

    def read_events(self, meta: dict[str, Any] | None = None) -> list[TraceEvent]:
        """读当前 trace backend 可见的全部事件，按 `(ended_at, seq)` 升序；可按签名做交集筛选。

        meta：`None`（或空 dict）= 不过滤，返回 backend 当前可见的全部事件；给了就只返回
            **每个键都相等**的那批（键取 `run_id` / `source` / `episode_id` /
            `step`）。语义是 **AND-of-equalities**（各条件的候选集取交集），
            **不支持 OR、不支持大小比较**。
            LocalTrace 落盘不按 run 分层（0916）；LangfuseTrace 一实例绑定一个 run。
            `{"run_id": …, "episode_id": …}` 是"这一局"的常见筛选。
        后置条件：按 `(ended_at, seq)` 严格升序；无匹配时返回空列表（不抛异常）。
        失败：所选 backend 读取失败原样抛出——本方法不吞这一类错。
        """
        ...

    def flush(self) -> None:
        """等待 backend 提交当前缓冲事件（如有）。

        本地同步存储可为空操作；Langfuse flush 仅保证 SDK 队列已发送，不保证查询 API 已可见。
        backend 的刷新失败记录为诊断信息，不改变已经完成的 harness 业务结果。
        """
        ...

    def shutdown(self) -> None:
        """关闭 backend 持有的后台资源；重复关闭必须可安全调用。

        调用方负责在 harness 生命周期结束后调用。SDK 已提供进程退出处理时，实现可以幂等委托。
        """
        ...


@runtime_checkable
class RunSummarizePort(Protocol):
    """run 蒸馏能力，输入最终素材，输出未落库记忆。"""

    def summarize_run(
        self, req: FromHarnessToBrainToolSummarizeRunReq
    ) -> FromHarnessToBrainToolSummarizeRunResp:
        """承诺以请求盖来源章；调用方保证素材非空；耗尽抛明确的预算或重试异常。"""
        ...


@runtime_checkable
class SelectExpansionPort(Protocol):
    """Select memory catalog entries to expand without loading their details."""

    def select_expansion(
        self, req: FromHarnessToBrainToolSelectExpansionReq
    ) -> FromHarnessToBrainToolSelectExpansionResp:
        """Return unique catalog ids not yet expanded; performs no model call or trace write."""
        ...


@runtime_checkable
class MemlabToolPort(Protocol):
    """Harness 的动态记忆接入端口。"""

    def ingest(
        self, req: FromHarnessToMemlabToolIngestReq
    ) -> FromHarnessToMemlabToolIngestResp:
        """调用方按局内步号非递减提交；返回逐条拒收及计数，传输失败抛错。"""
        ...

    def units_note(
        self, req: FromHarnessToMemlabToolUnitsNoteReq
    ) -> FromHarnessToMemlabToolUnitsNoteResp:
        """调用方提交带目标的单元总结；返回替换后的版本，非法总结或传输失败抛错。"""
        ...

    def retrieve(
        self, req: FromHarnessToMemlabToolRetrieveReq
    ) -> FromHarnessToMemlabToolRetrieveResp:
        """调用方给出检索任务；返回笔记及局部错误，传输失败抛错。"""
        ...

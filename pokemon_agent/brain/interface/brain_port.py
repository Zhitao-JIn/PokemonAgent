"""brain **模块层**的对外契约：`BrainPort`。

**这是第三方模块的视角**，不是本项目 harness 的视角。读这个文件的人应该能
只靠它就知道"大脑能做什么、要给它什么、它给你什么"——**不需要知道本项目
有 harness、有 trace、有 memory**。

三条边界：

1. **入参是裸字段 + 少数关键数据结构。** 没有 `*Req` 信封——信封是"某一跳"
   的概念（harness→tool 那一跳有自己的信封），不属于模块层。大部分素材是
   `str`（历史、目标、prompt 都是渲染好的文本）；**只有参与逻辑运算或
   索引对齐的"关键字段"才要数据结构**：`keys`（要拿它校验动作合法性）、
   `images`（多模态素材，物理上塞不进文本）。
2. **prompt 是规则，入参是素材。** "怎么判、怎么想、怎么规划"全在 prompt 里
   （调用方组装、brain 原样拿去问模型的）；"判什么、想什么"才是入参。
   所以同一个东西不会既在 prompt 里又在入参里传两遍——**论据就是这样去掉的**。
3. **返回值是 brain 自己的方言**，谁要用谁转换（`direct/brain_tool.py`）。
   `brain` 的 `__init__` 只收 provider，不读任何本项目配置——**当作能被整体
   拷走复用**，跟 `memory/` 同一个规格。

方法名与"一个方法一件事"对应：`choose`/`judge`/`plan`/`decompose`/
`summarize`/`summarize_run`/`select_expansion`。**没有 `*_once` 后缀**——"一次"是
调用方的循环术语，模块层的方法天然就是"做一次"。

**带图方法的形状统一**：`prompt`（规则）+ 素材 + 可选 `images`。
`choose`/`judge`/`summarize`/`summarize_run`/`plan`/`decompose` 接受
`images`——多模态素材物理上塞不进文本 prompt，只能独立传；默认空序列表示
这次纯文本（模型多模态可用时走 `describe()`，否则 `complete()`）。

**`reflect` 已删除**（决定 D，2026-10-22）：它是纯复制，唯一下游是 `ActMemory`，
而那份记忆要的本来就是结构化快照——现在由 tool 层的 `Reflector` 直接从观测组装。

**`images` 的元素一律是 base64 编码的 PNG 字符串（`Sequence[str]`），
不是原始 `bytes`**——与 `VisionDescribeReq.images`（`list[str]`，
`brain/schemas/vision.py`）同一格式，brain 这一层不做任何编解码：
harness 的截图本来就是以 base64 存的（"截图直存 base64"），谁进了这一层
再 `b64decode` 一次，就会在构造请求时直接 ValidationError。

**七个方法的失败语义也统一：一律抛 `AttemptFailed` 家族，一律不重试。**
这是本契约里最容易被写歪的一条，所以写在这里：

| 方法 | 失败时抛 | 携带 |
|---|---|---|
| `choose` | `DecisionAttemptFailed` | 这一次尝试的 `ModelCall` |
| `plan` | `PlanAttemptFailed` | 同上 |
| `decompose` | `DecomposeAttemptFailed` | 同上 |
| `judge` | `JudgeAttemptFailed` | 同上 |
| `summarize` | `SummarizeAttemptFailed` | 同上 |
| `summarize_run` | `SummarizeAttemptFailed` | 同上 |

**为什么失败必须抛、不许降级**：判定/校验/蒸馏曾经把失败吞成"一个看起来
正常的业务结果"（`done=False` / 全标不可靠 / `summary=None`），后果是
**"这条链路坏了"和"业务结论就是如此"在数据里完全分不开**——trace 里只看到
成功率悄悄变 0，而失败原因不在任何一条事件里。抛出来之后，调用方的重试预算
接手：先重试，仍失败就是一条可见的错误事件。

**为什么不在模块内部重试**：重试是循环控制，而"失败之后该怎么办"依赖调用方
的处境（决策失败让这一局失败、规划失败交人工、校验失败可以降级继续）。
模块层只回答"这一次成没成"，不问"下一步怎么办"。
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from .domain import (
    CatalogEntry,
    ChooseResult,
    DecomposeResult,
    ExpansionChoice,
    JudgeResult,
    PlanResult,
    ScriptSignature,
    SelectExpansionResult,
    SummarizeResult,
    SummarizeRunResult,
)


@runtime_checkable
class BrainPort(Protocol):
    """大脑模块的对外能力。"""

    # ---- 决策 ----

    def choose(
        self,
        *,
        prompt: str,
        keys: Sequence[str],
        images: Sequence[str] = (),
        scripts: Sequence[ScriptSignature] = (),
    ) -> ChooseResult:
        """选一个动作，连同理由。

        prompt：完整 prompt——动作空间说明、目标栈、已知事实、记忆、
            领域知识、人类插话，以及"怎么选"的全部规则，都由调用方渲染好。
            `BrainPort` 不提供任何"帮你拼 prompt"的方法，`Brain` 只认
            `prompt`。
        keys：此刻可用的按键名。**唯一的用途是校验动作合法性**——说明文字
            不在这里（它们只进 prompt，且不参与逻辑运算）。
        images：可选的多模态素材（完整 PNG data URI）。空序列 = 这次纯文本；
            非空且模型多模态可用（provider 的 `multimodal` 标志为真）时走
            `describe()`，否则退化纯文本 `complete()`（转发表在实现层的
            `choose()` 里，0915 129）。
        scripts：此刻可调的脚本签名；同 `keys`，只用来校验脚本名与参数类型。

        前置条件：`keys` 与 `scripts` 至少一个非空（空动作空间是调用方的 bug——
            那种情况该在调用方就被判成"这一步没法走"，不该问模型）。
        后置条件：`result.action` 是按键时每个 `name` 都在 `keys` 内；是脚本时脚本名
            在 `scripts` 里、参数齐全且类型对；
            `result.calls` 恰好一条（这次尝试自己的账，多次尝试的累积归调用方，
            不在这里滚存）。
        失败：抛 `DecisionAttemptFailed`（附这次的账）——模型调不通、解析不出、
            选了不存在的键，全走这一个出口。输出被截断本身不算失败：能解析就正常返回，
            账上带 `warn_output_truncated`；解析不出才按解析失败处理。
        """
        ...

    # ---- 判定 ----

    def judge(
        self,
        *,
        prompt: str,
        images: Sequence[str] = (),
    ) -> JudgeResult:
        """判断这个目标达成了没有。

        **判定必须的三块：`goal` / `history` / `prompt`。** 它们各自回答一个
        独立的问题，缺一块判定就不成立：

        - `goal`：判**哪个**目标。
        - `history`：拿**什么**判——本局最近几步的事实（渲染好的文本，不含
          决策者的说辞）。
        - `prompt`：**怎么**判——判定规则、输出格式、四类判据的核对方式。

        `history` 是**已渲染好的文本序列**（每条一个字符串），不是
        `ActMemory`——渲染是调用方的事（剪哪些字段、怎么去重，都是渲染策略）。

        **和 `prompt` 不重复**：`prompt` 是规则模板，`goal`/`history` 是素材。
        调用方可以把它们也渲进 `prompt`（本项目的 `judge_success.build_prompt()`
        就渲了），但**签名里必须留位**——这里表达的是"判定这件事必须有这几块"
        这个**约定**，不是"调用方一定另给一份"。谁要整体拷走 brain 复用时，
        只看这个签名就知道喂什么。

        images：可选截图，这次判定要看的画面。

        后置条件：`result.calls` 恰好一条；decision 是明确的 achieved/continue/blocked，
            task 还允许 interrupted；done/interrupted/blocked 只从 decision 派生。
        失败：抛 `JudgeAttemptFailed`（附这次的账）——**"永远返回一个判定"这条
            旧契约已废弃**。旧写法把调用失败吞成 `done=False`，于是"判定器坏了"
            与"真的没达成"在数据里分不开；现在失败必须被看见。
            注意：`prompt` 的拼装（可能抛 `KeyError`）发生在调用方，
            调用方要自己兜住，不能指望 `judge()` 替它兜。
        """
        ...

    # ---- 规划 ----

    def plan(
        self,
        *,
        prompt: str,
        images: Sequence[str] = (),
        thinking: bool | None = None,
    ) -> PlanResult:
        """run 级规划：根据历史决定目标表怎么变。

        **规划必须的四块：`goal_stack` / `history` / `max_push` / `prompt`。**

        - `goal_stack`：当前**目标表**（已渲染好的行，**表序 = 派发顺序**——
          第一条待做的先做）。名字里的 "stack" 是历史称呼：这张表曾经是纯 LIFO
          **签名刻意不动**——它收下的本来就是"一排已经渲染好的文本"。
        - `history`：run 级的"发生过什么"——**已渲染好的文本序列**，
          本项目把它折成"局索引 + 详情 + 地图交互事实"（`plan` 节点从
          `episode_memory` 取，见 `docs/PLAN_planner_v2.md` S2）。
          **不是 `TraceEvent`**——事件流是 harness 的过程账，渲染成文本是调用方的事。
        - `max_push`：这一次最多新增几个目标。**是给模型的建议上限**——
          本项目不在 harness 侧截断（截掉就是静默丢目标，见 `PlanOnceReq.max_push`）。
        - `prompt`：怎么规划、输出什么格式的规则。

        `images` 是各局首末帧（完整 PNG data URI）；非空且模型多模态可用时
        走 describe()，否则纯文本。带图请求不支持 thinking 覆盖，但账仍记录传入值。

        **与 `prompt` 不重复**：本项目把这四块都渲进了 `run_plan.md` 的对应占位符，
        但签名立的是"规划必须有这几块"这个约定——谁整体拷走 brain 复用时，
        只看签名就知道喂什么。

        - `thinking`：这一次的思考开关覆盖；`None` = 沿用 provider 的设置。
          调用方在上一次尝试正文为空（`EmptyCompletion`）后传 `False`。

        后置条件：`result.calls` 恰好一条。
        失败：抛 `PlanAttemptFailed`（附这次的账）。
        """
        ...

    # ---- 校验 ----

    def decompose(
        self,
        *,
        prompt: str,
        max_tasks: int,
        images: Sequence[str] = (),
        thinking: bool | None = None,
    ) -> DecomposeResult:
        """episode 级规划：把一个目标拆成按执行顺序排好的任务链。

        - `goal`：要拆的目标（已渲染好的文本，含判据）。
        - `context`：已渲染好的素材行（当前画面摘要、本局已跑 task 的结论、相关记忆）。
        - `max_tasks`：这一版最多给几个 task（给模型的建议上限，调用方不截断）。
        - `prompt`：怎么拆、输出什么格式的规则。
        - `images`：各 task 首末帧（完整 PNG data URI）；非空且模型多模态可用时
          走 describe()，否则纯文本。带图路径不支持 thinking 覆盖，但账仍记录传入值。
        - `thinking`：同 `plan()`。

        后置条件：`result.calls` 恰好一条；new_items 可以为空，updates 只表达主观修订，
            execution_order 使用请求表序号和本次新增序号，不生成身份或终止结论。
        失败：抛 `DecomposeAttemptFailed`（附这次的账）。
        """
        ...

    # ---- 蒸馏 ----

    def summarize(
        self,
        *,
        prompt: str,
        images: Sequence[str] = (),
    ) -> SummarizeResult:
        """把**这一局**的素材蒸馏成一条摘要（一条只对应一局）。

        调用方将规则与素材渲进 prompt；images 是可选截图。

        后置条件：`result.summary` 非 `None`；`calls` 恰好一条。
        失败：抛 `SummarizeAttemptFailed`（附这次的账）——"这次没蒸出东西"
            不是一种正常返回，而是一次失败。
        """
        ...

    # ---- 世界知识抽取 ----

    def summarize_run(
        self,
        *,
        prompt: str,
        images: Sequence[str] = (),
    ) -> SummarizeRunResult:
        """一次 run 蒸馏，复用 summarize 的 provider；不持有状态、不重试。

        前置条件：调用方已将最终目标表与全部局摘要渲入 prompt。
        后置条件：返回 RunSummary 与恰好一次调用的账。
        失败：调用或解析失败抛 SummarizeAttemptFailed，由调用方决定重试。
        """
        ...

    def select_expansion(
        self,
        *,
        prompt: str = "",
        purpose: str,
        catalog: Sequence[CatalogEntry],
        expanded: Sequence[str],
        rounds_left: int,
        max_ids: int = 2,
    ) -> ExpansionChoice | SelectExpansionResult:
        """Select catalog ids to fetch without retrieving their details.

        Callers must provide a non-empty purpose and non-negative rounds_left.
        Returned ids must be present in catalog, absent from expanded, and unique.
        This method is stateless and does not access memory.
        """
        ...

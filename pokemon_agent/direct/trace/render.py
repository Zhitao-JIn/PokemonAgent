"""把 req 里的领域对象渲染成 trace 事件的**封套 + 正文**——**纯函数，不碰 trace**。

每个渲染函数对应一种 `TraceKind`，收 `FromHarnessToTraceToolAppendReq`，
吐出 `(EventType, kind, content)` 三元组：

```
type     事件粗类（EventType 的常量）
kind     账名——**就是 req.kind**（0914 去翻译表之后没有第二种写法）
content  这笔账的正文（可 JSON 化的对象；`store` 负责序列化成字符串落盘）
```

`meta`（`run_id` / `source` / `episode_id` / `step`）**不由本文件拼**：前两个归
落盘层与信封，后两个直接来自 `req` 的公共字段，`TraceTool.append()` 统一组装。

会连带产生额外事件的几个（`model_call` / `judge_call` / `verify_call`——
某次尝试失败时补错误账，或带 `warn_` 字段时补 warning 账）吐出三元组的 list，
由 `TraceTool.append()` 展开逐条落盘。

**`content` 的字段名是跨模块契约**：观测台前端按字段名渲染
（`cached_tokens` / `verdicts` / `success` / `input`……），harness 改字段名/删
字段会让面板**静默**缺失——本文件的字段变更是 tool 与前端的跨模块变更，
改字段必须同步前端的读取逻辑。

**字符串值一律保持字符串**（`"1"` / `"true"`）——`content` 是 JSON 对象，
但里面的标量值沿用"写进账时 `str()`"这条规矩，**布尔一律小写**
（`str(x).lower()`，不要裸 `str(x)`）。生产者不止本文件：
`brain/brain.py`（十二处）与 `world/pyboy_world.py` 的账单 `ok` 也是**直接写进
同一份 content** 的，同样受这一条约束。核对侧由
`tests/integration/test_harness_integrity.py` 一份扁平名单统一执行。

**例外是"本身就是结构化数据"的那几处**（`facts` / `sequence` / `verdicts` /
`refs` / `names` / `dropped` / `goals` / `success_criteria` / `pushed_goals` /
三本写账的正文）：它们**直接放对象/数组、不再自己 `json.dumps` 一次**——封套
改造之后 `content` 本身就是 JSON，里面再嵌一个"装着 JSON 的字符串"是双重编码，
读的人得多解一层。核对侧由 `node_io._check_structured_content` 与
`_check_read_accounts` 守着（`facts` 得是对象、两条 `sequence` 得是数组、
六条读口的 `refs` 得是字符串数组）。

**还有一条 0914 跟进的总规矩：同笔账之内能从兄弟字段推出来的不写**——
`goal_count`（= len(goals)）、`success_rate`（= succeeded/total）、
`count`（= len(refs/names)）、`dropped_count`、`pushed_count`、
`segment_count`/`press_count`（= sequence 的长度与次数和）、`sense_frame` 顶层的
`scene`/`overlay`（= facts 里的同名字段）、`episode_error` 的恒定
`success`/`steps`，全都因此退场；能推的那一维随兄弟字段一起**改成数组**，
让"数出来"变成可靠操作而不是分词。

各 kind 必填的 req 字段用每个函数入口的 assert 表达（precondition），
与 `FromHarnessToTraceToolAppendReq` 的 docstring 一一对应。

**记忆写口只有一种形状**：`(MEMORY_IO, TraceKind.WRITE_*, <记录正文>)`
——三本账逐字相同，正文是**源记录去掉坐标与章**之后的那份（见 `_body` 与
各家 `drop`）。`meta` 与封套的形状由 `TraceTool`/`store` 保证，
**本文件不再自己拼 `{kind, source, meta, content}` 那个信封**（0914 之前是那样，
`source` 与 `meta` 都住在 payload 里）。

章（成没成、几步、是不是空章）在 `episode_start` / `episode_end` 两条边界账上，
**不进写账的 content**。

sense_call 已停止产出；相关类型与映射仅为读取旧账保留。
"""

from __future__ import annotations

from typing import Any, NamedTuple

from pydantic import BaseModel

from pokemon_agent.brain import (
    Action,
    Goal,
)
from pokemon_agent.schemas.harness import (
    FromHarnessToTraceToolAppendReq,
    RunResp,
    TraceKind,
)
from pokemon_agent.schemas.memory import (
    ActMemory,
    EpisodeMemory,
    RunMemory,
)
from pokemon_agent.trace import EventType
from pokemon_agent.world import FrameObservation, Observation


class Rendered(NamedTuple):
    """一条渲染结果：「这条记录是什么粗类、叫什么账、正文是什么」。

    `content` 是**对象**（dict / list），落盘时由 `store.LocalTrace.append` 序列化
    成 JSON 字符串——序列化只在一处做。

    `started_at` / `ended_at`：这笔账对应的**操作真实起止**（2026-09-27 双时刻
    定案）。渲染函数只当搬运工——调用方记了就透传，没记交 None（落盘层补
    记账时刻）；本文件不做任何时间测量。
    """

    type: str
    kind: str
    content: Any
    started_at: float | None = None
    ended_at: float | None = None


RenderedEvent = Rendered | list[Rendered]
"""渲染函数的返回值：一条，或（一拆多时）一串。"""


def run_start(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """**run 的边界必须进事件流**，跟 `episode_start` 是同一个理由：没有它，
    replay/统计分不出一个 run 从哪开始，也看不出初始目标栈的目标文字和判据
    长什么样（`success_criteria` 只有当时的判据原文，判定逻辑不在这里）。

    run 级账沿用项目约定（`meta.episode_id` 位放 run_id、`step` 恒 0）——run 级
    事件不挂在任何一局上，跟 `plan` 的模型调用账是同一个约定。

    **`goals` / `success_criteria` 是两条平行的数组**（初始目标表的顺序）。
    **不另记 `goal_count`**：它是
    `len(goals)`，数组自己数得出来。

    前置条件：`req.meta.source` 非空（`run_entry.run_run` 自报）。
    """
    goals: list[Goal] = req.run_goals or []
    content: dict[str, Any] = {
        "goals": [g.goal for g in goals],
        "success_criteria": [g.success_criteria for g in goals],
    }
    if req.run_goal is not None:
        content["run_goal"] = req.run_goal.goal
        content["run_criteria"] = req.run_goal.success_criteria
    return Rendered(EventType.LIFECYCLE, TraceKind.RUN_START, content)


def run_end(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """**run 的收尾必须进事件流。** 不记的话，光看 trace 分不出这个 run 是
    正常跑完（目标栈清空 / 人工喊停）还是半路死掉（撞
    `GraphRecursionError`、进程被杀……）。异常路径走 `run_error`，不是这里。

    **不记 `success_rate`**（0914 跟进）：它是 `succeeded / total`，同一笔账里
    两个兄弟字段就能推出来——留一份迟早会有一份不对。

    前置条件：req.outcome_run 非 None。
    """
    outcome: RunResp = req.outcome_run
    return Rendered(
        EventType.LIFECYCLE,
        TraceKind.RUN_END,
        {
            "total": str(outcome.total),
            "succeeded": str(outcome.succeeded),
            "termination": outcome.termination.value,
            "judge_reason": outcome.judge_reason,
        },
    )


def run_error(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """异常逃出 `RunHarness.run()` 之前**补一条收尾事件**——跟 `episode_error`
    是同一个理由：不补的话这个 run 在事件流里永远"没有结束"，离线统计时
    既不在成功里也不在失败里，直接从分母上消失。

    **它只带 `error`**（0914 跟进）：此前还照抄 `run_end` 那三件
    （`total` / `succeeded` / `success_rate`），填的却是写死的 `0` / `0` / `0.0`
    ——而这条账恰恰是在"结算还没算出来"的时候写的（异常从 `run()` 里逃出去，
    `RunResp` 根本没生成）。于是那三个数不是"还没算"，是**声称这个 run 一局
    都没跑**：崩在第 5 局的 run 也被写成 `total=0`，**是假信息**，比缺字段更坏。
    两型（`run_end` / `run_error`）共有字段的便利，抵不过"报一个错的数"。

    前置条件：req.error 非 None（异常的字符串快照）。
    """
    return Rendered(
        EventType.LIFECYCLE,
        TraceKind.RUN_ERROR,
        {
            # **异常快照叫 `error`，不叫 `why`**（0914 对齐审计）：`why` 在
            # `judge_verdict`/`plan_verdict`/判定账单上是"**模型给出的理由**"，
            # 两个语义共用一个字段名。这里连同 `episode_error` 一起——错误族
            # 一律说 `error`。
            "error": req.error,
        },
    )


# ---- episode 边界 ----


def episode_start(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """**episode 的边界必须进事件流。** 没有它，光看日志分不出一次尝试从哪开始。

    任务本体快照进正文（`goal`/`success_criteria`/`max_steps`）；**`task_id`
    不进**——那是实验层的分组键，实验层自己知道在跑哪个任务。

    **`success_criteria` 必须逐局快照**：run_start 只记初始目标栈的判据；
    而且 plan 压栈后每一局的判据可以和初始栈不同，"这一局实际用的判据"的权威
    落点在这里。

    前置条件：req.task 非 None。
    """
    task: Goal = req.task
    return Rendered(
        EventType.LIFECYCLE,
        TraceKind.EPISODE_START,
        {
            "episode_goal_id": task.goal_id,
            "goal": task.goal,
            "success_criteria": task.success_criteria,
            "max_steps": str(task.max_steps),
        },
    )


def episode_end(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """**成功与否必须落进事件流。** 不记的话，光看日志算不出成功率——
    而那是这个项目唯一的一组硬数字。

    **判定依据不进这里**——它随最后一次判定的账单留档（`judge_call` 的
    `why`），不重复存。

    本局刚写进库的那条记忆与 `write_episode_memory` **同一份形状**
    （同一个 `_EPISODE_BODY_DROP`、同一个 `_body`）：收尾账回答"这一局结束时
    带了哪条记忆给父层"。`memory` 为 None 时**不出现这个键**（口径同 `frame`）。

    前置条件：req.outcome_episode 非 None。
    """
    outcome = req.outcome_episode
    content: dict[str, Any] = {
        "termination": outcome.termination.value,
        "judge_reason": outcome.judge_reason,
        "tasks_used": str(outcome.tasks_used),
        "acts_used": str(outcome.acts_used),
        "reason": outcome.reason,
    }
    if outcome.memory is not None:
        content["memory"] = _body(outcome.memory, drop=_EPISODE_BODY_DROP)
    return Rendered(EventType.LIFECYCLE, TraceKind.EPISODE_END, content)


def episode_error(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """**异常逃出去之前必须补一条收尾事件。** 不补的话这一局在事件流里
    永远"没有结束"：离线统计成功率时它既不在成功里也不在失败里，
    **直接从分母上消失**——而 `MaxRetriesExceeded` 恰恰是最该被记成失败的那类。

    **它只带 `error`**（0914 跟进，与 `run_error` 同一口径）：此前还带
    `success="false"` 与 `steps="-1"`——前者恒等于「kind 是 episode_error」这个
    事实本身，后者是一个"未知"哨兵，两个都能从封套的 `kind` 推出来，留着只会
    多两个能与真相对不上的地方。"两型同形"的便利抵不过它们不携带信息。

    前置条件：req.error 非 None。
    """
    return Rendered(
        EventType.LIFECYCLE,
        TraceKind.EPISODE_ERROR,
        {"error": req.error},
    )


# ---- 账：每一次模型调用共用同一条翻译规则 ----

_CALL_LINK: dict[str, str] = {
    TraceKind.SENSE_CALL: "sense",
    TraceKind.CHOOSE_CALL: "choose",
    TraceKind.PLAN_CALL: "plan",
    TraceKind.DECOMPOSE_CALL: "decompose",
    TraceKind.JUDGE_CALL: "judge",
    TraceKind.VERIFY_CALL: "verify",
    TraceKind.SUMMARIZE_EPISODE_CALL: "summarize_episode",
    TraceKind.SUMMARIZE_TASK_CALL: "summarize_task",
    TraceKind.SUMMARIZE_RUN_CALL: "summarize_run",
    TraceKind.SELECT_EXPANSION_CALL: "select_expansion",
}
"""`TraceKind` 的九个调用类 → **链路名**，那个维度唯一的真源。

链路名必须与 `BrainTool._attempt_loop("…")` 的实参、以及 `*AttemptFailed`
的默认 `source` 逐字相同——它们是同一个东西（`MaxRetriesExceeded.source`），
**分两处写就会静默漂移**。落点只有一处：错误账（`call_failed` /
`call_exhausted`）的 `content.link`。**调用账本身不带链路名**——它的 `kind`
（`choose_call`）已经说明了是哪条链。

0913 晚之前这里从 `Source` 派生（那时链路名还另占一个顶层 `source` 字段）；
`Source` 删除后本表就是链路名唯一的家。

`summarize` 与 `summarize_task` 分开记：同一种蒸馏、两个层级，
**分开记才看得出"哪一层在烧钱、烧出了什么"**。
"""


_PARSE_FAILURE = "ParseFailure"
"""brain 封账时解析失败的 `error_kind`（`brain.errors.ParseFailure` 的类名）。"""

_SUMMARY_LINKS = frozenset({"summarize_episode", "summarize_task"})
"""两条蒸馏链：它们"答了但解析不了"单独记 `summary_parse_error`，不记 `call_failed`。"""


def model_call(req: FromHarnessToTraceToolAppendReq) -> list[Rendered]:
    """一笔账里的**每一条**模型调用 → 一条调用账，并按需补错误与 warning 账。

    错误账默认是 `call_failed`；两条蒸馏链（`summarize` / `summarize_task`）的
    **解析失败**改记 `summary_parse_error`——模型答了、钱花了、只是正文拼不成记忆，
    和"没调通"是两种事故，分开记才能单独统计蒸馏 prompt 的解析失败率。

    **账单和失败模式是两件事**：前者回答"花了多少钱"，后者回答"为什么没
    拿到东西"。混进一条里，按失败类型聚合的时候就得去解析正文里的字符串。

    `req.calls` 是整条重试链（每次尝试一条）——重试过的调用在这里展开成多条
    调用账。**没有 `attempt` 戳**（0914 跟进删）："第几次"由账在链上的位置回答，
    再盖一枚戳就是给同一个数留第二个能对不上的地方。

    前置条件：req.calls 非空，且 req.kind 是 `_CALL_LINK` 认得的九个调用类之一。
    """
    assert req.calls, "model_call rendered without any calls"
    link = _CALL_LINK[req.kind]
    events: list[Rendered] = []
    for call in req.calls:
        events.append(
            Rendered(
                EventType.MODEL_CALL,
                req.kind,
                dict(call.payload),
                started_at=_payload_time(call.payload, "started_at"),
                ended_at=_payload_time(call.payload, "ended_at"),
            )
        )
        if call.error_kind == _PARSE_FAILURE and link in _SUMMARY_LINKS:
            events.append(
                Rendered(
                    EventType.ERROR,
                    TraceKind.SUMMARY_PARSE_ERROR,
                    {"link": link, "reason": call.error},
                )
            )
        elif call.error_kind:
            events.append(
                Rendered(
                    EventType.ERROR,
                    TraceKind.CALL_FAILED,
                    {
                        "link": link,
                        "exception": call.error_kind,
                        "reason": call.error,
                    },
                )
            )
        for key in sorted(key for key in call.payload if key.startswith("warn_")):
            events.append(
                Rendered(
                    EventType.ERROR,
                    TraceKind.WARNING,
                    {
                        "link": link,
                        "code": key.removeprefix("warn_"),
                        "detail": str(call.payload[key]),
                    },
                )
            )
    return events


def warning(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """把 harness 直接报告的降级或数据修正记成 warning 事件。"""
    assert req.warning_code and req.warning_code.strip(), "warning needs a non-empty code"
    assert req.warning_detail and req.warning_detail.strip(), "warning needs a non-empty detail"
    return Rendered(
        EventType.ERROR,
        TraceKind.WARNING,
        {"link": req.meta["source"], "code": req.warning_code, "detail": req.warning_detail},
    )


def _payload_time(payload: dict[str, Any], key: str) -> float | None:
    """从调用账 payload 里取双时刻（`started_at` / `ended_at`），缺键或非数退 None。

    brain 侧（`brain/brain.py`）直接存 float；mock/旧路径可能没有这个键——
    退 None 后由落盘层补记账时刻，不在这里补造假精度。
    """
    value = payload.get(key)
    return float(value) if isinstance(value, (int, float)) else None


def judge_call(req: FromHarnessToTraceToolAppendReq) -> list[Rendered]:
    """判定的账单，比别的链路多一份**判定依据（`why`）**：成功率是要报的数字，
    每一个 True 都得说得出依据。依据跟着账单走，episode_end 不再重复存。

    前置条件：req.calls 非空；有判定结果时 req.why 提供依据。
    """
    # 步骤 1：仅在模型调用账附加依据，保留独立错误账。
    return [
        event._replace(content={**event.content, "why": req.why})
        if event.type == EventType.MODEL_CALL
        else event
        for event in model_call(req)
    ]


def verify_call(req: FromHarnessToTraceToolAppendReq) -> list[Rendered]:
    """校验器（`Brain.verify()`）的账单，多记一份结构化 `verdicts`。

    `verdicts` **直接放对象**（`[{index, positive, why}, …]`）——0914 之前它是
    `json.dumps` 出来的一串字符塞在正文里，而正文当时本身就是 JSON 串，等于
    双重编码；现在正文就是 JSON，里面的结构化数据不必再自己 encode 一次。

    前置条件：req.calls 非空；有校验结果时提供 req.verdicts，失败耗尽时可为 None。
    后置条件：附加字段只进入模型调用账，连带错误账保持原有形状。
    """
    rendered = [v.model_dump() for v in req.verdicts] if req.verdicts is not None else None
    return [
        event._replace(content={**event.content, "verdicts": rendered})
        if event.type == EventType.MODEL_CALL and rendered is not None
        else event
        for event in model_call(req)
    ]


def call_failed(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """**某条链的某一次尝试失败**（`model_call` 会为带 `error_kind` 的那次自动补）。

    单独渲染一个函数是为了让 `_RENDERERS` 的表看着完整——`TraceTool.append`
    直接收 `req.kind` 的那些账不会走它。

    前置条件：req.link、req.error 非 None。
    """
    assert req.link, "call_failed 没报 link——这条错误账属于哪条链没写"
    return Rendered(
        EventType.ERROR,
        TraceKind.CALL_FAILED,
        {"link": req.link, "exception": "", "reason": req.error or ""},
    )


def call_exhausted(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """**某条链重试预算耗尽**——节点失败了、为什么。

    **只回答"这个节点完了、为什么"，不带账。**（0913 拍板）

    账与失败态是两件不同的事：前者回答"花了多少钱、每次模型吐了什么"，重试几次
    就有几条；后者回答"这个节点放弃了"。以前 `decision_failed` 用 `calls=[last]`
    把账的尾巴塞进失败事件里，只为渲染出 `last: "ParseFailure: …"` 一行——
    而那句话本就从异常上取得到（`exc.last_reason`），绕道又搬一条账进来。

    0914 封套改造：此前五个派发键（`DECISION_FAILED` / `JUDGE_FAILED` /
    `VERIFY_FAILED` / `SUMMARIZE_FAILED` / `EXTRACT_FAILED`）统统渲染成
    `kind="MaxRetriesExceeded"`、链路落在 `payload.link`——**五个成员说的是同一件
    事**，合并成一个 `CALL_EXHAUSTED`，链路改由调用方在 `req.link` 里自报
    （`render._link_failed` 那个把链路名写死在函数里的写法随之删除）。

    **不带 `reason`**（0914 跟进）："耗尽"由 `kind` 自己说；最后一次尝试为什么
    失败，答案在同链最后一条 `call_failed` 的 `reason` 上——账已逐条落过，这里
    再抄一份就是同一件事说两遍，而两处迟早有一处不同步。

    前置条件：req.link 非空。
    """
    assert req.link, "call_exhausted 没报 link——这条错误账属于哪条链没写"
    return Rendered(
        EventType.ERROR,
        TraceKind.CALL_EXHAUSTED,
        {"link": req.link},
    )


def plan_failed(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """**已废**（0914 控制台改造）。`plan` 位置没有"重试预算耗尽"这个事件了：
    brain 规划链路的失败契约是抛异常（原样上抛，走 `RUN_ERROR`），人不满意由插话
    循环处理且不设上限。这里留一个会炸的墓碑——万一还有调用方按老路发这笔账，
    就地爆炸比静默渲染出一条假账好。
    """
    raise AssertionError(
        "plan_failed 渲染器已删除：plan 位置没有重试预算耗尽这条账（见 TraceKind）"
    )


# ---- 一步之内的各类事件 ----


def sense_frame(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """三层 `sense` 取到的内存观测，按 `meta` 分层。

    **facts 必须进正文**——它才是观测的实质内容；视觉给的 `facts.scene` / `overlay`
    就在 `facts` 里，不另抄。**`status` 已停写**（决定 C，2026-10-22）：它是
    `facts` 重渲出来的状态行，与 `facts` 是"同一件事两处说"；观测里字段还在，
    trace 不再抄。旧账带 `status` 仍可读（`SenseFrameContent.status` 可空），
    新账不写。
    正文：
    - `facts`：整份事实快照，**直接放对象**（不双重编码）；
    - `done`：世界还在不在；
    - `place`：主角格的结构化坐标，`None` 时省略这个键；
    - `scene`：内存观测的场合（`FrameObservation.scene`），旧观测可以没有这个键；
    - `takeover`：仅开放脚本的场合的视图（**直接放对象**），没有就省略；
    - `frame`：这一帧的原始画面（base64 PNG），没有就省略；
    - `ram`：这一帧的内存读数（`RamReadout`，**直接放对象**），没有就省略。

    **目标不记**：它在 `episode_start` / `task_start` 上已经逐字记着。

    前置条件：req.obs 非 None。
    """
    obs: Observation = req.obs
    content: dict[str, Any] = {
        "facts": obs.facts.model_dump(),
        "done": str(obs.done).lower(),
    }
    if obs.place is not None:
        content["place"] = obs.place.model_dump()
    if isinstance(obs, FrameObservation):
        content["scene"] = obs.scene.value
        if obs.takeover is not None:
            content["takeover"] = obs.takeover.model_dump()
    if req.frame:
        content["frame"] = req.frame
    if req.ram is not None:
        content["ram"] = req.ram.model_dump()
    return Rendered(EventType.VIEW, TraceKind.SENSE_FRAME, content)


def action_sequence(action: Action) -> list[dict[str, Any]]:
    """动作在正文里的形状：**只有结构化的 `sequence`**（`choose_verdict` 与 `act_call`
    的 key 形共用这一个函数——两者的关系是 **1:N**，`choose_verdict` 一次决策一条、
    记整条链；`act_call` key 形每按一个键一条、记那一个键，形状一致才比对得上）。

    **结构化的 `sequence` 必须记，不能只记 `describe()` 那行渲染文本**：
    "链平均多长、多少步用到了链"这类聚合要按段/按次统计，去解析渲染文本就得
    反向分词，而分词一旦和措辞漂移，统计会**静默地**错。（0923 189 起段级 rationale
    `sequence` 一起记（`model_dump()` 带它）：它没有第二个落点——`choose_verdict` 的
    已随 JEV 不产出而删除；无记忆基线组不写记忆。）

    **`action` / `segment_count` / `press_count` 不进正文**（0914 跟进）：三个
    都能从 `sequence` 推出来（`describe()` 是它的渲染文本、两个计数是它的
    长度与次数和）——key 形那条上后两个还恒等于 1。
    """
    return [segment.model_dump() for segment in action.segments()]


def human_note_injected(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """**已删**（0914 控制台改造）——插话不再是一个独立事件。

    新语义：插话是**那一次决策的输入的一部分**（人说了话 → 当场带着它重问
    模型），所以它挂在 `THINK` 的 `human_note` 字段上，而不是另起一条事件。

    本函数保留成一个**显式的墓碑**，避免有人按旧名字回头找渲染器时以为
    只是注册漏了——真正想找的东西在 `choose_verdict()` 的正文里。
    """
    raise AssertionError(
        "human_note_injected 渲染器已删——插话现在挂在 THINK 的 `human_note` 字段上"
    )


def choose_verdict(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """把这一步选出的动作拼成事件（`LLM_OUTCOME`）。

    **链原文在这里，一次决策一份**：`sequence` 记的就是整条链（每段自带
    链的段），这条事件占用的 step 区间由后面 N 条 `PRESS_KEY` 的 step 号
    标出——将来"按链读"要分组时，join 键是 `(episode_id, step)`。

    **正文里没有顶层 `rationale`**（v3 起；0923 189 起段级也没有了）。

    **`human_note` 只在非空时进正文**。

    **不带 `input` / `output`**（2026-09-27 字段适配定案）：那次成功的请求与原文
    在同一步的 `choose_call` 账里（Langfuse 上 generation 的 input/output 原生就是
    它们），这里不再复制一份。

    **没有 `attempt`**（0914 跟进删）：这条链是第几次
    问出来的，由同一步的 `choose_call` 账条数与顺序回答，插话轮次一混它就数不干净
    ——索性不给它一个能错的位子。

    前置条件：req.action 非 None。
    """
    action: Action = req.action
    content: dict[str, Any] = {
        "sequence": action_sequence(action),
    }
    if action.script is not None:
        content["script"] = action.script.model_dump()
    if req.human_note:
        content["human_note"] = req.human_note
    return Rendered(EventType.LLM_OUTCOME, TraceKind.CHOOSE_VERDICT, content)


def act_call(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """把这一次动作执行拼成事件——**content 按 key / script 两形**（P5，341→342）。

    - **key 形**（原 `press_key` 原样随迁）：`{sequence:[{name,times}]}`，每按一个键
      记一条、记那一个键（单段、`times=1`）；
    - **script 形**：`{script, args, ok, code, data?, observations?}`
      脚本终态报告的业务字段与逐键 observations 进正文。

    和 `choose_verdict` 共用 `action_sequence`，但关系是 1:N：`choose_verdict` 落在
    链首那一步、记整条链；这里每执行一个动作记一条。

    **key 形不记"结果"。** 按完之后世界变成什么样，答案是下一条 `OBSERVE` 事件里
    那份完整观测。script 形自带终态报告（`ok`/`code` 就是结果——脚本一次调用占
    一步，内部 N 键不展开，报告就是这一步的完整结局）。

    前置条件：req.action 非 None（key 形）或 req.report 非 None（script 形）。
    """
    action: Action | None = req.action
    if action is not None and action.script is not None:
        report = dict(req.report or {})
        structured = report.get("structuredContent") or {}
        data = structured.get("data", {}) if isinstance(structured, dict) else {}
        content: dict[str, Any] = {
            "script": action.script.name,
            "args": dict(action.script.args),
            "ok": str(data.get("ok", False)).lower(),
            "code": data.get("code", ""),
        }
        if data:
            content["data"] = data
        if "observations" in data:
            content["observations"] = data["observations"]
        return Rendered(EventType.ACT, TraceKind.ACT_CALL, content)
    assert action is not None, "act_call 账要带动作（键形 action 或脚本 report）"
    return Rendered(EventType.ACT, TraceKind.ACT_CALL, {"sequence": action_sequence(action)})


# ---- 记忆写：四本账**一个形状**（content 就是记录正文）----
#
# 与六条读口 `{query, refs}` 对偶——**读 = 问什么·是谁，
# 写 = 这条是谁·写到哪·写了什么**。0914 封套改造之后，"谁发的 / 落在哪一步 /
# 哪本账"三件事分别由 `meta.source` / `meta.episode_id`+`meta.step` / 封套
# `kind` 承担，所以 `content` **只剩正文**：
#
#   content  记录本体的 JSON 对象
#
# ⚠️ 判据是"存在反函数"：能否从这份对象无损还原出源记录的字段。
# `ActMemory.render()` 那种渲染文本（`… 做了 up 之后变成：…`）人能读，
# 但想拿 `action` / `stop` 只能写正则去切——分词一旦和措辞漂移，统计会
# **静默地**错。散文还有一个更硬的毛病：结构化字段被压进转述文本，账上那份就
# 不再是记录的副本、而是一句转述（真源被丢）。


def _body(model: BaseModel, *, drop: frozenset[str]) -> dict[str, Any]:
    """源记录 → `content` 里那份正文：**去掉封套/标签已有的身份、机械判定的章、
    以及不属于正文的东西**（各家 `drop` 见模块级常量）。

    `mode="json"` 一次到位：嵌套模型落成 dict——不再有第二处手写的字段映射。

    **键名照抄模型字段**（0914 99 撤了 97 加的那次改名）：账与模型逐字可比，
    读的人查一个键只需要看一个地方。库里那一面叫 `text` 是存储实现的名字
    （`store.put(text=…)`），**不是账要跟着改的理由**。
    """
    return model.model_dump(mode="json", exclude=set(drop))


_STEP_BODY_DROP = frozenset(
    {"episode_id", "task_id", "step", "run_id", "before_frame", "after_frame"}
)
"""`ActMemory` 里**不进 `content`** 的字段：

- `episode_id` / `step` / `run_id`：坐标——`meta` 上有（`meta` 是这条记录的签名
  信息，由封套字段与调用方自报拼成）；
- `before_frame` / `after_frame`：**base64 PNG，不是正文**——图片的真源是
  `memory/step_memory/*.json` 本身（0914 封套改造后 trace 里已经没有帧了），
  账里再存一份 base64 会把一条写账顶到几百 KB。

其余一律照录（含 `before`/`after` 两份完整观测快照）。"""

_TASK_BODY_DROP = frozenset(
    {
        "run_id",
        "episode_id",
        "task_id",
        "goal",
        "success",
        "termination",
        "facts",
        "pointers",
        "steps_used",
        "total_acts",
        "first_frame",
        "last_frame",
    }
)
"""`TaskMemory` 里不进 `content` 的字段——**坐标 + 来源章 + 代表帧**。

章（`goal`/`success`/`termination`/`steps_used`/`total_acts`）的真源是 `task_start` /
`task_end`；正文只装 LLM 蒸馏出的那些字段（含 `reason`）。"""

_EPISODE_BODY_DROP = frozenset(
    {
        "episode_id",
        "run_id",
        "goal",
        "success",
        "steps",
        "acts_used",
        "termination",
        "facts",
        "pointers",
        "run_goal",
        "episode_goal_id",
        "first_frame",
        "last_frame",
    }
)
"""`EpisodeMemory` 里不进 `content` 的字段——**坐标 + 来源章 + 代表帧**。

`run_goal` 属来源章，`first_frame` / `last_frame` 属代表帧，均不进入写账正文。

`episode_id` / `run_id` 是坐标（`meta` 上有）；`goal` / `success` / `steps` /
`acts_used` / `termination` 是
**机械判定的章**，真源在 `episode_start` / `episode_end` 两条边界账上，
抄进写账就是同一件事的第三份拷贝。**正文与章分家**：`content` 装正文，
成不成败去 join 边界账。

空章也不必靠标记认：`content` 里的正文全空就是空章。"""


def memory_write(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """把新写入的那条单步情景记忆拼成事件。

    `meta` 由调用方在 `req.meta` 里一次交齐——这条记忆的坐标与 `meta` 上的
    同源（调用方从 `entry` 现取，见
    `harness/episode/store/store_step_episode_memory.py`）。

    前置条件：req.entry 非 None。
    """
    entry: ActMemory = req.entry
    return Rendered(
        EventType.MEMORY_IO, TraceKind.WRITE_ACT_MEMORY, _body(entry, drop=_STEP_BODY_DROP)
    )


def task_memory_write(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """把新写入的那条 task 记忆拼成事件：**正文 = 蒸馏各字段**（见 `_TASK_BODY_DROP`）。

    与 `write_episode_memory` 同一条规矩：坐标在 `meta` 上，章（成败、终止类别、键数）的真源是
    `task_end`，代表帧的真源是记忆库——三样都不进正文。`reason` 是 LLM 写的，留在正文。

    前置条件：req.memory 非 None。
    """
    return Rendered(
        EventType.MEMORY_IO,
        TraceKind.WRITE_TASK_MEMORY,
        _body(req.memory, drop=_TASK_BODY_DROP),
    )


def task_summary_fallback(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    assert req.meta.get("task_id") and req.fallback_act_count is not None
    assert req.fallback_summary_source and req.fallback_cause and req.fallback_write_result
    return Rendered(
        EventType.MEMORY_IO,
        TraceKind.TASK_SUMMARY_FALLBACK,
        {
            "task_id": req.meta["task_id"],
            "act_count": req.fallback_act_count,
            "summary_source": req.fallback_summary_source,
            "cause": req.fallback_cause,
            "write_result": req.fallback_write_result,
            "failure_type": req.fallback_failure_type or "",
        },
    )


def episode_summary_fallback(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    assert req.fallback_episode_id and req.fallback_task_count is not None
    assert req.fallback_summary_source and req.fallback_cause and req.fallback_write_result
    return Rendered(
        EventType.MEMORY_IO,
        TraceKind.EPISODE_SUMMARY_FALLBACK,
        {
            "episode_id": req.fallback_episode_id,
            "task_count": req.fallback_task_count,
            "summary_source": req.fallback_summary_source,
            "cause": req.fallback_cause,
            "write_result": req.fallback_write_result,
            "failure_type": req.fallback_failure_type or "",
        },
    )


def run_summary_fallback(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    assert req.fallback_run_id and req.fallback_episode_count is not None
    assert req.fallback_summary_source and req.fallback_cause and req.fallback_write_result
    return Rendered(
        EventType.MEMORY_IO,
        TraceKind.RUN_SUMMARY_FALLBACK,
        {
            "run_id": req.fallback_run_id,
            "episode_count": req.fallback_episode_count,
            "summary_source": req.fallback_summary_source,
            "cause": req.fallback_cause,
            "write_result": req.fallback_write_result,
            "failure_type": req.fallback_failure_type or "",
        },
    )


def check_stall(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """`detect_stall`（L2 护栏）每一步算出的停摆键/连续计数快照。

    这条把每一步停摆判定的构成过程记下来：哪一步开始连续不动、涨到第几次
    才触发，不用重放整局重新算一遍就能看见。**没有 token 花费**。

    前置条件：req.stall_key、req.stall_count 非 None。
    """
    return Rendered(
        EventType.ACT,
        TraceKind.CHECK_STALL,
        {"stall_key": req.stall_key, "stall_count": str(req.stall_count)},
    )


def episode_memory_write(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """跨局摘要记忆写入（蒸馏成功）拼成事件。`memory` 层——这条链的
    token 花费和决策链分开记账；**账本身在 `*_call` 里**。

    **`content` 是这条记忆的正文面**：本局 TaskMemory（带正负标注）蒸馏出的字段
    （`summary` / `reusable_patterns` / `critical_decisions` / `failure_points` /
    `quality_score` / `quality_rationale` / `applicable_scenes` / `tags`）
    **加上 `markdown`**——就是落进 `memory/episode_memory/<uuid>.md` 的那段正文
    本身，键名跟模型字段逐字一致。留全的代价是一局一条账，换来的是"重启后能
    从 trace 重建经验、run 级读账不必查记忆库"。

    **章不进 `content`**（`goal`/`success`/`steps`/`acts_used`/`termination`，
    见 `_EPISODE_BODY_DROP`）：
    成败是机械判定，真源在 `episode_start` / `episode_end` 上。**正文与章分家**
    之后，"两个产出者形状逐字相同、只能靠 `summary` 是不是空串猜"这个二义
    也一并消失——空章看 `content` 里的正文全空。

    前置条件：req.memory 非 None。
    """
    memory: EpisodeMemory = req.memory
    return Rendered(
        EventType.MEMORY_IO,
        TraceKind.WRITE_EPISODE_MEMORY,
        _body(memory, drop=_EPISODE_BODY_DROP),
    )


def run_memory_write(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """run 写账只装派生正文与 reason；来源章身份与统计不重复落入正文。"""
    assert isinstance(req.memory, RunMemory), "run write needs a RunMemory"
    return Rendered(
        EventType.MEMORY_IO,
        TraceKind.WRITE_RUN_MEMORY,
        _body(
            req.memory,
            drop=frozenset(
                {
                    "run_id",
                    "campaign_id",
                    "run_goal",
                    "episodes",
                    "succeeded",
                    "acts_used",
                    "termination",
                    "facts",
                    "pointers",
                }
            ),
        ),
    )


def episode_summary_error(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """蒸馏解析失败拼成事件。

    **`link` 与另外两条错误账对齐**：错误族一律带 `link`——没有它的那条，
    读账的人看不出"这是哪条链路的错误"。这一格属于 `summarize` 链路。

    前置条件：req.reason 非空。
    """
    return Rendered(
        EventType.ERROR,
        TraceKind.SUMMARY_PARSE_ERROR,
        {"link": req.link or "summarize_episode", "reason": req.reason},
    )


# ---- "节点活动"轻量事件：给链式观测台补全节点痕迹，都不经模型 ----
#
# 这批事件是零成本记账（无模型调用、正文轻量）。**它们的链路归属由
# `(type, kind)` 自己带出来**：掩码/步进/图控制挂 ACT/LIFECYCLE 的
# get_action_space/check_stall/advance_step，检索挂
# MEMORY_IO 的 read_*，判定与校验挂 LLM_OUTCOME 的 judge_verdict/verify_verdict，
# 观察挂 VIEW 的 observe。**唯一的撞名是两条结论类**
# （judge 与 plan 都产出 LLM_OUTCOME），所以 plan 那条的 kind 独立成
# `plan_verdict`——见 `plan_verdict` 的说明。


def judge_verdict(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """judge 的判定结论（非账单）。

    **不重复存模型 raw**：调用账归列后链上 judge 的可见内容靠这条。
    `why` 与调用账正文里的同源，这里记一份便于不翻账单就能看结论。

    **判的是哪条目标，不在这条里记**：判定对象恒为活跃投影的末位
    （`judge` 判 `goals[-1]`），而同局的 `episode_start.goal` 已经逐字记着它。

    `input` / `output` 不在此账（同 `choose_verdict`：调用账原生自带，不复制）。

    `judge_reason` 是本层这一圈的判定依据（判定员的理由 / 机械判停类别），与 `*_done` 里
    LLM 写的结论 `reason` 是两件事，名字分开。

    `audit` 是人对这次裁决的表态（`accept` / `overturn`；空串 = 没问人——判没成、task 层、
    还没问模型）；推翻时 `human_note` 是人的理由。

    前置条件：req.judge_reason 非 None；`termination` 未判停时为空串（停没停、成没成都由它推出）。
    """
    return Rendered(
        EventType.LLM_OUTCOME,
        TraceKind.JUDGE_VERDICT,
        {
            "termination": req.termination.value if req.termination else "",
            "decision": req.decision or "",
            "judge_trigger": req.judge_trigger or "normal",
            "planning_round": str(req.planning_round) if req.planning_round is not None else "",
            "fail_streak": str(req.fail_streak) if req.fail_streak is not None else "",
            "judge_reason": req.judge_reason,
            "audit": req.audit or "",
            "human_note": req.human_note,
        },
    )


def action_space(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """get_action_space 的输出：这一步允许的动作名（掩码结果），**数组**。

    **不另记 `count`**（0914 跟进）：它是 `len(names)`，数组自己数得出来。
    `harness` 层——掩码是图控制做的零成本账，不是世界/模型的产出。

    前置条件：req.names 非 None。
    """
    names: list[str] = req.names
    return Rendered(
        EventType.ACT,
        TraceKind.GET_ACTION_SPACE,
        {"names": names},
    )


def retrieve_node(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """**每一次检索的唯一形状**：`{query, refs}`——问了什么、命中是谁。

    六条读口全走这一个渲染函数，形状**逐字相同**；**账名由 `req.kind` 定**
    （`READ_ACT_MEMORY`/`READ_EPISODE_MEMORY`/`READ_KNOWLEDGE`/`READ_TASK_MEMORY`，
    各占一个 kind）：

    | `kind` | `query` 里是什么 | `refs` 里一条是什么 |
    |---|---|---|
    | `read_act_memory` | `episode_id=…`（整局） | `"(episode_id, step)"` 坐标 |
    | `read_episode_memory` | `run_id=…`（等值） | 局 `episode_id` |
    | `read_knowledge` | **BM25 检索词原文** | 命中记录的 `source` 文件名 |
    | `read_task_memory` | `episode_id=…` | task 记忆坐标 |

    **`query` 记的是真正交给记忆读口的东西，不加包装**：四条按等值条件查的写
    `k=v`；两条 BM25 的记那串检索词原文（它本来就带空格，包一层反而失真）。

    **为什么只有一种形状**：`refs` 答"读到的是哪几条"、`query` 答"按什么查的"
    ——这两件事就是检索的全部产出，**正文一个字节都不落这里**：单步记忆按坐标回
    `memory/step_memory/`；知识正文在决策账单的 `prompt` 里；跨局摘要在
    `write_episode_memory` 那条账上。

    **`refs` 是数组、没有 `count`**（0914 跟进）：清单压成一行字符串时，读的人要
    自己猜分词规则（`(ep, step)` 里带空格、文件名不带），判据侧还得维护一张
    "哪条读口按什么数条数"的表；而命中条数**恒等于 `refs` 的长度**，单列一个
    `count` 就是给"同一个数"留第二个能和真相对不上的地方。

    `memory` 层——检索不花模型的钱。

    前置条件：req.query 非 None、req.refs 非 None（空清单交 `[]`，不是省略）。
    """
    assert req.query is not None, "retrieve_node rendered without a query"
    assert req.refs is not None, "retrieve_node rendered without refs"
    body: dict[str, object] = {"query": req.query, "refs": list(req.refs)}
    if req.timings is not None:
        # 只有 read_knowledge 带（0928 324：检索返回值随带分段耗时）；必填形状
        # 仍是 `{query, refs}`，timings 是可选附加键，判据侧"出现了就核形状"。
        body["timings"] = req.timings
    return Rendered(
        EventType.MEMORY_IO,
        req.kind,
        body,
        started_at=req.started_at,
        ended_at=req.ended_at,
    )


def read_selection(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """Render one progressive catalog choice as a strict audit record."""
    assert req.purpose is not None and req.selection_round is not None
    assert req.catalog_count is not None and req.selected_ids is not None
    assert req.selection_reason is not None and req.selection_source is not None
    return Rendered(
        EventType.MEMORY_IO,
        req.kind,
        {
            "purpose": req.purpose,
            "round": req.selection_round,
            "catalog_count": req.catalog_count,
            "selected_ids": req.selected_ids,
            "reason": req.selection_reason,
            "source": req.selection_source,
        },
        started_at=req.started_at,
        ended_at=req.ended_at,
    )


def read_expansion(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """Render expansion counts for audit without applying a content budget."""
    assert req.expanded_ids is not None and req.returned_count is not None
    assert req.missing_count is not None and req.body_characters is not None
    return Rendered(
        EventType.MEMORY_IO,
        req.kind,
        {
            "ids": req.expanded_ids,
            "returned_count": req.returned_count,
            "missing_count": req.missing_count,
            "body_characters": req.body_characters,
        },
        started_at=req.started_at,
        ended_at=req.ended_at,
    )


def advance_step(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """close_step 节点：步数推进的结果。`harness` 层——图控制的记账。

    前置条件：req.next_step 非 None。
    """
    return Rendered(EventType.LIFECYCLE, TraceKind.ADVANCE_STEP, {"next_step": str(req.next_step)})


def verify_verdict(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """verify 链（task_done / episode_done）的校验结论摘要：共核几条、判负几条。

    逐条 verdicts 仍在调用账的正文里（报表按它解析失效率）；
    这里补轻量汇总当链上内容。

    `input` / `output` 不在此账（同 `choose_verdict`：调用账原生自带，不复制）。

    前置条件：req.checked、req.negative 非 None。
    """
    return Rendered(
        EventType.LLM_OUTCOME,
        TraceKind.VERIFY_VERDICT,
        {
            "checked": str(req.checked),
            "negative": str(req.negative),
        },
    )


def plan_verdict(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """run 级 `plan` 节点的决策结论（非账单）。

    `pushed_goals`：压入的新目标描述**数组**，按 `push_goals` 原始列表顺序
    （**调用方注意**：这是模型提出的优先级顺序——"先做"在前，不是最终真正
    入栈的顺序）。**不另记 `pushed_count`**：数组自己数得出来。

    **`kind=plan_verdict` 与 `judge_verdict` 并列**：删掉顶层 `source` 之后，
    "这一步判完了"（judge）与"这一轮规划判完了"（plan）都产出 LLM_OUTCOME，
    只有 `kind` 分得开它们。

    前置条件：req.pushed、req.why 非 None。
    """
    pushed: list[str] = req.pushed
    content: dict[str, Any] = {
        "pushed_goals": pushed,
        "updates": list(req.updates or []),
        "why": req.why,
        "human_note": req.human_note,
    }
    if req.planning is not None:
        content.update(
            planning=req.planning.model_dump(mode="json"),
            planning_round=str(req.planning_round),
            execution_order=req.execution_order,
        )
    return Rendered(EventType.LLM_OUTCOME, TraceKind.PLAN_VERDICT, content)


def task_start(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """task 的边界：任务本体快照 + 局内累计键数基数（`task_id` 在 `meta` 上，正文不重复）。

    前置条件：req.task、req.total_acts 非 None。
    """
    task: Goal = req.task
    return Rendered(
        EventType.LIFECYCLE,
        TraceKind.TASK_START,
        {
            "goal": task.goal,
            "success_criteria": task.success_criteria,
            "max_steps": str(task.max_steps),
            "total_acts": str(req.total_acts),
            "task_goal_id": req.task_goal_id,
        },
    )


def task_end(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """task 的收尾：结算 + 本 task **刚写进库的那条记忆**。

    记忆那一段与 `write_task_memory` **同一份形状**（同一个 `_TASK_BODY_DROP`、
    同一个 `_body`）：收尾账回答"这一 task 结束时带了哪条记忆给父层"，
    写账回答"落库的是什么"——两笔账说的是同一条记录，不该有两种写法。
    代表帧与来源章一样不进正文（`_TASK_BODY_DROP` 已挡），真源仍在记忆库。

    `memory` 为 None（异常收场 / 空章 / `memorize` 报 `existing`）时**不出现这个键**
    ——与 `frame` / `ram` 同一口径：没有就是省略，不写空值哨兵。

    前置条件：req.outcome_task 非 None。
    """
    out = req.outcome_task
    content: dict[str, Any] = {
        "termination": out.termination.value,
        "judge_reason": out.judge_reason,
        "steps_used": str(out.steps_used),
        "task_goal_id": out.task_goal_id,
        "reason": out.reason,
    }
    if out.memory is not None:
        content["memory"] = _body(out.memory, drop=_TASK_BODY_DROP)
    return Rendered(EventType.LIFECYCLE, TraceKind.TASK_END, content)


def task_error(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """task 抛错的收尾（episode 的 `act` 接住时记）：只带 `error`，与 `episode_error` 同口径。

    前置条件：req.error 非 None。
    """
    return Rendered(EventType.LIFECYCLE, TraceKind.TASK_ERROR, {"error": req.error})


def decompose_verdict(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """episode 级拆解的结论：这一版任务链。前置条件：req.tasks、req.why 非 None。"""
    content: dict[str, Any] = {
        "tasks": [
            {
                "task_id": t.goal_id,
                "goal": t.goal,
                "success_criteria": t.success_criteria,
                "max_steps": str(t.max_steps),
            }
            for t in req.tasks
        ],
        "why": req.why,
        "human_note": req.human_note,
    }
    if req.planning is not None:
        content.update(
            planning=req.planning.model_dump(mode="json"),
            planning_round=str(req.planning_round),
            execution_order=req.execution_order,
        )
    return Rendered(EventType.LLM_OUTCOME, TraceKind.DECOMPOSE_VERDICT, content)


def settle_goal(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """run 级盖章：目标表那一行的新状态，audit 空串表示没问人。前置条件：req.goal 非 None。"""
    goal = req.goal
    return Rendered(
        EventType.LIFECYCLE,
        TraceKind.SETTLE_GOAL,
        {
            "episode_goal_id": goal.goal.goal_id,
            "status": goal.status.value,
            "episode_id": goal.last_child_id or "",
            "attempts": str(goal.attempts),
            "audit": req.audit or "",
            "note": goal.note,
            "overturned": str(goal.overturned).lower(),
            "fail_streak": str(req.fail_streak) if req.fail_streak is not None else "",
        },
    )


def review_inject(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """插话一次：表单种类、人的回话（空串 = 没意见）、是不是人真答的、等了多久。

    前置条件：req.review 带 `form_kind`。
    """
    mark = req.review
    assert mark is not None and mark.form_kind
    return Rendered(
        EventType.LIFECYCLE,
        TraceKind.REVIEW_INJECT,
        {
            "form_kind": mark.form_kind,
            "reply": mark.reply,
            "answered": str(mark.answered).lower(),
            "by": mark.by,
            "wait_s": f"{mark.wait_s:.3f}",
            "capped": str(mark.capped).lower(),
            "round": str(mark.round),
        },
    )


def review_audit(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """审一次：审的是什么、认 / 推翻与理由、是不是人真答的、等了多久。

    前置条件：req.review 带 `form_kind` 与 `verdict`。
    """
    mark = req.review
    assert mark is not None and mark.form_kind and mark.verdict
    return Rendered(
        EventType.LIFECYCLE,
        TraceKind.REVIEW_AUDIT,
        {
            "form_kind": mark.form_kind,
            "verdict": mark.verdict,
            "note": mark.note,
            "answered": str(mark.answered).lower(),
            "by": mark.by,
            "wait_s": f"{mark.wait_s:.3f}",
            "capped": str(mark.capped).lower(),
            "round": str(mark.round),
        },
    )


def settle_task(req: FromHarnessToTraceToolAppendReq) -> Rendered:
    """episode 级盖章：任务表那一行的定案 + 被放弃的剩余条目，audit 空串表示没问人。

    写在 episode 层（`meta.task_id` = 本局），所以被盖章的 task 在正文里点名（`task_id`）。
    前置条件：req.task_entry 非 None。
    """
    entry = req.task_entry
    return Rendered(
        EventType.LIFECYCLE,
        TraceKind.SETTLE_TASK,
        {
            "task_id": entry.last_child_id or entry.goal.goal_id,
            "task_goal_id": entry.goal.goal_id,
            "attempts": str(entry.attempts),
            "status": entry.status.value,
            "round": str(entry.round),
            "audit": req.audit or "",
            "note": entry.note,
            "overturned": str(entry.overturned).lower(),
            "abandoned": list(req.abandoned or []),
            "fail_streak": str(req.fail_streak) if req.fail_streak is not None else "",
        },
    )

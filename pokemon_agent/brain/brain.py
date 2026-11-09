"""Brain —— **一切需要 LLM 才能回答的问题，都在这个类里。**

它不是"一个模型"，是**一组互不通气的模型技能**的容器：

    choose     看着当前画面和可用动作，问一次模型选下一步  decide_llm
    judge      看着当前画面和目标，判达成没达成（三层共用）  judge_llm
    reflect    把这一键整理成一条可检索的经验            （本版无模型调用）
    verify     给下级记忆逐条标正 / 负样本               summary_llm（缺省同 judge_llm）
    summarize  用正负两组当参考蒸馏成一条上级记忆         summary_llm（缺省同 judge_llm）
    plan       看 run 级历史 + 目标表，问一次模型该推什么目标 / 改哪行  plan_llm
    decompose  把 episode 目标拆成只靠观测 + 固定动作空间可完成的 task 链  plan_llm

**七个调模型的方法都是「问一次」的语义，没有一个内部重试。** 失败时**一律抛
`AttemptFailed` 家族**（`DecisionAttemptFailed` / `PlanAttemptFailed` /
`DecomposeAttemptFailed` / `JudgeAttemptFailed` / `VerifyAttemptFailed` /
`SummarizeAttemptFailed`），
异常携带这一次尝试的 `ModelCall`。重试循环住 `direct/brain_tool.py`，
预算住配置文件（`config.json` 的 `retry`）——**大脑不知道"问几次"这件事**。

由此跟着两条推论：

- **没有"降级"这回事**。`judge` 曾把调用失败吞成 `done=False`、`verify` 吞成
  "全部标负"、`summarize` 吞成 `summary=None`——那是把"这条链路坏了"
  伪装成"业务结论就是如此"，在 trace 里表现为成功率悄悄变 0 而失败原因看不见。
  现在它们照抛，兜底由调用方的重试预算决定。
- **`attempt` 字段不由大脑盖**。它属于"这是第几次尝试"，只有循环控制者知道。

**它不写 trace，也不知道自己在哪一局。** 八个方法（含不调模型的
`reflect`）都不收 `step`/`episode_id`/
`run_id`——构造函数里也没有 `TracePort`——账跟着结果交给调用方。
规则只有一句：**谁控制循环，谁记账。**

**`choose` 和 `judge` 必须分开。** 让做决策的模型顺便回答"我成功了吗"是误差同源：
它读错画面 → 以为达成了 → 判成功，错得越离谱数字越好看。隔离靠两条硬约束维持：
`judge()` 看得到最近几步**发生了什么**，但拿不到决策者对那几步的任何说辞；
`judge_llm` 是**另一个 provider 实例**，哪怕型号相同。

**`verify` 和 `summarize` 分开**（曾合并为一次调用，理由是省一次模型往返）。
拆开的取舍：两次调用、两次记账，换来的是"校验失败不必然导致摘要拿不到"——
调用方可以自己决定"校验不可靠时还蒸不蒸"。

**无状态**（铁律 1）：没有任何跨步骤的实例变量，构造函数存的是不可变的协作者；
连续两次用相同参数调 `choose()`，行为必须完全一致。只认识 Protocol（铁律 2）。

**只收裸字段、只吐自己的方言。** 入参里没有本项目任何模块的类型（`Observation`/
`ActMemory`/`ActionSpace` 都不认识）——那些在进这里之前就被调用方渲染成文本了，
或者被拆成裸字段（`keys`/`images`）。返回值是 brain 自己的形状，谁要用谁转换。

完整论证——为什么这仍不是独立真值——见 `docs/spec/brain/SPEC.md`。
"""

from __future__ import annotations

import json
import time
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import ValidationError

from pokemon_agent.brain.errors import (
    DecisionAttemptFailed,
    DecomposeAttemptFailed,
    IllegalAction,
    JudgeAttemptFailed,
    ParseFailure,
    PlanAttemptFailed,
    SummarizeAttemptFailed,
    VerifyAttemptFailed,
)
from pokemon_agent.brain.interface import JudgeProvider, LLMProvider
from pokemon_agent.brain.schemas import LlmCompleteReq, VisionDescribeReq

from .interface import (
    Action,
    ActionSegment,
    CatalogEntry,
    ChooseResult,
    DecomposeResult,
    Decomposition,
    EpisodeSummary,
    ExpansionChoice,
    JudgeResult,
    ModelCall,
    PlanResult,
    RunPlan,
    RunSummary,
    ScriptArg,
    ScriptCall,
    ScriptSignature,
    SelectExpansionResult,
    SummarizeResult,
    SummarizeRunResult,
    VerifyResult,
    VerifyVerdict,
)
from .interface.domain.judgement import Judgement
from .planning_output import normalize_budget_amounts


def _strip_json_fence(text: str) -> str:
    """剥掉模型常见的 ```json 代码围栏；没有围栏则原样返回。

    模型给 JSON 包 markdown 围栏是最常见的格式偏差（brain 的决策/判定与
    run 级 plan 都实测遇到过）。只处理最外层围栏，不做任何内容修复——
    内容坏了应该让解析失败走重试，而不是在这里猜着改。
    """
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("```", maxsplit=2)[1].strip()
        if stripped[:4].lower() == "json":
            stripped = stripped[4:].strip()
    return stripped


def _load_json(text: str) -> tuple[object, int]:
    """剥围栏后，从第一个 `{` 或 `[` 起读出**一个完整的 JSON 值**，它之后的内容一律忽略。

    容忍的只是**这个值之外**的多余内容：前面的一句话、后面多出的 `}`、解释文字、第二个对象
    （只取第一个）。值内部的语法错误（漏逗号、单引号、尾逗号、注释）与截断照样抛
    `json.JSONDecodeError`——那些交给重试，不在这里猜着修。`[` 也算起点，是因为校验链
    允许顶层直接是数组。
    """
    stripped = _strip_json_fence(text)
    starts = [i for i in (stripped.find("{"), stripped.find("[")) if i >= 0]
    if not starts:
        raise json.JSONDecodeError("no JSON value found", stripped, 0)
    start = min(starts)
    value, end = json.JSONDecoder().raw_decode(stripped, start)
    extra_characters = sum(not character.isspace() for character in stripped[:start])
    extra_characters += sum(not character.isspace() for character in stripped[end:])
    return value, extra_characters


def _override(thinking: bool | None) -> str:
    """思考开关覆盖的记账写法。

    `None`（沿用 provider）→ `"none"`；布尔 → 小写 `"true"` / `"false"`。
    """
    return "none" if thinking is None else str(thinking).lower()


def _json_extra_characters(text: str) -> int:
    try:
        _, extra_characters = _load_json(text)
    except json.JSONDecodeError:
        return 0
    return extra_characters


_SUMMARY_FIELDS = (
    "summary",
    "reason",
    "quality_rationale",
    "markdown",
    "reusable_patterns",
    "critical_decisions",
    "failure_points",
    "applicable_scenes",
    "tags",
    "quality_score",
    "index",
)


def _summary_extra_fields(text: str) -> list[str]:
    try:
        raw, _extra_json_characters = _load_json(text)
    except json.JSONDecodeError:
        return []
    if not isinstance(raw, dict):
        return []
    return sorted(set(raw) - set(_SUMMARY_FIELDS))


@dataclass(frozen=True)
class _Answer:
    text: str
    input_tokens: int
    output_tokens: int
    cached_tokens: int
    reasoning_tokens: int
    reasoning_content: str
    truncated: bool
    timeout_s: float


def _answer_payload(
    answer: _Answer,
    *,
    extra_json_characters: int = 0,
    images_not_sent: int = 0,
) -> dict[str, str]:
    payload = {
        "input_tokens": str(answer.input_tokens),
        "output_tokens": str(answer.output_tokens),
        "cached_tokens": str(answer.cached_tokens),
        "reasoning_tokens": str(answer.reasoning_tokens),
        "timeout_s": str(answer.timeout_s),
    }
    if answer.reasoning_content:
        payload["reasoning_content"] = answer.reasoning_content
    if answer.truncated:
        payload["warn_output_truncated"] = str(answer.output_tokens)
    if extra_json_characters:
        payload["warn_json_extra_ignored"] = str(extra_json_characters)
    if images_not_sent:
        payload["warn_images_not_sent"] = str(images_not_sent)
    return payload


class Brain:
    """`BrainPort` 的唯一实现。"""

    def __init__(
        self,
        decide_llm: LLMProvider | None = None,
        judge_llm: JudgeProvider | None = None,
        summary_llm: JudgeProvider | None = None,
        plan_llm: LLMProvider | None = None,
        retrieve_llm: LLMProvider | None = None,
    ) -> None:
        """依赖全部注入，类型标成接口而非实现（CLAUDE.md 第三节第 3 条）。

        **四个 provider 都可以缺省（0922 184）**：按需装配——某层 runtime 只用
        brain 的一部分能力时（run 层只用 `plan`），用不到的 provider 可以不传；
        对应方法入口的 assert 会把"没配就调"当场拦下（构造前置弱化的另一半，
        assert 是它唯一的执行者）。

        `judge_llm` 单独一个参数、哪怕和 `decide_llm` 同型号：换判定模型时只改装配处，
        manifest 里两条链路也才看得出是可以分别选型的。

        `summary_llm`：step 校验 / 蒸馏（`verify`/`summarize`）用的模型，单独一个参数——
        跟 `judge_llm` 同理，哪怕型号相同也不共用同一个 provider 实例，manifest
        才看得出这条链路可以单独换型号/调参。缺省（`None`）回退到 `judge_llm`：
        两者都是"独立判定"性质，不传时沿用旧行为（复用同一个判定模型）。

        `plan_llm`：run 级规划（`plan`）用的模型，同样单独一个参数、
        缺省回退到 `judge_llm`——跟 `summary_llm` 同理：规划和判定都不是"决策"，
        分组更接近，装配处（`build.py`）实际也一直把这条链路的模型跟
        judge/verify 放在同一个供应商（火山方舟）下。类型是纯 `LLMProvider`
        （不是 `JudgeProvider`）：plan / decompose 与 choose 一样检查 multimodal
        标志，有图且可用时走 describe()，否则走 complete()。

        `judge_llm`/`summary_llm` 的类型是 `JudgeProvider`（brain 自己的协议：
        `complete()` + `describe()`），不是纯 `LLMProvider`——`judge()`/`verify()`/
        `summarize()` 带得到截图时会走 `describe()` 问一次多模态，一张图都
        凑不齐时才退化成 `complete()`。`decide_llm` 也一样：类型虽是纯
        `LLMProvider`，`choose()` 会查 provider 实例上的 `multimodal` 布尔
        （`_OpenAICompatibleBase` 都带）——为真且有图走 `describe()`，
        否则纯文本。**转发表在 brain 这一层**，provider 的 `complete()`
        不收图、不内部分叉。
        **这份视觉能力来自 brain 自己持有的实例**（`QwenProvider`/`ArkProvider`
        都继承 `_MultimodalMixin`），不借 `world` 的任何协议。

        **没有 `max_retries`**——决策重试的预算和循环都在调用方
        （`retry.brain_max_attempts`，见 `config.json`），大脑不知道
        "问几次"这件事，只知道"问一次"。

        存下四个 provider，此后不再变——prompt 全部由调用方拼好递进来。
        """
        self._decide = decide_llm
        self._judge_llm = judge_llm
        self._summary_llm = summary_llm or judge_llm
        self._plan_llm = plan_llm or judge_llm
        self._retrieve_llm = retrieve_llm
        # `decide_action.md`/`judge_success.md`/`verify.md`/`run_plan.md`
        # 完全不在这里——六个方法都只接收调用方已经拼好的 prompt
        # 字符串，`Brain` 不知道 `pokemon_agent.prompts` 这个包的存在，谁调用
        # 它、prompt 从哪来，`Brain` 不关心。

    # ---- 决策 ----

    def choose(
        self,
        *,
        prompt: str,
        keys: Sequence[str],
        images: Sequence[str] = (),
        scripts: Sequence[ScriptSignature] = (),
    ) -> ChooseResult:
        """一次决策尝试：问一次模型、解析。**不重试**——重试是调用方的循环。

        **只认 `prompt` + `images`**：动作空间说明、目标栈、已知事实、记忆、
        领域知识、人类插话，以及"怎么选"的全部规则，全部由调用方拼好
        （`pokemon_agent.prompt.PromptGateway.render()`）；图也由
        调用方（tool 层）拼好递进来。

        **转发表在这里、不在 provider 里**（0915 129）：入参带了图、且当前
        决策模型的 `multimodal` 标志为真 → 走 `describe()`（与 judge 同一条
        多模态发送路，floor 丢图检测照过）；两者缺一 → 退化纯文本
        `complete()`。`LlmCompleteReq` 是纯文本信封，provider 不内部分叉。

        后置条件：成功时返回的 `ChooseResult.action` 的每个 `name` 都在
        `keys` 内；脚本名都在签名表内；`calls` 恰好这一次尝试的一条账
        （多次尝试的累积由调用方的重试循环做）；**动作里不含任何被调用方改写过的
        字段**——"这个键在当前世界里连按几次才有意义"是世界语义，不归大脑管。
        失败：模型调不通 / 解析不出来 / 选了不存在的键，都抛
        `DecisionAttemptFailed`（附这次的账）——**"要不要再问一次"交给调用方**。

        步骤 1：调模型。
        步骤 2：解析，失败就把账封进异常抛出去；成功就打包成 `ChooseResult` 交回去。
        """
        assert self._decide is not None, (
            "choose() 需要一个 decide provider——这次装配没给它（按需装配）"
        )
        # 步骤 1：调模型。**调不通也是"这一次失败"**，转成 AttemptFailed
        # 跟解析失败走同一个出口——调用方只需要 `except DecisionAttemptFailed` 一处。
        with_vision = bool(images) and bool(getattr(self._decide, "multimodal", False))
        # `sent_images` = **真发给模型的图**（发给什么存什么）：转发表退化成
        # 纯文本时为空列表，账上的 `images` 因此如实反映模型收到的东西。
        sent_images = list(images) if with_vision else []
        t0 = time.time()
        try:
            answer = self._ask(self._decide, prompt, sent_images)
            t1 = time.time()
        except Exception as exc:  # noqa: BLE001
            call = ModelCall(
                payload={
                    **self._identity(self._decide),
                    "ok": "false",
                    "prompt": prompt,
                    "images": sent_images,
                    "started_at": t0,
                    "ended_at": time.time(),
                },
                error_kind=type(exc).__name__,
                error=f"{exc}",
            )
            raise DecisionAttemptFailed(call) from exc

        # 步骤 2：解析。
        parsed: Action | None = None
        kind = reason = ""
        extra_json_characters = 0
        try:
            parsed, extra_json_characters = self._parse_action(answer.text, keys, scripts)
        except (ParseFailure, IllegalAction) as exc:
            kind, reason = type(exc).__name__, str(exc)
            extra_json_characters = _json_extra_characters(answer.text)
        except ValidationError as exc:
            # `ValidationError` **不是** `AgentError` 的子类，不带上会让这次
            # 尝试之外的异常穿透。正常走不到（`_parse` 已经验过），但那套校验
            # 写了两遍且没有机制保证同步——兜住，退化成一次可统计的解析失败。
            kind, reason = "ParseFailure", f"Action 字段不合法：{exc.errors()[:1]}"
            extra_json_characters = _json_extra_characters(answer.text)

        # 一次模型调用 = 一条账，成功失败都留：失败的那次同样烧了 token，
        # 而 `raw` 让改进解析器之后能离线重算，不必再花钱重跑。
        call = ModelCall(
            payload={
                **self._identity(self._decide),
                **_answer_payload(
                    answer,
                    extra_json_characters=extra_json_characters,
                    images_not_sent=len(images) if images and not with_vision else 0,
                ),
                "ok": str(parsed is not None).lower(),
                "raw": answer.text,
                "prompt": prompt,
                # 发给什么存什么：模型真收到图的账里才有图（转发表退化成
                # 纯文本时为空列表——"带了图但没发出去"在这条账上看得见）
                "images": sent_images,
                "started_at": t0,
                "ended_at": t1,
            },
            error_kind=kind,
            error=reason,
        )
        if parsed is None:
            raise DecisionAttemptFailed(call)

        # 出口断言（postcondition）：大脑不会产出空动作或调用方没给的动作名。
        # `_parse` 已逐段校验过，这里是运行时全覆盖的兜底证明。
        assert parsed.sequence or parsed.script is not None, "choose() returned an empty action"
        assert all(seg.name in keys for seg in parsed.sequence), (
            f"brain chose key outside {list(keys)}"
        )
        assert parsed.script is None or any(m.name == parsed.script.name for m in scripts), (
            f"brain chose script outside {[m.name for m in scripts]}"
        )
        return ChooseResult(action=parsed, calls=[call])

    # ---- 规划（run 级）----

    def plan(
        self,
        *,
        prompt: str,
        goal_stack: Sequence[str],
        history: Sequence[str],
        max_push: int,
        images: Sequence[str] = (),
        thinking: bool | None = None,
    ) -> PlanResult:
        """一次 run 级规划尝试：问一次模型、解析。**不重试**——重试是调用方
        的循环，跟 `choose()` 同一个分工。

        **四块素材：`goal_stack` / `history` / `max_push` / `prompt`**——
        规划必须有它们，签名是那个约定的具象（见 `BrainPort.plan`）。
        本方法**不消费**前三块：它们已经由调用方渲进 `prompt` 了，
        这里收下只为让"规划要什么"在接口上立得住。

        images 是各局首末帧；有图且 plan_llm.multimodal 为真时走 describe()，
        否则走 complete()。账里的 images 只记录实际发出的图。

        失败：模型调不通 / 解析不出 `RunPlan`，都抛 `PlanAttemptFailed`（附这次的账）。

        thinking 在纯文本路径原样进 LlmCompleteReq；None 沿用 provider 设置。
        VisionDescribeReq 没有 thinking 字段，带图路径无法应用覆盖，账仍记录传入值；
        空回复后调用方传 False 重试也不会改变带图请求的思考设置。

        步骤 1：调模型（plan_llm，按多模态能力分派）。
        步骤 2：解析，失败就把账封进异常抛出去；成功就打包成 `PlanResult` 交回去。
        """
        assert self._plan_llm is not None, (
            "plan() 需要一个 plan provider——这次装配没给它（按需装配）"
        )
        # 步骤 1：调模型。
        with_vision = bool(images) and bool(getattr(self._plan_llm, "multimodal", False))
        sent_images = list(images) if with_vision else []
        t0 = time.time()
        try:
            answer = self._ask(self._plan_llm, prompt, sent_images, thinking=thinking)
            t1 = time.time()
        except Exception as exc:  # noqa: BLE001  调不通也是"这一次失败"
            call = ModelCall(
                payload={
                    **self._identity(self._plan_llm),
                    "ok": "false",
                    "prompt": prompt,
                    "images": sent_images,
                    "thinking_override": _override(thinking),
                    "started_at": t0,
                    "ended_at": time.time(),
                },
                error_kind=type(exc).__name__,
                error=f"{exc}",
            )
            raise PlanAttemptFailed(call) from exc

        # 步骤 2：解析。
        parsed: RunPlan | None = None
        normalizations: list[str] = []
        kind = reason = ""
        extra_json_characters = 0
        try:
            parsed, normalizations, extra_json_characters = self._parse_plan(answer.text)
        except ParseFailure as exc:
            kind, reason = type(exc).__name__, str(exc)
            extra_json_characters = _json_extra_characters(answer.text)

        # 一次模型调用 = 一条账，成功失败都留：失败的那次同样烧了 token。
        call = ModelCall(
            payload={
                **self._identity(self._plan_llm),
                **_answer_payload(
                    answer,
                    extra_json_characters=extra_json_characters,
                    images_not_sent=len(images) if images and not with_vision else 0,
                ),
                "thinking_override": _override(thinking),
                "ok": str(parsed is not None).lower(),
                **({"normalizations": normalizations} if normalizations else {}),
                "raw": answer.text,
                "prompt": prompt,
                "images": sent_images,
                "started_at": t0,
                "ended_at": t1,
            },
            error_kind=kind,
            error=reason,
        )
        if parsed is None:
            raise PlanAttemptFailed(call)

        return PlanResult(plan=parsed, calls=[call])

    def decompose(
        self,
        *,
        prompt: str,
        goal: str,
        context: Sequence[str],
        max_tasks: int,
        images: Sequence[str] = (),
        thinking: bool | None = None,
    ) -> DecomposeResult:
        """一次 episode 级拆解尝试：问一次模型、解析成 `Decomposition`。**不重试**。

        素材（`goal`/`context`/`max_tasks`）已由调用方渲进 `prompt`，这里收下只为
        让"拆解要什么"在接口上立得住。images 是各 task 首末帧，走 plan_llm；
        有图且 multimodal 为真时用 describe()，否则用 complete()。

        失败：模型调不通 / 解析不出 `Decomposition`，都抛 `DecomposeAttemptFailed`。

        thinking 同 plan()：带图请求无法应用覆盖，账仍记录传入值；
        空回复后 False 重试对带图请求的思考设置无效。

        步骤 1：调模型。
        步骤 2：解析，失败封账抛出；成功打包成 `DecomposeResult`。
        """
        assert self._plan_llm is not None, (
            "decompose() 需要一个 plan provider——这次装配没给它（按需装配）"
        )
        assert max_tasks > 0, "decompose() got a non-positive max_tasks"
        # 步骤 1：调模型。
        with_vision = bool(images) and bool(getattr(self._plan_llm, "multimodal", False))
        sent_images = list(images) if with_vision else []
        t0 = time.time()
        try:
            answer = self._ask(self._plan_llm, prompt, sent_images, thinking=thinking)
            t1 = time.time()
        except Exception as exc:  # noqa: BLE001  调不通也是"这一次失败"
            call = ModelCall(
                payload={
                    **self._identity(self._plan_llm),
                    "ok": "false",
                    "prompt": prompt,
                    "images": sent_images,
                    "thinking_override": _override(thinking),
                    "started_at": t0,
                    "ended_at": time.time(),
                },
                error_kind=type(exc).__name__,
                error=f"{exc}",
            )
            raise DecomposeAttemptFailed(call) from exc

        # 步骤 2：解析。
        parsed: Decomposition | None = None
        normalizations: list[str] = []
        kind = reason = ""
        extra_json_characters = 0
        try:
            parsed, normalizations, extra_json_characters = self._parse_decomposition(answer.text)
        except ParseFailure as exc:
            kind, reason = type(exc).__name__, str(exc)
            extra_json_characters = _json_extra_characters(answer.text)
        call = ModelCall(
            payload={
                **self._identity(self._plan_llm),
                **_answer_payload(
                    answer,
                    extra_json_characters=extra_json_characters,
                    images_not_sent=len(images) if images and not with_vision else 0,
                ),
                "thinking_override": _override(thinking),
                "ok": str(parsed is not None).lower(),
                **({"normalizations": normalizations} if normalizations else {}),
                "raw": answer.text,
                "prompt": prompt,
                "images": sent_images,
                "started_at": t0,
                "ended_at": t1,
            },
            error_kind=kind,
            error=reason,
        )
        if parsed is None:
            raise DecomposeAttemptFailed(call)
        return DecomposeResult(decomposition=parsed, calls=[call])

    @staticmethod
    def _parse_decomposition(text: str) -> tuple[Decomposition, list[str], int]:
        """解析拆解提案并返回固定单位注入记录；失败抛 `ParseFailure`。"""
        stripped = _strip_json_fence(text)
        try:
            raw, extra_json_characters = _load_json(stripped)
        except json.JSONDecodeError as exc:
            raise ParseFailure(text, f"not valid json ({exc.msg})") from exc
        if not isinstance(raw, dict):
            raise ParseFailure(text, "top level is not an object")
        raw, normalizations = normalize_budget_amounts(raw, "actions")
        try:
            return Decomposition.model_validate(raw), normalizations, extra_json_characters
        except ValidationError as exc:
            raise ParseFailure(text, f"Decomposition 字段不合法：{exc.errors()[:1]}") from exc

    # ---- 判定 ----

    def judge(
        self,
        *,
        prompt: str,
        goal: str,
        history: Sequence[str],
        images: Sequence[str] = (),
    ) -> JudgeResult:
        """一次判定尝试：问一次模型、解析裁决。**不重试**——重试是调用方的循环。

        **三块素材：`goal` / `history` / `prompt`**——判定必须有它们，签名是
        那个约定的具象（见 `BrainPort.judge` 的说明）。本方法**不消费
        `goal`/`history`**：它们已经由调用方渲进 `prompt` 了，这里收下只为
        让"判定要什么"在接口上立得住。收下不读是有意的——将来判定链路要
        独立演进（比如按 `history` 长度决定要不要带图），改这一处就够。

        后置条件：成功时 `calls` 恰好一条（这次尝试自己的账）。
        失败：模型调不通、输出不是合法裁决，都抛 `JudgeAttemptFailed`
        （附这次的账）——**"要不要再问一次"交给调用方**。

        步骤 1：调模型（有图走 `describe()`，无图退化成 `complete()`）。
        步骤 2：解析裁决，失败就把账封进异常抛出去；成功就打包成 `JudgeResult`。
        """
        assert self._judge_llm is not None, (
            "judge() 需要一个 judge provider——这次装配没给它（按需装配）"
        )
        # 步骤 1：调模型。**异常也留账**——调不通的那次没烧 token，
        # 但"这次为什么不成立"必须是可统计的，所以补一条只有错误信息的账。
        kind = ""
        t0 = time.time()
        try:
            answer = self._ask(self._judge_llm, prompt, images)
            t1 = time.time()
        except Exception as exc:  # noqa: BLE001  调不通也是"这一次失败"，转成 AttemptFailed
            kind = type(exc).__name__
            call = ModelCall(
                payload={
                    **self._identity(self._judge_llm),
                    "ok": "false",
                    "prompt": prompt,
                    "images": list(images),
                    "started_at": t0,
                    "ended_at": time.time(),
                },
                error_kind=kind,
                error=f"{exc}",
            )
            raise JudgeAttemptFailed(call) from exc

        # 步骤 2：解析裁决。
        decision, why, kind, extra_json_characters = self._parse_verdict(answer.text)

        call = ModelCall(
            payload={
                **self._identity(self._judge_llm),
                **_answer_payload(answer, extra_json_characters=extra_json_characters),
                "raw": answer.text,
                "ok": str(not kind).lower(),
                "prompt": prompt,
                # 带没带图、带了哪几张，直接看 `images`——发给什么存什么，
                # "这次判错是没带图还是带了图也判错"从此可分。
                "images": list(images),
                "started_at": t0,
                "ended_at": t1,
            },
            error_kind=kind,
            error=why if kind else "",
        )
        if kind:
            raise JudgeAttemptFailed(call)

        return JudgeResult(decision=decision, why=why, calls=[call])

    @staticmethod
    def _identity(llm: object) -> dict[str, str]:
        """读取本次调用句柄的公开身份；旧替身缺少属性时记空串。"""
        return {
            "provider": getattr(llm, "PROVIDER_NAME", ""),
            "model": getattr(llm, "model_name", ""),
        }

    @staticmethod
    def _ask(
        provider: JudgeProvider | LLMProvider,
        prompt: str,
        images: Sequence[str],
        *,
        thinking: bool | None = None,
    ) -> _Answer:
        """问一次：`images` 非空就带图问（`describe()`），空的话退化成
        纯文本（`complete()`）——一张便利副本缺失不该让整条判定链路直接失败，
        降级成纯文本判定总比抛异常/硬编一个失败结果强。

        **调用方要保证**：`images` 非空时 `provider` 真的有 `describe()`——
        `judge`/`verify`/`summarize` 的 provider 类型就带；choose / plan / decompose
        只有 provider 的 multimodal 标志为真才会带图进来。
        类型联合只是把"两个位置都可能传"写出来，运行时分派靠的是这条前置条件。

        **`images` 是 base64 字符串不是原始 bytes**：直接进
        `VisionDescribeReq.images`（`list[str]`，见
        `brain/schemas/vision.py`）——调用方（`direct/brain_tool.py`）从
        harness 的截图拿到什么就传什么，不做编解码。类型写成 `bytes` 曾是
        一处**说谎的注解**：运行时值是字符串，谁照着注解去 `b64decode`
        一步就会在构造请求时炸（0913 真机核对实测，见 CHANGELOG）。

        将两种响应映射成统一的 `_Answer`，调用方不需区分文本与视觉字段名。
        """
        if images:
            resp = provider.describe(VisionDescribeReq(images=list(images), prompt=prompt))
            return _Answer(
                text=resp.text,
                input_tokens=resp.input_tokens,
                output_tokens=resp.output_tokens,
                cached_tokens=resp.cached_tokens,
                reasoning_tokens=resp.reasoning_tokens,
                reasoning_content=resp.reasoning_content,
                truncated=resp.truncated,
                timeout_s=resp.timeout_s,
            )
        completion = provider.complete(LlmCompleteReq(prompt=prompt, thinking=thinking))
        return _Answer(
            text=completion.text,
            input_tokens=completion.prompt_tokens,
            output_tokens=completion.completion_tokens,
            cached_tokens=completion.cached_tokens,
            reasoning_tokens=completion.reasoning_tokens,
            reasoning_content=completion.reasoning_content,
            truncated=completion.truncated,
            timeout_s=completion.timeout_s,
        )

    @staticmethod
    def _parse_verdict(text: str) -> tuple[str, str, str, int]:
        """解析单一 decision；缺失或非法结论为显式解析失败。"""
        try:
            raw, extra_json_characters = _load_json(text)
            result = Judgement.model_validate(raw)
        except (json.JSONDecodeError, ValidationError) as exc:
            extra_json_characters = _json_extra_characters(text)
            return "continue", f"判定输出不合法：{exc}", "ParseFailure", extra_json_characters
        return result.decision, result.why, "", extra_json_characters

    # ---- step 记忆校验（独立判定器）----

    def verify(
        self,
        *,
        prompt: str,
        entries: Sequence[str],
        goal: str,
        knowledge: str,
        images: Sequence[str] = (),
    ) -> VerifyResult:
        """一次校验尝试：问一次模型、解析逐条裁决。**不重试**——重试是调用方的循环。

        校验的动机：step 记忆是模型自述（`reflect` 拼的 before/action/after），
        没有验证——直接当事实喂蒸馏，错误操作会被蒸馏成经验并跨局传播。

        **四块素材：`entries` / `goal` / `knowledge` /
        `prompt`**（见 `BrainPort.verify`）。本方法只**消费 `entries`**
        （数它的长度：`verdicts` 要跟它等长对齐）——其余三块收下不读，
        同样因为素材已由调用方渲进 `prompt`，签名立的是约定。

        **过滤不在这里**——本方法只判，谁想用可信的那部分自己筛。

        后置条件：成功时 `verdicts` 与 `entries` **等长**且按 `index` 顺序；
        `calls` 恰好一条。
        失败：模型调不通、输出解析不出，都抛 `VerifyAttemptFailed`（附这次的账）。

        **解析不出时会「全部标不可靠」还是抛**：抛。以前的保守兜底
        （解析失败→全部标不可靠）与"这一局记忆确实都不可信"在结果上无法区分，
        静默吞掉了"校验器坏了"这个事实。现在兜底的责任在调用方的重试预算里。
        """
        count = len(entries)

        assert self._summary_llm is not None, (
            "verify() 需要一个 verify provider——这次装配没给它（按需装配）"
        )
        # 步骤 1：调模型。
        t0 = time.time()
        try:
            answer = self._ask(self._summary_llm, prompt, images)
            t1 = time.time()
        except Exception as exc:  # noqa: BLE001  调不通也是"这一次失败"
            call = ModelCall(
                payload={
                    **self._identity(self._summary_llm),
                    "ok": "false",
                    "prompt": prompt,
                    "images": list(images),
                    "started_at": t0,
                    "ended_at": time.time(),
                },
                error_kind=type(exc).__name__,
                error=f"{exc}",
            )
            raise VerifyAttemptFailed(call) from exc

        # 步骤 2：解析。**解析失败也走异常**——`_parse_verify` 仍返回补齐的列表，
        # 但"有没有解析成功"由它另给的标志决定，没成功就把账封进异常。
        verdicts, parse_kind, parse_reason, extra_json_characters = self._parse_verify(
            answer.text, count
        )

        call = ModelCall(
            payload={
                **self._identity(self._summary_llm),
                **_answer_payload(answer, extra_json_characters=extra_json_characters),
                "raw": answer.text,
                "ok": str(not parse_kind).lower(),
                "prompt": prompt,
                "images": list(images),
                "started_at": t0,
                "ended_at": t1,
            },
            error_kind=parse_kind,
            error=parse_reason,
        )
        if parse_kind:
            raise VerifyAttemptFailed(call)

        return VerifyResult(verdicts=verdicts, calls=[call])

    @staticmethod
    def _parse_verify(text: str, count: int) -> tuple[list[VerifyVerdict], str, str, int]:
        """解析校验输出，按 `count` 补全、强制按 `index` 顺序输出。

        返回 `(verdicts, 失败类型, 失败原因)`——第三项为空串表示解析成功。
        **解析失败时也返回一份「全部标负样本」的列表**（长度、顺序都对），
        因为调用方拿到异常后如果决定降级，要的正是这份保守结果；
        交给它比让它在异常里自己造一份更省事（`verify` 自己**不**降级，
        它照抛，降级是 tool 层的决定）。

        模型可能漏条、乱序、重复——`by_index` 按 `index` 收；漏掉的条目
        标注"校验遗漏该条"但**不算整体解析失败**（那是模型少判了一条，
        不是输出坏了，标负样本正是保守的正确答案——不确认达标就不给下游
        `summarize` 喂）。

        重复 `index` 时**后出现的覆盖先出现的**（`by_index` 字典按序赋值的
        自然结果）——模型自我修正的最后一条算数，这个行为是有意的。

        以下三种算「输出坏了」，整份按解析失败（`ParseFailure`）处理：
        顶层不是列表也不是带 `verdicts` 键的对象、`verdicts` 本身不是列表、
        某条的 `positive` 存在但不是真正的布尔值（字符串 "false" 被
        `bool()` 判真会把负样本反转成正样本，方向反了）。
        `positive` 键缺失不算坏——那条按负样本。
        """
        extra_json_characters = 0
        try:
            raw, extra_json_characters = _load_json(text)
            items = raw["verdicts"] if isinstance(raw, dict) else raw
            if not isinstance(items, list):
                raise TypeError(f"verdicts 不是列表，是 {type(items).__name__}")
            by_index = {
                int(item["index"]): item
                for item in items
                if isinstance(item, dict) and "index" in item
            }
            for item in items:
                if (
                    isinstance(item, dict)
                    and "positive" in item
                    and not isinstance(item["positive"], bool)
                ):
                    raise TypeError(f"positive 不是布尔值，是 {type(item['positive']).__name__}")
        except Exception as exc:  # noqa: BLE001  畸形，保守兜底 + 上抛
            return (
                [
                    VerifyVerdict(index=i, positive=False, why="校验输出解析失败")
                    for i in range(count)
                ],
                "ParseFailure",
                f"校验输出无法解析：{type(exc).__name__}",
                _json_extra_characters(text),
            )

        verdicts: list[VerifyVerdict] = []
        for i in range(count):
            item = by_index.get(i)
            if item is None:
                verdicts.append(
                    VerifyVerdict(index=i, positive=False, why="校验遗漏该条，按负样本处理")
                )
            else:
                verdicts.append(
                    VerifyVerdict(
                        index=i,
                        positive=bool(item.get("positive", False)),
                        why=str(item.get("why", "")),
                    )
                )
        return verdicts, "", "", extra_json_characters

    # ---- 蒸馏（跨局摘要）----

    def summarize(
        self,
        *,
        prompt: str,
        goal: str,
        history: Sequence[str],
        success: bool,
        steps: int,
        max_steps: int,
        images: Sequence[str] = (),
        grounding_texts: Sequence[str],
        termination: str,
    ) -> SummarizeResult:
        """一次蒸馏尝试：问一次模型、解析摘要。**不重试**——重试是调用方的循环。

        **六块素材：`goal` / `history` / `success` / `steps` / `max_steps` /
        `prompt`**（见 `BrainPort.summarize`）。本方法**全部收下、全部不读**：
        素材已由调用方过滤并渲进 `prompt`，签名立的是约定——"蒸馏必须有这几块"。

        **`history` 里的记录含决策者的论据**（蒸馏要总结"为什么这么做"，
        跟 `verify()` 相反）——这个差异由调用方在渲染时决定，
        本方法只认成品文本。

        前置条件：`history` 只装已过滤的可信记录，至少一条（归调用方保证）。

        后置条件：成功时 `summary` 非 `None`，`calls` 恰好一条。
        失败：模型调不通、输出解析不出，都抛 `SummarizeAttemptFailed`
        （附这次的账）——"这次没蒸出东西"由调用方的重试预算决定怎么收场。
        """
        assert self._summary_llm is not None, (
            "summarize() 需要一个 verify provider——这次装配没给它（按需装配）"
        )
        # 步骤 1：调模型。
        t0 = time.time()
        try:
            answer = self._ask(self._summary_llm, prompt, images)
            t1 = time.time()
        except Exception as exc:  # noqa: BLE001  调不通也是"这一次失败"
            call = ModelCall(
                payload={
                    **self._identity(self._summary_llm),
                    "ok": "false",
                    "prompt": prompt,
                    "images": list(images),
                    "started_at": t0,
                    "ended_at": time.time(),
                },
                error_kind=type(exc).__name__,
                error=f"{exc}",
            )
            raise SummarizeAttemptFailed(call) from exc

        # 步骤 2：解析摘要。
        summary: EpisodeSummary | None = None
        extra_json_characters = 0
        extra_fields: list[str] = []
        parse_error = ""
        try:
            summary, extra_json_characters, extra_fields = self._parse_summary(answer.text)
        except ParseFailure as exc:
            parse_error = exc.reason
            extra_json_characters = _json_extra_characters(answer.text)
            extra_fields = _summary_extra_fields(answer.text)

        call = ModelCall(
            payload={
                **self._identity(self._summary_llm),
                **_answer_payload(answer, extra_json_characters=extra_json_characters),
                **({"warn_summary_extra_fields": ",".join(extra_fields)} if extra_fields else {}),
                "raw": answer.text,
                "ok": str(summary is not None).lower(),
                "prompt": prompt,
                "images": list(images),
                "started_at": t0,
                "ended_at": t1,
            },
            error_kind="" if summary is not None else "ParseFailure",
            error=parse_error,
        )
        if summary is None:
            raise SummarizeAttemptFailed(call)

        return SummarizeResult(summary=summary, calls=[call])

    def summarize_run(
        self,
        *,
        prompt: str,
        goal: str,
        history: Sequence[str],
        success: bool,
        steps: int,
        max_steps: int,
        images: Sequence[str] = (),
        grounding_texts: Sequence[str],
        termination: str,
    ) -> SummarizeRunResult:
        """问一次现有蒸馏 provider，交回 run 方言；失败沿用 SummarizeAttemptFailed。

        前置条件：history 至少一条；调用方负责素材渲染。
        后置条件：RunSummary 非空，calls 为本次调用的整条账。
        """
        assert history, "summarize_run() needs episode history"
        result = self.summarize(
            prompt=prompt,
            goal=goal,
            history=history,
            success=success,
            steps=steps,
            max_steps=max_steps,
            images=images,
            grounding_texts=grounding_texts,
            termination=termination,
        )
        return SummarizeRunResult(
            summary=RunSummary.model_validate(result.summary.model_dump()), calls=result.calls
        )

    @staticmethod
    def _valid_summary_index(index: object) -> bool:
        """校验索引字段的存在类型，不限制其语义内容。"""
        if not isinstance(index, dict):
            return False
        if "keys" in index and (
            not isinstance(index["keys"], list)
            or not all(isinstance(key, str) for key in index["keys"])
        ):
            return False
        if "evidence" in index and (
            not isinstance(index["evidence"], list)
            or not all(isinstance(item, str) for item in index["evidence"])
        ):
            return False
        return not ("headline" in index and not isinstance(index["headline"], str))

    @staticmethod
    def _parse_summary(text: str) -> tuple[EpisodeSummary, int, list[str]]:
        """严格解析摘要对象，并返回值外字符数与被忽略的协议外字段。"""
        try:
            raw, extra_json_characters = _load_json(text)
        except json.JSONDecodeError as exc:
            raise ParseFailure(text, f"不是合法 JSON：{exc}") from exc
        if not isinstance(raw, dict):
            raise ParseFailure(text, "顶层不是对象")

        for field in _SUMMARY_FIELDS:
            if field not in raw:
                raise ParseFailure(text, f"缺少字段：{field}")

        string_fields = ("summary", "reason", "quality_rationale", "markdown")
        list_fields = (
            "reusable_patterns",
            "critical_decisions",
            "failure_points",
            "applicable_scenes",
            "tags",
        )
        for field in string_fields:
            if not isinstance(raw[field], str):
                raise ParseFailure(text, f"字段类型错误：{field} 应为 字符串")
        for field in list_fields:
            if not isinstance(raw[field], list) or not all(
                isinstance(item, str) for item in raw[field]
            ):
                raise ParseFailure(text, f"字段类型错误：{field} 应为 字符串数组")
        quality_score = raw["quality_score"]
        if isinstance(quality_score, bool) or not isinstance(quality_score, (int, float)):
            raise ParseFailure(text, "字段类型错误：quality_score 应为 数值")
        if not isinstance(raw["index"], dict):
            raise ParseFailure(text, "字段类型错误：index 应为 对象")
        if not Brain._valid_summary_index(raw["index"]):
            raise ParseFailure(text, "index 不合规")

        extra_fields = sorted(set(raw) - set(_SUMMARY_FIELDS))
        summary_data = {field: raw[field] for field in _SUMMARY_FIELDS}
        try:
            summary = EpisodeSummary.model_validate(summary_data)
        except ValidationError as exc:
            first_error = exc.errors()[0]
            raise ParseFailure(text, f"EpisodeSummary 校验失败：{first_error}") from exc
        return summary, extra_json_characters, extra_fields

    # ---- 世界知识抽取 ----

    # ---- 内部 ----

    @staticmethod
    def _parse_plan(text: str) -> tuple[RunPlan, list[str], int]:
        """解析规划提案并返回固定单位注入记录；失败抛 `ParseFailure`。

        先剥 ```json 围栏（模型最常见的格式偏差，`choose`/`_parse` 同样
        处理）——不剥的话 `json.loads` 会在第一个反引号处报"char 0"，误导成
        空输出。
        """
        stripped = _strip_json_fence(text)
        try:
            raw, extra_json_characters = _load_json(stripped)
        except json.JSONDecodeError as exc:
            raise ParseFailure(text, f"not valid json ({exc.msg})") from exc
        if not isinstance(raw, dict):
            raise ParseFailure(text, "top level is not an object")
        raw, normalizations = normalize_budget_amounts(raw, "tasks")
        try:
            return RunPlan.model_validate(raw), normalizations, extra_json_characters
        except ValidationError as exc:
            raise ParseFailure(text, f"RunPlan 字段不合法：{exc.errors()[:1]}") from exc

    def select_expansion(
        self,
        *,
        prompt: str = "",
        purpose: str,
        situation: str,
        catalog: Sequence[CatalogEntry],
        expanded: Sequence[str],
        rounds_left: int,
        max_ids: int = 2,
    ) -> ExpansionChoice | SelectExpansionResult:
        assert purpose
        assert rounds_left >= 0
        expanded_ids = set(expanded)
        available = {entry.id for entry in catalog} - expanded_ids
        assert self._retrieve_llm is not None, "retrieve provider is required for expansion"
        assert prompt
        assert max_ids > 0
        started_at = time.time()
        try:
            answer = self._ask(self._retrieve_llm, prompt, [])
            ended_at = time.time()
        except Exception as exc:  # noqa: BLE001  provider failures enter the common retry family
            call = ModelCall(
                payload={
                    **self._identity(self._retrieve_llm),
                    "ok": "false",
                    "prompt": prompt,
                    "started_at": started_at,
                    "ended_at": time.time(),
                },
                error_kind=type(exc).__name__,
                error=str(exc),
            )
            raise PlanAttemptFailed(call, source="select_expansion") from exc

        raw = answer.text
        choice: ExpansionChoice | None = None
        error_kind = error = ""
        extra_json_characters = 0
        try:
            parsed, extra_json_characters = _load_json(raw)
            if not isinstance(parsed, dict) or set(parsed) != {"expand", "reason"}:
                raise ValueError("response must contain exactly expand and reason")
            if not isinstance(parsed["expand"], list) or not all(
                isinstance(item, str) for item in parsed["expand"]
            ):
                raise ValueError("expand must be a list of ids")
            if not isinstance(parsed["reason"], str):
                raise ValueError("reason must be a string")
            choice = ExpansionChoice.model_validate(parsed)
            if len(choice.expand) > max_ids:
                raise ValueError("selection exceeds max_ids")
            if len(choice.expand) != len(set(choice.expand)):
                raise ValueError("selection contains duplicate ids")
            if not set(choice.expand) <= available:
                raise ValueError("selection contains an unavailable id")
        except (json.JSONDecodeError, TypeError, ValueError, ValidationError) as exc:
            choice = None
            error_kind, error = ParseFailure.__name__, str(exc)
            extra_json_characters = _json_extra_characters(raw)

        call = ModelCall(
            payload={
                **self._identity(self._retrieve_llm),
                **_answer_payload(answer, extra_json_characters=extra_json_characters),
                "ok": str(choice is not None).lower(),
                "raw": raw,
                "prompt": prompt,
                "started_at": started_at,
                "ended_at": ended_at,
            },
            error_kind=error_kind,
            error=error,
        )
        if choice is None:
            raise PlanAttemptFailed(call, source="select_expansion")
        return SelectExpansionResult(choice=choice, calls=[call])

    def _parse(
        self,
        text: str,
        keys: Sequence[str],
        scripts: Sequence[ScriptSignature] = (),
    ) -> Action:
        """把 LLM 输出解析成 `Action`，不合法就抛 `ParseFailure` / `IllegalAction`。"""
        action, _extra_json_characters = self._parse_action(text, keys, scripts)
        return action

    def _parse_action(
        self,
        text: str,
        keys: Sequence[str],
        scripts: Sequence[ScriptSignature] = (),
    ) -> tuple[Action, int]:
        """解析动作并返回 JSON 值外的非空白字符数。

        按键写 `{"action": "up"}`；脚本可用 `args` 对象或顶层参数。只校验动作名与参数形状。
        """
        # 步骤 1：剥 ```json 围栏。
        stripped = _strip_json_fence(text)

        try:
            raw, extra_json_characters = _load_json(stripped)
        except json.JSONDecodeError as exc:
            raise ParseFailure(text, f"not valid json ({exc.msg})") from exc

        if not isinstance(raw, dict):
            raise ParseFailure(text, "top level is not an object")

        # 步骤 2：取动作名，按键直接成段。
        name = raw.get("action")
        if not isinstance(name, str) or not name.strip():
            raise ParseFailure(text, "'action' must be a non-empty string")
        name = name.strip()
        if name in keys:
            return Action(sequence=[ActionSegment(name=name, times=1)]), extra_json_characters

        # 步骤 3：脚本名则按签名收参数。
        signature = next((m for m in scripts if m.name == name), None)
        if signature is not None:
            call = ScriptCall(name=name, args=_collect_args(text, name, signature, raw))
            return Action(script=call), extra_json_characters
        raise IllegalAction(name, [*keys, *(m.name for m in scripts)])


def _collect_args(
    text: str, name: str, signature: ScriptSignature, raw: dict[str, object]
) -> dict[str, str | int]:
    """按签名从模型输出里收参数：缺必填报错、类型不对报错、签名之外的字段忽略。

    参数取自 `raw["args"]`（对象）；没有这个对象时取顶层同名字段。
    """
    nested = raw.get("args")
    source = nested if isinstance(nested, dict) else raw
    args: dict[str, str | int] = {}
    for param in signature.params:
        value = source.get(param.name)
        if value is None:
            if param.required:
                raise ParseFailure(text, f"script {name!r} missing argument {param.name!r}")
            continue
        args[param.name] = _script_arg(text, name, param, value)
    return args


def _script_arg(text: str, script: str, param: ScriptArg, value: object) -> str | int:
    """按参数类型收一个值：`int` 收整数或纯数字串，`str` 收非空字符串；不合就抛 `ParseFailure`。"""
    if param.type == "int":
        if isinstance(value, int) and not isinstance(value, bool):
            return value
        if isinstance(value, str) and value.strip().isdigit():
            return int(value.strip())
        raise ParseFailure(text, f"script {script!r} argument {param.name!r} must be an integer")
    if isinstance(value, str) and value.strip():
        return value.strip()
    raise ParseFailure(
        text, f"script {script!r} argument {param.name!r} must be a non-empty string"
    )

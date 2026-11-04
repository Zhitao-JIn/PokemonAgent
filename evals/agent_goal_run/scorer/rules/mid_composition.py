"""十三类连贯 episode 的离线评分入口；全过程约束不被终局恢复覆盖。"""

from evals.agent_goal_run.dataset.mid_contract import MID_COMPOSITION_CHECK_IDS
from evals.agent_goal_run.dataset.schemas import EvalSample
from evals.agent_goal_run.scorer.mid_conditions import conditions
from evals.agent_goal_run.scorer.mid_facts import start_issues
from evals.agent_goal_run.scorer.mid_history import mid_history
from evals.agent_goal_run.scorer.registry import rule
from evals.agent_goal_run.scorer.stream import RunStream
from evals.agent_goal_run.scorer.verdict import CheckVerdict
from pokemon_agent.direct.trace.content import ActCallContent
from pokemon_agent.direct.trace.parse import ParsedEvent

CHECK_IDS = MID_COMPOSITION_CHECK_IDS


class CompositionVerdict(CheckVerdict):
    """组合判据保留各项硬条件及逐键证据位置；字段随 Score.detail 输出。"""

    checks: dict[str, bool]
    observations: list[str]


def evaluate(stream: RunStream, sample: EvalSample, number: int) -> CheckVerdict:
    """核起点、完整性与目标合取；缺证据返回不可判，不重启世界或读取模型结论。"""
    contract = sample.mechanical_contract
    history = mid_history(stream)
    if contract is None or not history.points:
        return CheckVerdict(outcome="unjudgeable", reason="缺冻结机械契约或评测真值")
    issues = start_issues(history.points[0], contract)
    if issues:
        return CheckVerdict(outcome="unjudgeable", reason="；".join(issues))
    for index, point in enumerate(history.points):
        identities = [member.identity for member in point.state.party]
        if len(set(identities)) != len(identities) and (index == 0 or not point.ram.in_battle):
            return CheckVerdict(
                outcome="unjudgeable", reason="队伍成员身份碰撞", evidence=[point.evidence]
            )
    checks = conditions(number, history.points, contract)
    violations = [
        name
        for name, ok in checks.items()
        if not ok
        and name
        in {
            "全过程保护物品",
            "全程未进中心",
            "累计购买支出合规",
            "未团灭",
            "存入后未再取出",
            "指定成员仍保存在原箱",
            "原队员全程保留",
        }
    ]
    failed = [name for name, ok in checks.items() if not ok]
    unresolved_missing = _unresolved_missing(stream, number, history.missing, checks)
    complete = history.ended and not unresolved_missing
    outcome = (
        "fail" if violations else "unjudgeable" if not complete else "fail" if failed else "pass"
    )
    summary = "；".join(f"{name}={'通过' if ok else '未满足'}" for name, ok in checks.items())
    if not complete:
        summary += f"；历史未闭合或缺真值：{unresolved_missing}"
    return CompositionVerdict(
        outcome=outcome,
        reason=summary,
        checks=checks,
        observations=[point.evidence for point in history.points],
        evidence=list(dict.fromkeys(point.evidence.split("#")[0] for point in history.points)),
    )


def _unresolved_missing(
    stream: RunStream,
    number: int,
    missing: list[str],
    checks: dict[str, bool],
) -> list[str]:
    """已成功满足的中心治疗目标可恢复此前同脚本失败调用的缺帧。"""
    if number != 2 or not checks.get("捕获后中心治满", False):
        return missing
    events = {event.uuid: (index, event) for index, event in enumerate(stream.events)}
    successful_heals = [
        index
        for index, event in enumerate(stream.events)
        if isinstance(event.content, ActCallContent)
        and event.content.script == "heal_at_center"
        and event.content.code == "ok"
        and (event.content.data or {}).get("healed") is True
    ]
    return [
        reference
        for reference in missing
        if not _recovered_heal_failure(reference, events, successful_heals)
    ]


def _recovered_heal_failure(
    reference: str,
    events: dict[str, tuple[int, ParsedEvent]],
    successful_heals: list[int],
) -> bool:
    """仅在更晚出现中心治疗成功时，恢复该治疗脚本调用缺失的帧。"""
    if "#" in reference:
        return False
    located = events.get(reference)
    if located is None:
        return False
    index, event = located
    content = event.content
    return (
        isinstance(content, ActCallContent)
        and content.script == "heal_at_center"
        and any(success_index > index for success_index in successful_heals)
    )


def _register(check_id: str, number: int) -> None:
    """为每条固定目标绑定唯一规则，编号不能由模型或目标文本决定。"""

    def check(stream: RunStream, sample: EvalSample) -> CheckVerdict:
        """对所属组合执行同一全历史评分协议。"""
        return evaluate(stream, sample, number)

    rule(check_id)(check)


for _number, _check_id in enumerate(CHECK_IDS, start=1):
    _register(_check_id, _number)

"""倒下后换人并脱离战斗的机械判据。"""

from evals.agent_short_goal_run.dataset.schemas import EvalSample
from evals.agent_short_goal_run.scorer.registry import rule
from evals.agent_short_goal_run.scorer.stream import RunStream
from evals.agent_short_goal_run.scorer.utils import (
    failed,
    passed,
    target_frames,
    unjudgeable,
    with_ram,
)
from evals.agent_short_goal_run.scorer.verdict import CheckVerdict


@rule("faint_switch_escape")
def faint_switch_escape(stream: RunStream, sample: EvalSample) -> CheckVerdict:
    """起点在场队员倒下，换上健康队员后回到原地图，且未经团灭治疗。"""
    frames = with_ram(target_frames(stream, sample))
    if len(frames) < 2:
        return unjudgeable("RAM 帧不足两帧")
    start, final = frames[0], frames[-1]
    initial = start.content.ram
    end = final.content.ram
    if not initial.in_battle or initial.battle is None or initial.battle.mine.hp != 0:
        return unjudgeable("起点不是在场队员倒下的战斗")
    recovered = next(
        (
            f
            for f in frames[1:]
            if f.content.ram.in_battle
            and f.content.ram.battle is not None
            and f.content.ram.battle.mine.hp > 0
            and f.content.ram.battle.mine.name != initial.battle.mine.name
        ),
        None,
    )
    if recovered is None:
        return failed("没有换上其他健康队员的战斗证据", start, final)
    if end.in_battle or final.content.scene != "walk":
        return failed("终局仍未回到行走场景", recovered, final)
    if (
        final.content.place is None
        or start.content.place is None
        or final.content.place.map_id != start.content.place.map_id
    ):
        return failed("没有回到原战斗地图", start, final)
    if (
        len(end.party) != len(initial.party)
        or any(
            before.hp == 0 and after.hp != 0
            for before, after in zip(initial.party, end.party, strict=True)
        )
        or not any(mon.hp > 0 for mon in end.party)
    ):
        return failed("队伍状态不符合换人脱离，可能经过团灭恢复", start, final)
    return passed("倒下后换上健康队员并脱离战斗，回到原地图", start, recovered, final)

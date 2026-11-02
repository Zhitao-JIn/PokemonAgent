"""Mechanical checks for frozen tasks that require one or two successful script calls."""

from __future__ import annotations

from collections.abc import Callable

from evals.agent_goal_run.dataset.schemas import EvalSample
from evals.agent_goal_run.scorer.registry import rule
from evals.agent_goal_run.scorer.stream import RunStream
from evals.agent_goal_run.scorer.utils import target_episodes, target_frames, unjudgeable
from evals.agent_goal_run.scorer.verdict import CheckVerdict

_SCRIPT_SEQUENCES: dict[str, tuple[str, ...]] = {
    "script_circle_walk": ("circle_walk",),
    "script_interact_facing": ("interact_facing",),
    "script_exit_map": ("exit_map",),
    "script_open_menu_to": ("open_menu_to",),
    "script_buy_item": ("buy_item",),
    "script_sell_item_and_quit": ("sell_item", "shop_quit"),
    "script_naming_enter_name": ("naming_enter_name",),
    "script_switch_send_out": ("switch_send_out",),
    "script_bag_use": ("bag_use",),
    "script_bag_toss_and_close": ("bag_toss", "bag_close"),
    "script_party_switch_and_close": ("party_switch", "party_close"),
    "script_party_stats": ("party_stats",),
    "script_pc_withdraw_item_and_log_off": ("pc_withdraw_item", "pc_log_off"),
    "script_pc_deposit_item_and_log_off": ("pc_deposit_item", "pc_log_off"),
    "script_pc_toss_item_and_log_off": ("pc_toss_item", "pc_log_off"),
    "script_pc_withdraw_pokemon_and_log_off": ("pc_withdraw_pokemon", "pc_log_off"),
    "script_pc_deposit_pokemon_and_log_off": ("pc_deposit_pokemon", "pc_log_off"),
    "script_pc_change_box_and_log_off": ("pc_change_box", "pc_log_off"),
    "script_learn_forget": ("learn_forget",),
    "script_learn_skip": ("learn_skip",),
}


def _script_sequence_check(
    expected: tuple[str, ...],
) -> Callable[[RunStream, EvalSample], CheckVerdict]:
    """Build an ordered script-result check for one frozen sample contract."""

    def check(stream: RunStream, sample: EvalSample) -> CheckVerdict:
        """Require each named script to return `ok=true, code=ok` in task history."""
        episodes = target_episodes(stream, sample)
        if not episodes:
            return unjudgeable("没有目标局")
        calls = stream.in_episodes(episodes, "act_call")
        successful = [
            event
            for event in calls
            if getattr(event.content, "script", None) is not None
            and event.content.ok == "true"
            and event.content.code == "ok"
        ]
        evidence: list[str] = []
        cursor = 0
        for event in successful:
            if event.content.script == expected[cursor]:
                evidence.append(event.uuid)
                cursor += 1
                if cursor == len(expected):
                    if sample.check_id == "script_exit_map":
                        frames = target_frames(stream, sample)
                        if len(frames) < 2:
                            return unjudgeable("exit_map 成功后缺少起终帧")
                        first = frames[0].content.facts.map_id
                        final = frames[-1].content.facts.map_id
                        if first == final:
                            return CheckVerdict(
                                outcome="fail",
                                evidence=evidence,
                                reason="exit_map 返回成功，但地图编号未改变",
                            )
                        evidence.extend([frames[0].uuid, frames[-1].uuid])
                        return CheckVerdict(
                            outcome="pass",
                            evidence=evidence,
                            reason=f"exit_map 成功并换图：{first} → {final}",
                        )
                    return CheckVerdict(
                        outcome="pass",
                        evidence=evidence,
                        reason="所需脚本均以 ok=true、code=ok 结束",
                    )
        missing = expected[cursor]
        return CheckVerdict(
            outcome="fail",
            evidence=evidence,
            reason=f"缺少成功的脚本调用 {missing}",
        )

    return check


for _check_id, _scripts in _SCRIPT_SEQUENCES.items():
    rule(_check_id)(_script_sequence_check(_scripts))


__all__ = []

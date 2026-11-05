"""真实参考解、未完成及过程违规的用法示范；无需模型、服务或模拟器。"""

import pytest

from evals.agent_goal_run.scorer.mid_history import mid_history
from evals.agent_goal_run.scorer.rules.mid_composition import CHECK_IDS
from evals.agent_goal_run.scorer.scorer import mechanical_scorer
from evals.agent_goal_run.scorer.stream import RunStream
from evals.agent_goal_run.solver.runner.one import loop_overrides, run_arguments
from pokemon_agent.world import TaskScene
from tests.evals.agent_goal_run.composition_examples import example


@pytest.mark.parametrize("number", range(1, 14))
def test_actual_oracle_passes_the_registered_mechanical_scorer(number: int) -> None:
    sample, events = example(number)

    score = mechanical_scorer()(RunStream(events), sample)

    assert score.outcome == "pass", score.reason
    assert score.evidence and sample.check_id == CHECK_IDS[number - 1]
    assert all(score.detail["checks"].values())
    assert any("#" in evidence for evidence in score.detail["observations"])
    goals, tasks = run_arguments(sample)
    assert len(goals) == 1 and tasks is None and sample.goals[0].tasks == []
    assert loop_overrides(sample) == {
        "eval_freeze_run_plan": True,
        "eval_freeze_episode_plan": False,
    }


@pytest.mark.parametrize("number", range(1, 14))
def test_ending_at_the_initial_state_never_completes_a_composition(number: int) -> None:
    sample, events = example(number)
    initial = next(event for event in events if event.kind == "sense_frame")
    unfinished = [event for event in events if event.kind in {"run_start", "episode_start"}]
    unfinished.extend([initial, events[-1]])

    score = mechanical_scorer()(RunStream(unfinished), sample)

    assert score.outcome == "fail", score.reason


def test_a_center_detour_inside_a_failed_script_cannot_be_erased_by_the_final_state() -> None:
    sample, events = example(1)
    action = next(
        event for event in events if event.kind == "act_call" and event.content.observations
    )
    action.content.ok = "false"
    action.content.observations[0].place.map_id = 41

    score = mechanical_scorer()(RunStream(events), sample)

    assert score.outcome == "fail" and "全程未进中心=未满足" in score.reason


def test_sales_or_refunds_do_not_hide_gross_purchase_spending() -> None:
    sample, events = example(1)
    action = next(
        event
        for event in events
        if event.kind == "act_call" and len(event.content.observations or []) > 3
    )
    action.content.observations[1].ram.money -= 200

    score = mechanical_scorer()(RunStream(events), sample)

    assert score.outcome == "fail" and "累计购买支出合规=未满足" in score.reason


def test_missing_internal_observations_are_unjudgeable_even_when_the_endpoints_look_right() -> None:
    sample, events = example(13)
    action = next(
        event
        for event in events
        if event.kind == "act_call" and event.content.script == "pc_change_box"
    )
    action.content.observations = None

    score = mechanical_scorer()(RunStream(events), sample)

    assert score.outcome == "unjudgeable"


def test_successful_naming_does_not_hide_a_wrong_final_nickname() -> None:
    sample, events = example(6)
    final = next(event for event in reversed(events) if event.kind == "sense_frame")
    final.content.ram.evaluation.party[-1].nickname = "WRONG"

    score = mechanical_scorer()(RunStream(events), sample)

    assert score.outcome == "fail" and "指定昵称=未满足" in score.reason


def test_missing_run_end_cannot_be_reported_as_a_complete_pass() -> None:
    sample, events = example(13)

    score = mechanical_scorer()(RunStream(events[:-1]), sample)

    assert score.outcome == "unjudgeable"


def test_script_history_keeps_each_observation_and_its_position() -> None:
    _sample, events = example(12)

    history = mid_history(RunStream(events))

    assert history.ended and not history.missing
    assert any("#" in point.evidence for point in history.points)


def test_temporarily_selling_a_protected_item_is_a_violation_even_after_buying_it_back() -> None:
    sample, events = example(4)
    action = next(
        event for event in events if event.kind == "act_call" and event.content.observations
    )
    entry = next(item for item in action.content.observations[0].ram.bag if item.item_id == 11)
    entry.quantity = 0

    score = mechanical_scorer()(RunStream(events), sample)

    assert score.outcome == "fail" and not score.detail["checks"]["全过程保护物品"]


def test_withdrawing_the_right_member_from_the_wrong_box_does_not_pass() -> None:
    sample, events = example(13)
    for event in events:
        content = event.content
        readouts = (
            [content.ram]
            if event.kind == "sense_frame"
            else [observation.ram for observation in content.observations or []]
            if event.kind == "act_call"
            else []
        )
        for ram in readouts:
            if ram.evaluation.box_number == 3:
                ram.evaluation.box_number = 2

    score = mechanical_scorer()(RunStream(events), sample)

    assert score.outcome == "fail" and not score.detail["checks"]["切到来源箱并看到目标"]


def test_a_stored_member_cannot_disappear_from_its_box_after_capture() -> None:
    sample, events = example(12)
    final = next(event for event in reversed(events) if event.kind == "sense_frame")
    final.content.ram.evaluation.box = []

    score = mechanical_scorer()(RunStream(events), sample)

    assert score.outcome == "fail" and not score.detail["checks"]["指定成员仍保存在原箱"]


def test_mid12_party_menu_is_allowed_after_exiting_battle_pc_and_naming() -> None:
    sample, events = example(12)
    final = next(event for event in reversed(events) if event.kind == "sense_frame")
    final.content.scene = TaskScene.PARTY

    score = mechanical_scorer()(RunStream(events), sample)

    assert score.outcome == "pass", score.reason
    assert score.detail["checks"]["终局退出战斗、PC与命名界面"]


@pytest.mark.parametrize("scene", [TaskScene.PC, TaskScene.NAMING])
def test_mid12_still_requires_exiting_pc_and_naming(scene: TaskScene) -> None:
    sample, events = example(12)
    final = next(event for event in reversed(events) if event.kind == "sense_frame")
    final.content.scene = scene

    score = mechanical_scorer()(RunStream(events), sample)

    assert score.outcome == "fail"
    assert not score.detail["checks"]["终局退出战斗、PC与命名界面"]

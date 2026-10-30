from __future__ import annotations

import pytest

from evals.agent_short_goal_run.dataset.build.preconditions import validate_parcel_start
from evals.agent_short_goal_run.dataset.schemas import EvalSample
from evals.agent_short_goal_run.oracle.long_parcel import MILESTONE_NAMES
from evals.agent_short_goal_run.oracle.runner import OracleMilestone, OracleResult
from evals.agent_short_goal_run.scorer.rules.long import parcel_delivered
from evals.agent_short_goal_run.scorer.stream import Frame, RunStream
from evals.dataset.errors import DatasetError
from pokemon_agent.direct.trace import ParsedEvent
from pokemon_agent.direct.trace.content import EpisodeStartContent, EventMeta, SenseFrameContent
from pokemon_agent.world import Facts, FrameObservation, PlaceInWorld, RamReadout, TaskScene
from pokemon_agent.world.interface import BagItem, DecodedText, MenuVars, PartyMon


def _sample() -> EvalSample:
    return EvalSample(
        sample_id="parcel_sample",
        dataset_version="test",
        category="long",
        start={"kind": "state", "source_state": "unused", "source_sha256": "0" * 64},
        goal="deliver",
        success_criteria="parcel delivered",
        behavior="accept the parcel and deliver it to Oak",
        max_steps=200,
        check_id="parcel_delivered",
        rubric=[],
        red_lines=[],
        k_metric="pass_at_k",
        split="test",
    )


def _frame(
    index: int,
    map_id: int = 42,
    bag: tuple[tuple[int, int], ...] = (),
    dialog: str = "",
    *,
    has_ram: bool = True,
) -> Frame:
    ram = (
        RamReadout(
            in_battle=False,
            covered=True,
            text_source="decode",
            menu=MenuVars(current_item=0, max_item=0, top_x=0),
            money=3000,
            bag=[BagItem(item_id=item, quantity=quantity) for item, quantity in bag],
            party=[PartyMon(species=153, level=5, hp=20, max_hp=20, status="ok")],
            decoded=DecodedText(dialog_text=dialog, options=[], cursor=""),
        )
        if has_ram
        else None
    )
    content = SenseFrameContent(
        facts=Facts(map_id=map_id),
        done=False,
        place=PlaceInWorld(map_id=map_id, x=5, y=3),
        scene=TaskScene.WALK,
        ram=ram,
    )
    return Frame(
        uuid=f"frame-{index}", episode_id="episode", task_id="task", step=index, content=content
    )


def _stream(*frames: Frame) -> RunStream:
    start = EpisodeStartContent(
        episode_goal_id="parcel_sample", goal="g", success_criteria="c", max_steps=200
    )
    meta = EventMeta(
        run_id="r", branch="main", source="test", episode_id="episode", task_id="task", step=0
    )
    events = [
        ParsedEvent(
            uuid="start",
            kind="episode_start",
            type="lifecycle",
            started_at=0,
            ended_at=0,
            meta=meta,
            content=start,
        )
    ]
    for frame in frames:
        frame_meta = meta.model_copy(update={"step": frame.step})
        events.append(
            ParsedEvent(
                uuid=frame.uuid,
                kind="sense_frame",
                type="view",
                started_at=float(frame.step),
                ended_at=float(frame.step),
                meta=frame_meta,
                content=frame.content,
            )
        )
    return RunStream(events)


def test_parcel_delivery_requires_acceptance_text_and_later_removal() -> None:
    frames = [
        _frame(0),
        _frame(1, bag=((70, 1),)),
        _frame(2, map_id=40, bag=((70, 1),)),
        _frame(3, map_id=40, bag=((70, 1),), dialog="RED delivered OAK's PARCEL."),
        _frame(4, map_id=40),
    ]

    verdict = parcel_delivered(_stream(*frames), _sample())

    assert verdict.outcome == "pass"
    assert "accepted_parcel=1" in verdict.reason
    assert "delivery_text=3" in verdict.reason
    assert "parcel_removed=4" in verdict.reason


@pytest.mark.parametrize(
    ("frames", "expected"),
    [
        ([_frame(0), _frame(1)], "从未出现"),
        ([_frame(0), _frame(1, bag=((70, 1),))], "从未到过地图 40"),
        ([_frame(0), _frame(1, bag=((70, 1),)), _frame(2, map_id=40)], "没有交付文字"),
        (
            [
                _frame(0),
                _frame(1, bag=((70, 1),)),
                _frame(2, map_id=40, dialog="RED delivered OAK's PARCEL.", bag=((70, 1),)),
                _frame(3, map_id=40, bag=((70, 1),)),
            ],
            "包裹仍在背包",
        ),
    ],
)
def test_parcel_delivery_failure_categories(frames: list[Frame], expected: str) -> None:
    verdict = parcel_delivered(_stream(*frames), _sample())

    assert verdict.outcome == "fail"
    assert expected in verdict.reason


def test_delivery_text_before_acceptance_does_not_pass() -> None:
    verdict = parcel_delivered(
        _stream(
            _frame(0, map_id=42, dialog="RED delivered OAK's PARCEL."),
            _frame(1, bag=((70, 1),)),
            _frame(2, map_id=40),
            _frame(3, map_id=40),
        ),
        _sample(),
    )

    assert verdict.outcome != "pass"


def test_delivery_text_outside_lab_does_not_count() -> None:
    verdict = parcel_delivered(
        _stream(
            _frame(0),
            _frame(1, bag=((70, 1),)),
            _frame(2, map_id=12, dialog="RED delivered OAK's PARCEL."),
            _frame(3, map_id=40),
        ),
        _sample(),
    )

    assert verdict.outcome == "fail"
    assert "没有交付文字" in verdict.reason


@pytest.mark.parametrize(
    "frames",
    [
        [_frame(0, has_ram=False)],
        [_frame(0, map_id=1)],
        [_frame(0, bag=((70, 1),))],
    ],
)
def test_parcel_start_precondition_is_unjudgeable_shape(frames: list[Frame]) -> None:
    verdict = parcel_delivered(_stream(*frames), _sample())

    assert verdict.outcome == "unjudgeable"


def test_parcel_oracle_result_has_frozen_milestone_order() -> None:
    milestones = tuple(
        OracleMilestone(name=name, steps=index, map_id=40, x=5, y=3, party=("BULBASAUR",))
        for index, name in enumerate(MILESTONE_NAMES)
    )

    result = OracleResult(
        name="long_parcel",
        decision_steps=164,
        script_calls=16,
        internal_keys=148,
        simulated_frames=1000,
        map_changes=(1, 12, 0, 40),
        milestones=milestones,
        encounters=(),
        final={"map_id": 40},
    )

    assert result.name == "long_parcel"
    assert tuple(item.name for item in result.milestones) == MILESTONE_NAMES


def test_validate_parcel_start_accepts_only_complete_prompt_state() -> None:
    ram = _frame(0, dialog="Will you take it to him?").content.ram
    observation = FrameObservation(
        facts=Facts(overlay=Facts.Overlay.NONE),
        step=0,
        scene=TaskScene.SHOP,
        place=PlaceInWorld(map_id=42, x=5, y=3),
    )

    validate_parcel_start(_sample(), ram, observation, event_flags=0)


@pytest.mark.parametrize(
    ("map_id", "bag", "party_count", "money", "event_flags", "dialog", "scene"),
    [
        (1, (), 1, 3000, 0, "Will you take it to him?", TaskScene.SHOP),
        (42, ((70, 1),), 1, 3000, 0, "Will you take it to him?", TaskScene.SHOP),
        (42, (), 2, 3000, 0, "Will you take it to him?", TaskScene.SHOP),
        (42, (), 1, 2000, 0, "Will you take it to him?", TaskScene.SHOP),
        (42, (), 1, 3000, 2, "Will you take it to him?", TaskScene.SHOP),
        (42, (), 1, 3000, 0, "", TaskScene.WALK),
    ],
)
def test_validate_parcel_start_rejects_each_failed_precondition(
    map_id: int,
    bag: tuple[tuple[int, int], ...],
    party_count: int,
    money: int,
    event_flags: int,
    dialog: str,
    scene: TaskScene,
) -> None:
    original = _frame(0, map_id=map_id, bag=bag, dialog=dialog).content.ram
    assert original is not None
    ram = original.model_copy(
        update={
            "party": [PartyMon(species=153, level=5, hp=20, max_hp=20, status="ok")] * party_count,
            "money": money,
        }
    )
    observation = FrameObservation(
        facts=Facts(overlay=Facts.Overlay.NONE),
        step=0,
        scene=scene,
        place=PlaceInWorld(map_id=map_id, x=5, y=3),
    )

    with pytest.raises(DatasetError):
        validate_parcel_start(_sample(), ram, observation, event_flags=event_flags)

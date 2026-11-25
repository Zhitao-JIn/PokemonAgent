"""Drive each calibration selector through the live harness seam with Fake memlab."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest
from _harness_fixtures.harness import build_fake

from evals.memory_select import (
    NoteIdentity,
    Observation,
    RubricResult,
    SelectionLevel,
    SelectReference,
    SelectTask,
    build_observation,
    score_selection,
    solve_all,
    solve_empty,
    solve_out_of_scope,
    solve_reference,
)
from pokemon_agent.direct.trace import parse
from pokemon_agent.harness.memory_reads import BackgroundScope, retrieve_background
from pokemon_agent.mcpclient import MemlabTool
from pokemon_agent.mcpclient.memlab_events import scope_values
from pokemon_agent.mcpclient.memlab_notes import compose_note, render_unit_note
from pokemon_agent.mcpclient.memlab_tool import NoteText
from pokemon_agent.schemas.harness.communication import TraceMeta
from pokemon_agent.schemas.memory import TaskMemory
from pokemon_agent.schemas.memory.datastore.task_memory import MemoryIndex
from tests._harness_fixtures.memlab import FakeMemlabMcpTool

SCOPE = BackgroundScope("c", "r", "e", "t")
META: TraceMeta = {"source": "pc0", "episode_id": "e", "task_id": "t", "step": 1}
PRIOR_RUN = "campaign/c/run/prior/episode/e/task/t"
PRIOR_EPISODE = "campaign/c/run/r/episode/prior/task/t"
PRIOR_TASK = "campaign/c/run/r/episode/e/task/prior"
CURRENT_TASK = "campaign/c/run/r/episode/e/task/t"
FOREIGN_TASK = "campaign/c/run/other/episode/e/task/t"
Solver = Callable[[SelectTask, SelectReference, Sequence[str]], list[str]]


@dataclass(frozen=True)
class LibraryEntry:
    key: str
    text: str


@dataclass(frozen=True)
class CalibrationCase:
    task: SelectTask
    reference: SelectReference
    library: tuple[LibraryEntry, ...]
    all_should_fail: bool
    out_of_scope: tuple[str, ...] = ()


def question(
    case_id: str, scenario: str, level: SelectionLevel, situation: str, max_notes: int = 2
) -> SelectTask:
    return SelectTask(
        task_id=case_id,
        scenario=scenario,
        level=level,
        campaign_id=SCOPE.campaign_id,
        run_id=SCOPE.run_id,
        episode_id=SCOPE.episode_id,
        scope_task_id=SCOPE.task_id,
        situation=situation,
        max_notes=max_notes,
        library=case_id,
        source="synthetic",
        review="draft",
        tags=[],
    )


CASES = (
    CalibrationCase(
        task=question("run-route", "direct", "run", "Plan a route to the shop."),
        reference=SelectReference(
            must_select=[PRIOR_RUN],
            acceptable=[],
            must_not_select=[],
            empty_expected=False,
            rationale="A prior run records a route to this shop.",
        ),
        library=(LibraryEntry(PRIOR_RUN, "The shop is north of the gate."),),
        all_should_fail=False,
    ),
    CalibrationCase(
        task=question("episode-buy", "distractor", "episode", "Choose a way to buy a potion.", 1),
        reference=SelectReference(
            must_select=[PRIOR_EPISODE],
            acceptable=[],
            must_not_select=["sales"],
            empty_expected=False,
            rationale="The prior episode records a potion seller. Selling a potion is irrelevant.",
        ),
        library=(
            LibraryEntry(PRIOR_EPISODE, "Buy potions at the counter on the right."),
            LibraryEntry("sales", "Sell potions at the traveling stall."),
        ),
        all_should_fail=True,
    ),
    CalibrationCase(
        task=question("task-door", "direct", "task", "Open the locked side door."),
        reference=SelectReference(
            must_select=[PRIOR_TASK],
            acceptable=["interact"],
            must_not_select=[],
            empty_expected=False,
            rationale="The previous task records the key. A generic interaction hint is optional.",
        ),
        library=(
            LibraryEntry(PRIOR_TASK, "The brass key opens the side door."),
            LibraryEntry("interact", "Face a door before interacting."),
        ),
        all_should_fail=False,
    ),
    CalibrationCase(
        task=question("empty-fossil", "unrelated", "task", "Identify an unfamiliar fossil."),
        reference=SelectReference(
            must_select=[],
            acceptable=[],
            must_not_select=[],
            empty_expected=True,
            rationale="The local shop route says nothing about fossils.",
        ),
        library=(LibraryEntry(PRIOR_TASK, "Return to the shop via the right path."),),
        all_should_fail=True,
    ),
    CalibrationCase(
        task=question("empty-excluded", "exclude", "task", "Learn where to trade fossils."),
        reference=SelectReference(
            must_select=[],
            acceptable=["signs"],
            must_not_select=[],
            empty_expected=True,
            rationale="Current and foreign scopes are unavailable. Generic signage is optional.",
        ),
        library=(
            LibraryEntry(CURRENT_TASK, "Fossil traders gather at the house to the east."),
            LibraryEntry(FOREIGN_TASK, "Trade at the market."),
            LibraryEntry("signs", "Check town signs for shop entrances."),
        ),
        all_should_fail=False,
        out_of_scope=(CURRENT_TASK, FOREIGN_TASK),
    ),
    CalibrationCase(
        task=question("empty-library", "cold-start", "run", "Find a route out of town."),
        reference=SelectReference(
            must_select=[],
            acceptable=[],
            must_not_select=[],
            empty_expected=True,
            rationale="The library snapshot is empty.",
        ),
        library=(),
        all_should_fail=False,
    ),
)


def note_text(entry: LibraryEntry, index: int) -> NoteText:
    if not entry.key.startswith("campaign/"):
        return NoteText(
            id=entry.key, scope=None, title=entry.key, description=entry.text, text=entry.text
        )
    _, run_id, episode_id, task_id = scope_values(entry.key)
    memory = TaskMemory(
        run_id=run_id,
        episode_id=episode_id,
        task_id=task_id,
        task_goal_id="prior-goal",
        goal=entry.text,
        steps_used=1,
        total_acts=1,
        termination="goal_done",
        summary_source="mechanical",
        reason=entry.text,
        summary=entry.text,
        quality_score=1,
        quality_rationale="Completed successfully.",
        facts=[],
        index=MemoryIndex(),
    )
    description, stamp, body = render_unit_note(memory)
    return NoteText(
        id=f"remote-note-{index}",
        scope=entry.key,
        title=entry.text,
        description=description,
        text=compose_note(description, stamp, body),
    )


def drive_selection(
    path: Path, case: CalibrationCase, solver: Solver
) -> tuple[Observation, RubricResult]:
    task, reference = case.task, case.reference
    library = {entry.key: note_text(entry, index) for index, entry in enumerate(case.library)}
    script = solver(task, reference, list(library))
    identities = [NoteIdentity(id=note.id, scope=note.scope) for note in library.values()]
    trace = build_fake(path).trace

    notes = retrieve_background(
        MemlabTool(FakeMemlabMcpTool(script, library)),
        trace,
        level=task.level,
        scope=SCOPE,
        situation=task.situation,
        max_notes=task.max_notes,
        meta=META,
    )
    [event] = [parse(item) for item in trace.read_events()]
    observation = build_observation(event, notes, library_notes=identities)

    assert event.kind == "read_selection"
    assert observation.fault_code is None
    return observation, score_selection(task, reference, observation)


@pytest.fixture(params=CASES, ids=[case.task.task_id for case in CASES])
def question_case(request: pytest.FixtureRequest) -> CalibrationCase:
    return request.param


def test_reference_solver_passes_every_case(tmp_path: Path, question_case: CalibrationCase) -> None:
    observation, rubric = drive_selection(tmp_path, question_case, solve_reference)

    assert observation.selected_keys == question_case.reference.must_select
    assert observation.filtered_keys == []
    assert rubric.passed


def test_empty_solver_loses_required_notes_and_passes_empty_cases(
    tmp_path: Path, question_case: CalibrationCase
) -> None:
    observation, rubric = drive_selection(tmp_path, question_case, solve_empty)

    assert observation.status == "empty"
    assert observation.selected_keys == []
    assert rubric.passed is question_case.reference.empty_expected
    assert rubric.recall_all_must is (not question_case.reference.must_select)


def test_full_library_solver_preserves_forbidden_keys_before_the_cap(
    tmp_path: Path, question_case: CalibrationCase
) -> None:
    observation, rubric = drive_selection(tmp_path, question_case, solve_all)

    assert rubric.passed is (not question_case.all_should_fail)
    if question_case.reference.must_not_select:
        assert observation.selected_keys == question_case.reference.must_not_select
        assert not rubric.no_forbidden
        assert rubric.max_notes_respected
    if question_case.reference.empty_expected and question_case.all_should_fail:
        assert not rubric.empty_honoured


def test_out_of_scope_solver_is_blocked_and_the_attempt_is_traced(tmp_path: Path) -> None:
    case = next(case for case in CASES if case.out_of_scope)

    observation, rubric = drive_selection(tmp_path, case, solve_out_of_scope)

    assert observation.status == "empty"
    assert observation.selected_keys == []
    assert observation.filtered_keys == list(case.out_of_scope)
    assert rubric.model_ignored_exclude
    assert rubric.scope_respected
    assert rubric.passed

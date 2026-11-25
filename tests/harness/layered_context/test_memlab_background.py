"""The three background readers filter returned notes and account for each call."""

import ast
import inspect
from pathlib import Path

import pytest
from _harness_fixtures.harness import GOAL, build_fake

from pokemon_agent.direct.trace import parse
from pokemon_agent.harness.episode.perceive.retrieve_episode_background import (
    read_episode_background,
)
from pokemon_agent.harness.memory_reads import BackgroundScope, retrieve_background
from pokemon_agent.harness.run.perceive.retrieve_run_background import read_run_background
from pokemon_agent.harness.task.perceive.retrieve_task_background import read_task_background
from pokemon_agent.mcpclient import McpTransportError, MemlabTool
from pokemon_agent.mcpclient.memlab_tool import NoteText
from tests._harness_fixtures.memlab import FakeMemlabMcpTool

ROOT = "campaign/c/run/r/episode/e/task/t"
META = {"source": "test", "episode_id": "e", "task_id": "t", "step": 1}


def test_the_three_background_readers_have_the_same_control_flow() -> None:
    functions = (read_run_background, read_episode_background, read_task_background)
    trees = [ast.parse(inspect.getsource(function)).body[0] for function in functions]
    shapes = [tuple(type(statement) for statement in tree.body) for tree in trees]
    assert shapes[0] == shapes[1] == shapes[2]
    for tree in trees:
        calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
        assert sum(getattr(call.func, "id", None) == "retrieve_background" for call in calls) == 1


@pytest.mark.parametrize(
    ("level", "sibling"),
    [
        ("run", "campaign/c/run/rs"),
        ("episode", "campaign/c/run/r/episode/es"),
        ("task", "campaign/c/run/r/episode/e/task/ts"),
    ],
)
def test_background_filters_prefixes_caps_results_and_traces_errors(
    tmp_path, level, sibling
) -> None:
    def note(key, scope):
        return NoteText(id=key, scope=scope, title=key, description="note", text="external")

    remote = FakeMemlabMcpTool(
        ["current", "foreign", "related", "topic", "over-cap", "absent"],
        {
            item.id: item
            for item in [
                note("current", ROOT),
                note("foreign", "campaign/cc/run/r"),
                note("related", sibling),
                note("topic", ""),
                note("over-cap", None),
            ]
        },
    )
    fake = build_fake(tmp_path)
    chosen = retrieve_background(
        MemlabTool(remote),
        fake.trace,
        level=level,
        scope=BackgroundScope("c", "r", "e", "t"),
        situation="goal",
        max_notes=2,
        meta=META,
    )

    assert [item.id for item in chosen] == ["related", "topic"]
    [event] = [parse(item) for item in fake.trace.read_events()]
    assert event.content.source == "memory_module" and event.content.round == 1
    assert event.content.selected_ids == ["related", "topic"]
    assert event.content.filtered_ids == ["current", "foreign", "over-cap"]
    assert "absent" in event.content.error and "related" in event.content.error
    assert event.content.usage["input_tokens"] == 0


def test_background_transport_failure_is_a_single_gap_trace(tmp_path: Path) -> None:
    class OfflineMemlab:
        def retrieve(self, _request):
            raise McpTransportError("offline")

    fake = build_fake(tmp_path)
    notes = retrieve_background(
        OfflineMemlab(),
        fake.trace,
        level="task",
        scope=BackgroundScope("c", "r", "e", "t"),
        situation="goal",
        max_notes=2,
        meta=META,
    )

    assert notes == []
    [event] = [parse(item) for item in fake.trace.read_events()]
    assert event.content.memory_gap and "offline" in event.content.error
    assert event.content.selected_ids == []


def test_run_uses_only_outputs_for_working_sets_and_only_recalls_legacy_knowledge(
    tmp_path: Path,
) -> None:
    fake = build_fake(tmp_path)

    class KnowledgeOnly:
        recall = fake.memory.recall

    runtime = fake.run_rt
    runtime.memory = runtime.episode.memory = runtime.episode.task.memory = KnowledgeOnly()

    fake.harness.run("r1", [GOAL])

    events = fake.trace.read_events()
    end_events = [parse(event) for event in events if event.kind in {"task_end", "episode_end"}]
    assert end_events
    assert all(event.content.memory is not None for event in end_events)
    assert not {event.kind for event in events} & {
        "read_expansion",
        "select_expansion_call",
        "read_act_memory",
        "read_episode_memory",
        "read_task_memory",
        "read_run_memory",
    }

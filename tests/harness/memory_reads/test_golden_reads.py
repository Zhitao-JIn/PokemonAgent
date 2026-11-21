"""合成 memory capability 数据的 index/expand 金标读取。"""

from pathlib import Path

from _doubles.memory import DeterministicEmbedder, OverlapReranker
from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY

from pokemon_agent.harness.memory_reads import read_working_set
from pokemon_agent.memory.recall import MemoryCapability
from pokemon_agent.prompt import PromptGateway, RunPlanParams
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolExpandReq,
    FromHarnessToMemoryToolExpandResp,
    FromHarnessToMemoryToolIndexReq,
    FromHarnessToMemoryToolIndexResp,
    FromHarnessToMemoryToolRecallItem,
)
from pokemon_agent.schemas.memory import ActMemory, EpisodeMemory, RunMemory, TaskMemory
from tests._doubles.meilisearch_server import fake_knowledge_store


def test_empty_knowledge_recall_omits_the_knowledge_block(tmp_path: Path) -> None:
    capability = MemoryCapability(
        DeterministicEmbedder(),
        OverlapReranker(),
        memory_root=tmp_path,
        knowledge_store=fake_knowledge_store(tmp_path),
        fuse_multiplier=3,
        fuse_floor=10,
    )
    renderer = PromptGateway(DEFAULT_PROMPT_REGISTRY)
    items = capability.recall("reach the next town", limit=5)
    params = RunPlanParams.model_validate(
        {
            "run_goal": {"goal": "Reach the next town", "success_criteria": "Arrive downtown"},
            "max_push": 2,
            "knowledge": [item["content"] for item in items],
        }
    )

    prompt = renderer.render("run_plan", params).text

    assert items == []
    assert "Reach the next town" in prompt
    assert "## 检索知识\n" not in prompt


def test_working_sets_match_the_expected_hierarchy_records(tmp_path) -> None:
    capability = MemoryCapability(
        DeterministicEmbedder(),
        OverlapReranker(),
        memory_root=tmp_path,
        knowledge_store=fake_knowledge_store(tmp_path),
        fuse_multiplier=3,
        fuse_floor=10,
    )
    observation = ActMemory.Observation(facts={"overlay": "none"}, step=1, scene="")
    records = [
        {
            "kind": "run",
            "payload": RunMemory(
                run_id="r1",
                campaign_id="c1",
                run_goal="goal",
                episodes=1,
                succeeded=1,
                summary="run summary",
                markdown="run body",
                quality_score=1,
                quality_rationale="q",
                pointers=["e1"],
                index={"headline": "run", "keys": [], "evidence": []},
                acts_used=0,
                termination="",
                reason="",
                summary_source="llm",
            ).model_dump(),
        },
        {
            "kind": "episode",
            "payload": EpisodeMemory(
                run_id="r1",
                episode_id="e1",
                episode_goal_id="eg1",
                goal="episode",
                steps=1,
                summary="episode summary",
                markdown="episode body",
                quality_score=1,
                quality_rationale="q",
                pointers=["t1"],
                index={"headline": "episode", "keys": [], "evidence": []},
                run_goal="",
                acts_used=0,
                termination="",
                reason="",
                summary_source="llm",
            ).model_dump(),
        },
        {
            "kind": "task",
            "payload": TaskMemory(
                run_id="r1",
                episode_id="e1",
                task_id="t1",
                task_goal_id="tg1",
                goal="task",
                steps_used=1,
                total_acts=1,
                summary="task summary",
                quality_score=1,
                quality_rationale="q",
                facts=[],
                pointers=["a1"],
                index={"headline": "task", "keys": [], "evidence": []},
                termination="",
                reason="",
                summary_source="llm",
            ).model_dump(),
        },
        {
            "kind": "act",
            "payload": ActMemory(
                before=observation,
                after=observation,
                action="up",
                step=1,
                run_id="r1",
                episode_id="e1",
                task_id="t1",
                task_goal_id="tg1",
                observations=[],
                outcome=None,
                before_frame=None,
                after_frame=None,
            ).model_dump(),
        },
    ]
    stored = capability.memorize(records)

    class MemoryPort:
        def index(self, req: FromHarnessToMemoryToolIndexReq) -> FromHarnessToMemoryToolIndexResp:
            rows = capability.index(req.scope)
            return FromHarnessToMemoryToolIndexResp(rows=rows)

        def expand(
            self, req: FromHarnessToMemoryToolExpandReq
        ) -> FromHarnessToMemoryToolExpandResp:
            items, missing = capability.expand(req.ids)
            return FromHarnessToMemoryToolExpandResp(
                items=[FromHarnessToMemoryToolRecallItem(**item) for item in items],
                missing=missing,
            )

    port = MemoryPort()
    expected_by_kind = {record["kind"]: record["payload"] for record in records}

    run_items = read_working_set(port, {"campaign_id": "c1"}, run_id="r1")
    episode_items = read_working_set(port, {"run_id": "r1"}, run_id="r1")
    task_items = read_working_set(port, {"episode_id": "e1"}, run_id="r1")
    act_items = read_working_set(port, {"task_id": "t1"}, run_id="r1")

    assert [item.kind for item in run_items] == ["run"]
    assert run_items[0].uuid == stored[0]["uuid"]
    assert run_items[0].payload == {
        key: value for key, value in expected_by_kind["run"].items() if key != "markdown"
    }
    assert run_items[0].content == "run body"
    assert episode_items[0].payload == {
        key: value for key, value in expected_by_kind["episode"].items() if key != "markdown"
    }
    assert episode_items[0].content == "episode body"
    assert task_items[0].payload == expected_by_kind["task"]
    assert act_items[0].payload == expected_by_kind["act"]

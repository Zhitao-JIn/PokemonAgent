"""合成 memory capability 数据的 index/expand 金标读取。"""

from pathlib import Path

from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY

from pokemon_agent.memory.recall import MemoryCapability
from pokemon_agent.prompt import PromptGateway, RunPlanParams
from tests._doubles.meilisearch_server import fake_knowledge_store


def test_empty_knowledge_recall_omits_the_knowledge_block(tmp_path: Path) -> None:
    capability = MemoryCapability(knowledge_store=fake_knowledge_store(tmp_path))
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



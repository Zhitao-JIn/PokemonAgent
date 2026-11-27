"""零命中的 memlab 知识不会出现在规划提示词中。"""

from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY
from _harness_fixtures.memory import FixtureMemlabTool

from pokemon_agent.prompt import PromptGateway, RunPlanParams
from pokemon_agent.schemas.harness.communication import FromHarnessToMemlabToolKnowledgeSearchReq


def test_empty_knowledge_recall_omits_the_knowledge_block() -> None:
    memlab = FixtureMemlabTool()
    renderer = PromptGateway(DEFAULT_PROMPT_REGISTRY)
    items = memlab.knowledge_search(
        FromHarnessToMemlabToolKnowledgeSearchReq(query="reach the next town", limit=5)
    ).hits
    params = RunPlanParams.model_validate(
        {
            "run_goal": {"goal": "Reach the next town", "success_criteria": "Arrive downtown"},
            "max_push": 2,
            "knowledge": [item.text for item in items],
        }
    )

    prompt = renderer.render("run_plan", params).text

    assert items == []
    assert "Reach the next town" in prompt
    assert "## 检索知识\n" not in prompt

"""Progressive selection validates provider JSON without touching memory."""

import pytest

from pokemon_agent.brain import (
    Brain,
    CatalogEntry,
    ExpansionChoice,
    ModelCall,
    SelectExpansionResult,
)
from pokemon_agent.brain.errors import PlanAttemptFailed
from pokemon_agent.brain.schemas import LlmCompleteResp
from pokemon_agent.direct.brain_tool import Selector
from pokemon_agent.direct.call_policy import CallPolicy
from pokemon_agent.prompt import PromptGateway, SelectExpansionParams
from pokemon_agent.schemas.harness import FromHarnessToBrainToolSelectExpansionReq
from pokemon_agent.settings import RetryConfig


class _Provider:
    PROVIDER_NAME = "scripted"
    model_name = "synthetic"

    def __init__(self, text: str) -> None:
        self.text = text
        self.prompts: list[str] = []

    def complete(self, req):
        self.prompts.append(req.prompt)
        return LlmCompleteResp(text=self.text)


class _RoleProvider(_Provider):
    def complete(self, req):
        from pokemon_agent.brain.providers import _executor_role

        self.role = _executor_role()
        return super().complete(req)


@pytest.mark.parametrize(
    "output",
    [
        '{"expand":["outside"],"reason":"x"}',
        '{"expand":["a","a"],"reason":"x"}',
        '{"expand":["a","b","c"],"reason":"x"}',
        "not json",
        '{"expand": ["a"]}',
    ],
)
def test_progressive_brain_rejects_invalid_selection(output: str) -> None:
    provider = _Provider(output)
    brain = Brain(retrieve_llm=provider, expansion="progressive")

    with pytest.raises(PlanAttemptFailed):
        brain.select_expansion(
            prompt="generic prompt",
            purpose="synthetic",
            situation="",
            catalog=[
                CatalogEntry(id="a", kind="task", goal="g", headline="h", keys=[], summary="s"),
                CatalogEntry(id="b", kind="task", goal="g", headline="h", keys=[], summary="s"),
            ],
            expanded=[],
            rounds_left=2,
            max_ids=2,
        )

    assert len(provider.prompts) == 1


def test_progressive_brain_accepts_catalog_selection_and_returns_call() -> None:
    provider = _Provider('{"expand":["a"],"reason":"matches purpose"}')
    brain = Brain(retrieve_llm=provider, expansion="progressive")

    result = brain.select_expansion(
        prompt="generic prompt",
        purpose="synthetic",
        situation="",
        catalog=[CatalogEntry(id="a", kind="task", goal="g", headline="h", keys=[], summary="s")],
        expanded=[],
        rounds_left=2,
        max_ids=2,
    )

    assert result.choice.expand == ["a"]
    assert len(result.calls) == 1
    assert len(provider.prompts) == 1


def test_executor_bridge_role_identifies_select_expansion() -> None:
    provider = _RoleProvider('{"expand":[],"reason":"enough information"}')
    brain = Brain(retrieve_llm=provider, expansion="progressive")

    brain.select_expansion(
        prompt="generic prompt",
        purpose="synthetic",
        situation="",
        catalog=[],
        expanded=[],
        rounds_left=2,
        max_ids=2,
    )

    assert provider.role == "select_expansion"


def test_selector_retries_failed_attempt_and_returns_all_calls() -> None:
    class _RetryBrain:
        def __init__(self) -> None:
            self.attempts = 0

        def select_expansion(self, **_kwargs):
            self.attempts += 1
            if self.attempts == 1:
                raise PlanAttemptFailed(
                    ModelCall(payload={"ok": "false"}, error_kind="ParseFailure", error="bad")
                )
            return SelectExpansionResult(
                choice=ExpansionChoice(expand=["entry"], reason="useful"),
                calls=[ModelCall(payload={"ok": "true"})],
            )

    retry = RetryConfig(
        eval_grader_format_attempts=1,
        brain_max_attempts=2,
        perception_max_retries=1,
        backoff_s=0,
        timeout_backoff_s=0,
    )
    selector = Selector(
        _RetryBrain(),
        policy=CallPolicy(retry=retry, request_timeout_s=30, image_cap=1),
        prompt_gateway=PromptGateway(None),
        progressive=True,
    )

    response = selector.select_expansion(
        FromHarnessToBrainToolSelectExpansionReq(
            purpose="synthetic",
            situation="",
            catalog=[
                CatalogEntry(id="entry", kind="task", goal="g", headline="h", keys=[], summary="s")
            ],
            expanded=[],
            rounds_left=2,
            max_ids=2,
        )
    )

    assert response.choice.expand == ["entry"]
    assert len(response.calls) == 2


def test_select_expansion_prompt_render_is_a_fixed_generic_golden() -> None:
    params = SelectExpansionParams(
        purpose="Find useful background",
        situation="goal: abstract objective",
        catalog=[
            {
                "id": "entry-1",
                "kind": "task",
                "goal": "abstract goal",
                "headline": "compact heading",
                "keys": ["key-a"],
                "summary": "short abstract summary",
            }
        ],
        expanded=[],
        rounds_left=2,
        max_ids=2,
    )

    rendered = PromptGateway(None).render("select_expansion", params)

    assert rendered.text == (
        "Select memory records that could add useful evidence for the stated purpose.\n\n"
        "Use only the directory entries shown below. Choose at most the stated number of ids, "
        "and do not\nchoose an id that has already been expanded. Directory metadata is a guide "
        "for relevance; do not\ninvent facts that are not present in it. If the available "
        "information is sufficient, return an empty\nlist.\n\n"
        "Return exactly one JSON object with exactly these fields:\n"
        '{"expand": ["<directory-id>"], "reason": "<brief audit reason>"}\n\n'
        "The expand value must be a list of directory ids. The reason is one short sentence for "
        "audit only.\n\n\n## Purpose\nFind useful background\n\n## Situation\n"
        'goal: abstract objective\n\n## Directory\n[\n  {\n    "id": "entry-1",\n'
        '    "kind": "task",\n    "goal": "abstract goal",\n'
        '    "headline": "compact heading",\n    "keys": [\n      "key-a"\n'
        '    ],\n    "summary": "short abstract summary"\n  }\n]\n\n'
        '## Selection state\n{"expanded": [], "rounds_left": 2, "max_ids": 2}'
    )

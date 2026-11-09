"""Truncated and imperfect model outputs retain parse results and ledger warnings."""

from __future__ import annotations

import pytest
from _doubles.brain_choose import IMAGE, KEYS, PROMPT, SCRIPTS
from _doubles.llm import ScriptedJudge, ScriptedLLM, text_reply

from pokemon_agent.brain import Brain
from pokemon_agent.brain.errors import DecisionAttemptFailed
from pokemon_agent.brain.schemas import VisionDescribeResp


def test_a_truncated_but_parseable_action_is_returned_with_a_warning() -> None:
    brain = Brain(decide_llm=ScriptedLLM(text_reply('{"action": "up"}', truncated=True)))

    result = brain.choose(prompt=PROMPT, keys=KEYS, scripts=SCRIPTS)

    assert result.action.sequence[0].name == "up"
    assert result.calls[0].payload["warn_output_truncated"] == "7"


def test_a_truncated_invalid_action_is_a_parse_failure_with_a_warning() -> None:
    brain = Brain(decide_llm=ScriptedLLM(text_reply('{"action":', truncated=True)))

    with pytest.raises(DecisionAttemptFailed) as caught:
        brain.choose(prompt=PROMPT, keys=KEYS, scripts=SCRIPTS)

    assert caught.value.call.error_kind == "ParseFailure"
    assert caught.value.call.payload["warn_output_truncated"] == "7"


def test_vision_truncation_and_reasoning_content_are_kept_in_the_call() -> None:
    response = VisionDescribeResp(
        text='{"action":"up"}',
        input_tokens=21,
        output_tokens=9,
        cached_tokens=4,
        reasoning_tokens=5,
        timeout_s=12,
        reasoning_content="checked the screen",
        truncated=True,
    )
    brain = Brain(decide_llm=ScriptedJudge(response, multimodal=True))

    result = brain.choose(prompt=PROMPT, keys=KEYS, scripts=SCRIPTS, images=[IMAGE])

    payload = result.calls[0].payload
    assert payload["warn_output_truncated"] == "9"
    assert payload["input_tokens"] == "21"
    assert payload["output_tokens"] == "9"
    assert payload["cached_tokens"] == "4"
    assert payload["reasoning_tokens"] == "5"
    assert payload["reasoning_content"] == "checked the screen"
    assert payload["timeout_s"] == "12.0"


def test_non_multimodal_image_input_is_counted_in_the_call_warning() -> None:
    brain = Brain(decide_llm=ScriptedLLM(text_reply('{"action":"up"}')))

    result = brain.choose(prompt=PROMPT, keys=KEYS, scripts=SCRIPTS, images=[IMAGE, IMAGE])

    assert result.calls[0].payload["images"] == []
    assert result.calls[0].payload["warn_images_not_sent"] == "2"


def test_non_whitespace_text_outside_the_action_json_is_counted() -> None:
    brain = Brain(decide_llm=ScriptedLLM(text_reply('lead {"action":"up"} !!')))

    result = brain.choose(prompt=PROMPT, keys=KEYS, scripts=SCRIPTS)

    assert result.calls[0].payload["warn_json_extra_ignored"] == "6"

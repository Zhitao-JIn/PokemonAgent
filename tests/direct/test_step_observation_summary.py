"""摘要关键词遵守结构约束，结局词与证据类别仍需校验。"""

import json

import pytest
from _doubles.llm import ScriptedJudge, text_reply
from _harness_fixtures.app_config import call_policy

from pokemon_agent.brain import Brain
from pokemon_agent.direct.brain_tool import RunSummarizer, Summarizer, TaskSummarizer
from pokemon_agent.prompt import PromptGateway
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolSummarizeReq,
    FromHarnessToBrainToolSummarizeRunReq,
    FromHarnessToBrainToolSummarizeTaskReq,
)
from tests.prompt.distillation_examples import examples


def _strict_data(layer: str) -> dict[str, object]:
    data = examples()[layer].model_dump(mode="json")
    if layer == "summarize_task":
        for entry in data["entries"]:
            entry["observations"] = []
            entry["outcome"] = None
    elif layer == "summarize":
        for entry in data["entries"]:
            entry["facts"] = []
            entry["pointers"] = []
    else:
        for entry in data["episode_memories"]:
            entry["pointers"] = []
    return data


def reply(key: object, *, headline: str = "探索", evidence: str = "对话原文") -> str:
    return json.dumps(
        {
            "summary": "经过",
            "reason": "原因",
            "quality_score": 0.5,
            "quality_rationale": "依据",
            "index": {
                "headline": headline,
                "keys": key if isinstance(key, list) else [key],
                "evidence": [evidence],
            },
        },
        ensure_ascii=False,
    )


@pytest.mark.parametrize("layer", ["summarize_task", "summarize", "summarize_run"])
def test_summary_accepts_semantically_reworded_keywords_for_each_layer(layer: str) -> None:
    data = _strict_data(layer)
    data.update(run_id="r", episode_id="e", task_goal_id="entry", run_goal="总目标")
    if layer == "summarize_task":
        for entry in data["entries"]:
            entry["before_frame"] = entry["after_frame"] = None
            entry["before"]["facts"]["screen"] = "上楼梯"
        data["termination"] = "goal_done"
        request = FromHarnessToBrainToolSummarizeTaskReq.model_validate(data)
        kind, accepted = TaskSummarizer, "爬上楼梯"
    elif layer == "summarize":
        for entry in data["entries"]:
            entry["first_frame"] = entry["last_frame"] = None
            entry["index"] = {"headline": "下层", "keys": ["任务目标"], "evidence": []}
        request = FromHarnessToBrainToolSummarizeReq.model_validate(data)
        kind, accepted = Summarizer, "任务目的"
    else:
        for entry in data["episode_memories"]:
            entry["first_frame"] = entry["last_frame"] = None
            entry["index"] = {
                "headline": "下层",
                "keys": ["离开房间"],
                "evidence": [],
            }
        request = FromHarnessToBrainToolSummarizeRunReq.model_validate(data)
        kind, accepted = RunSummarizer, "走出房间"
    provider = ScriptedJudge(text_reply(reply(accepted)))
    brain = Brain(summary_llm=provider)
    tool = kind(brain, policy=call_policy(), prompt_gateway=PromptGateway(None))

    result = getattr(tool, layer)(request)

    assert len(provider.requests) == len(result.calls) == 1
    assert result.summary.index.keys == [accepted]
    memory = getattr(
        result,
        {"summarize_task": "memory", "summarize": "episode_memory", "summarize_run": "run_memory"}[
            layer
        ],
    )
    if layer == "summarize_task":
        assert memory.summary_source == "llm"
        assert memory.pointers == [
            f"{request.entries[0].before.step}-{request.entries[-1].after.step}"
        ]
    elif layer == "summarize":
        assert memory.pointers == [item.task_id for item in request.entries]
    else:
        assert memory.pointers == [item.episode_id for item in request.episode_memories]
    assert ("facts" in type(memory).model_fields) == (layer == "summarize_task")


@pytest.mark.parametrize("keys", [[""], ["词"] * 6, ["超长关键词abcde12345678"], [42]])
def test_invalid_keyword_structure_uses_existing_retry(keys: list[object]) -> None:
    data = _strict_data("summarize_task")
    data.update(run_id="r", episode_id="e", task_goal_id="entry", termination="goal_done")
    for entry in data["entries"]:
        entry["before_frame"] = entry["after_frame"] = None
    request = FromHarnessToBrainToolSummarizeTaskReq.model_validate(data)
    provider = ScriptedJudge(text_reply(reply(keys)), text_reply(reply("合法改写")))
    tool = TaskSummarizer(
        Brain(summary_llm=provider), policy=call_policy(), prompt_gateway=PromptGateway(None)
    )

    result = tool.summarize_task(request)

    assert len(result.calls) == 2
    assert result.calls[0].error_kind == "ParseFailure"
    assert result.summary.index.keys == ["合法改写"]


@pytest.mark.parametrize(
    "bad",
    [
        {"headline": "失败", "evidence": "对话原文"},
        {"headline": "探索", "evidence": "臆测"},
    ],
)
def test_invalid_headline_or_evidence_uses_existing_retry(bad: dict[str, str]) -> None:
    data = _strict_data("summarize_task")
    data.update(run_id="r", episode_id="e", task_goal_id="entry", termination="goal_done")
    for entry in data["entries"]:
        entry["before_frame"] = entry["after_frame"] = None
        entry["before"]["facts"]["screen"] = "标牌"
    request = FromHarnessToBrainToolSummarizeTaskReq.model_validate(data)
    provider = ScriptedJudge(text_reply(reply("标牌", **bad)), text_reply(reply("标牌")))
    tool = TaskSummarizer(
        Brain(summary_llm=provider), policy=call_policy(), prompt_gateway=PromptGateway(None)
    )

    result = tool.summarize_task(request)

    assert len(result.calls) == 2
    assert result.calls[0].error_kind == "ParseFailure"


@pytest.mark.parametrize(
    "termination,headline",
    [
        ("goal_done", "失败"),
        ("goal_done", "未达成"),
        ("goal_done", "未完成"),
        ("goal_done", "没做成"),
        ("stalled", "成功"),
        ("stalled", "达成"),
    ],
)
def test_every_forbidden_outcome_word_retries(termination: str, headline: str) -> None:
    data = _strict_data("summarize_task")
    data.update(run_id="r", episode_id="e", task_goal_id="entry", termination=termination)
    for entry in data["entries"]:
        entry["before_frame"] = entry["after_frame"] = None
        entry["before"]["facts"]["screen"] = "标牌"
    request = FromHarnessToBrainToolSummarizeTaskReq.model_validate(data)
    provider = ScriptedJudge(
        text_reply(reply("标牌", headline=headline)), text_reply(reply("标牌"))
    )
    tool = TaskSummarizer(
        Brain(summary_llm=provider), policy=call_policy(), prompt_gateway=PromptGateway(None)
    )

    result = tool.summarize_task(request)

    assert len(result.calls) == 2
    assert result.calls[0].error_kind == "ParseFailure"


def test_nonempty_summary_requires_a_headline_and_retries() -> None:
    data = _strict_data("summarize_task")
    data.update(run_id="r", episode_id="e", task_goal_id="entry", termination="goal_done")
    for entry in data["entries"]:
        entry["before_frame"] = entry["after_frame"] = None
        entry["before"]["facts"]["screen"] = "探索依据"
    request = FromHarnessToBrainToolSummarizeTaskReq.model_validate(data)
    provider = ScriptedJudge(
        text_reply(reply("探索依据", headline="")), text_reply(reply("探索依据"))
    )
    result = TaskSummarizer(
        Brain(summary_llm=provider), policy=call_policy(), prompt_gateway=PromptGateway(None)
    ).summarize_task(request)

    assert len(result.calls) == 2
    assert result.calls[0].error_kind == "ParseFailure"
    assert result.summary.index.headline == "探索"

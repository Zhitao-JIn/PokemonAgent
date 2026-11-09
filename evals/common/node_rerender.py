"""Render the structured M12 choose case through the production BrainTool path."""

from __future__ import annotations

import json
from collections.abc import Callable
from functools import partial
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

from pydantic import BaseModel, ConfigDict

from pokemon_agent.brain.interface import JudgeProvider, LLMProvider
from pokemon_agent.brain.interface.llm_config import BrainLlmConfig
from pokemon_agent.brain.schemas import (
    LlmCompleteReq,
    LlmCompleteResp,
    VisionDescribeReq,
    VisionDescribeResp,
)
from pokemon_agent.schemas.harness.communication.FromHarnessToBrainToolChooseOnceReq import (
    FromHarnessToBrainToolChooseOnceReq,
)


class M12RenderResult(BaseModel):
    """Captured current prompt identity, text, images, and fixed provider output."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    task: str
    version: str
    hash: str
    text: str
    images: list[str]
    raw: str
    scene: str | None
    keys: list[str]


class _RecordingProvider:
    """Text-only provider substitute that records requests and never uses a network."""

    multimodal = False
    PROVIDER_NAME = "recording"
    model_name = "recording"

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def complete(self, req: LlmCompleteReq, *, timeout_s: float | None = None) -> LlmCompleteResp:
        self.prompts.append(req.prompt)
        return LlmCompleteResp(text='{"action":"a"}', timeout_s=45)

    def describe(
        self, req: VisionDescribeReq, *, timeout_s: float | None = None
    ) -> VisionDescribeResp:
        raise RuntimeError("recording provider is text-only")

    def config(self) -> dict[str, str]:
        return {"provider": "recording", "model": "recording"}


ProviderSet = tuple[
    LLMProvider | None, JudgeProvider | None, JudgeProvider | None, LLMProvider | None
]
ProviderSetBuilder = Callable[[BrainLlmConfig], ProviderSet]
RetrieveBuilder = Callable[[BrainLlmConfig], LLMProvider | None]


def _recording_provider_set(
    configuration: BrainLlmConfig, providers: list[_RecordingProvider]
) -> ProviderSet:
    values = [
        _RecordingProvider() if spec is not None else None
        for spec in (
            configuration.text,
            configuration.judge,
            configuration.summary,
            configuration.plan,
        )
    ]
    providers.extend(value for value in values if isinstance(value, _RecordingProvider))
    return values[0], values[1], values[2], values[3]


def _recording_retrieve_provider(
    configuration: BrainLlmConfig, providers: list[_RecordingProvider]
) -> LLMProvider | None:
    provider = _RecordingProvider() if configuration.retrieve is not None else None
    if provider is not None:
        providers.append(provider)
    return provider


def render_m12(case_path: Path) -> M12RenderResult:
    """Call the production chooser with local structured inputs and a recording provider."""
    from evals.common.brain_link import single_link_brain

    provider_builder = import_module("pokemon_agent.brain.build_llm_providers")

    case = json.loads(case_path.read_text(encoding="utf-8"))
    providers: list[_RecordingProvider] = []
    build_recording: ProviderSetBuilder = partial(_recording_provider_set, providers=providers)
    build_retrieve: RetrieveBuilder = partial(_recording_retrieve_provider, providers=providers)

    with (
        patch.object(provider_builder, "build_llm_providers", side_effect=build_recording),
        patch.object(provider_builder, "build_retrieve_provider", side_effect=build_retrieve),
    ):
        brain_tool = single_link_brain("text", str(case["model"]))
        request = _request(case)
        response = brain_tool.chooser.choose(request)

    call = response.calls[-1]
    payload = call.payload
    text = str(payload.get("prompt", ""))
    if not text:
        text = next((prompt for provider in providers for prompt in provider.prompts), "")
    return M12RenderResult(
        task=str(payload.get("prompt_task", "unknown")),
        version=str(payload.get("prompt_version", "unknown")),
        hash=str(payload.get("prompt_hash", "unknown")),
        text=text,
        images=[str(image) for image in payload.get("images", [])],
        raw=str(payload.get("raw", "")),
        scene=getattr(request.obs.facts, "scene", None),
        keys=list(request.space.names),
    )


def _request(case: dict[str, object]) -> FromHarnessToBrainToolChooseOnceReq:
    """Build the same typed choose request from the case's observation and rejection."""
    from pokemon_agent.brain.interface import Goal
    from pokemon_agent.schemas.memory.datastore.act_memory import CallToolResult
    from pokemon_agent.world import FrameObservation
    from pokemon_agent.world.action_space import ALL_BUTTONS, compute_action_space

    observation = FrameObservation.model_validate(case["observation"])
    space = compute_action_space(observation, list(ALL_BUTTONS))
    result = CallToolResult(
        isError=False,
        content=[
            {
                "type": "text",
                "text": json.dumps(
                    {"ok": False, "code": "rejected", "data": case["rejection"], "error": None},
                    ensure_ascii=False,
                ),
            }
        ],
    )
    return FromHarnessToBrainToolChooseOnceReq(
        goals=[Goal.model_validate(case["goal"])],
        obs=observation,
        space=space,
        memories=[],
        last_result="script:bounce_in_tall_grass → rejected",
        last_outcome=result,
    )


__all__ = ["M12RenderResult", "render_m12"]

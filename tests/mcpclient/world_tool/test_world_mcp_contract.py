"""MCP 门面的按键执行、静态文案与执行前置契约。"""

from __future__ import annotations

from typing import Any

import pytest
from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY

from pokemon_agent.brain.interface import Action, Goal
from pokemon_agent.direct.brain_tool import decide_prompt_params
from pokemon_agent.mcpclient.client import McpToolError
from pokemon_agent.mcpclient.world_tool import WorldMcpTool
from pokemon_agent.prompt import PromptGateway
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolChooseOnceReq,
    FromHarnessToGameToolExecuteReq,
    FromHarnessToGameToolGetActionSpaceReq,
)
from pokemon_agent.world import Facts, FrameObservation, PlaceInWorld, TaskScene
from pokemon_agent.world.action_space import ALL_BUTTONS, compute_action_space


def _observation(scene: TaskScene, overlay: Facts.Overlay) -> FrameObservation:
    """同一位置的假观测，由测试选择场合与叠加层。"""
    return FrameObservation(
        step=0, scene=scene, place=PlaceInWorld(map_id=12, x=13, y=8), facts=Facts(overlay=overlay)
    )


def test_execute_key_response_has_no_event_field(
    tool: WorldMcpTool, world: Any, client: Any
) -> None:
    """单键执行只转发 step，不再构造 world event 响应字段。"""
    observation = _observation(TaskScene.WALK, Facts.Overlay.NONE)

    response = tool.execute(
        FromHarnessToGameToolExecuteReq(
            action=Action(key="a"),
            observation=observation,
        )
    )

    assert response.settled is True
    assert response.report is None
    assert "event" not in type(response).model_fields
    assert client.calls[0][0] == "step" and len(client.calls) == 1
    assert client.calls[0][1]["key"] == "a"
    assert "segments" not in client.calls[0][1]
    assert world.calls[-1][0] == "step"


@pytest.mark.parametrize(
    "scene,overlay",
    [
        (TaskScene.WALK, Facts.Overlay.NONE),
        (TaskScene.WALK, Facts.Overlay.CHOICE),
        (TaskScene.PARTY, Facts.Overlay.NONE),
        (TaskScene.BAG, Facts.Overlay.DIALOG),
    ],
)
def test_get_action_space_matches_the_local_raw_contract_and_gateway(
    tool: WorldMcpTool,
    world: Any,
    monkeypatch: pytest.MonkeyPatch,
    scene: TaskScene,
    overlay: Facts.Overlay,
) -> None:
    """MCP 返回的空间与共用纯函数基准相等，完整 prompt 逐字节相等。"""
    observation = _observation(scene, overlay)
    monkeypatch.setattr(world, "_observation", lambda: observation)
    request = FromHarnessToGameToolGetActionSpaceReq(observation=observation)

    remote = tool.get_action_space(request).action_space
    local = world.get_action_space()

    assert remote.model_dump() == local.model_dump()
    request = FromHarnessToBrainToolChooseOnceReq(
        goals=[Goal(goal="走到目标", success_criteria="到达目标格")],
        obs=observation,
        space=local,
        memories=[],
        budget_context=[],
    )
    gateway = PromptGateway(DEFAULT_PROMPT_REGISTRY)
    local_prompt = gateway.render("decide_action", decide_prompt_params(request)).text
    remote_prompt = gateway.render(
        "decide_action",
        decide_prompt_params(request.model_copy(update={"space": remote})),
    ).text
    assert remote_prompt == local_prompt
    assert remote_prompt.encode("utf-8") == local_prompt.encode("utf-8")


@pytest.mark.parametrize("scene", [TaskScene.WALK, TaskScene.PARTY])
@pytest.mark.parametrize("overlay", list(Facts.Overlay))
def test_action_space_never_contains_prompt_text_in_any_frame(
    scene: TaskScene,
    overlay: Facts.Overlay,
) -> None:
    """改变坐标、步数与屏幕内容，动作协议均只包含原始能力字段。"""
    before = _observation(scene, overlay)
    after = before.model_copy(
        update={
            "step": 99,
            "status": "不同帧",
            "place": PlaceInWorld(map_id=3, x=4, y=5),
            "facts": Facts(overlay=overlay, screen="不同屏幕", dialog_text="变化的对话"),
        }
    )

    first = compute_action_space(before, list(ALL_BUTTONS))
    second = compute_action_space(after, list(ALL_BUTTONS))

    assert set(first.model_dump()) == {"scene", "mask", "entries", "names"}
    assert set(second.model_dump()) == {"scene", "mask", "entries", "names"}


def test_execute_sends_a_key_to_the_server_mask_check(tool: WorldMcpTool, client: Any) -> None:
    """旧观测中的禁用键交给 server 当前帧校验，而不是客户端重算。"""
    request = FromHarnessToGameToolExecuteReq(
        action=Action(key="select"),
        observation=_observation(TaskScene.WALK, Facts.Overlay.NONE),
    )

    with pytest.raises(McpToolError, match="step: rejected"):
        tool.execute(request)

    assert client.calls[0][0] == "step"
    assert client.calls[0][1]["enforce_mask"] is True
    assert client.calls[0][1]["key"] == "select"
    assert "segments" not in client.calls[0][1]


def test_execute_and_press_send_only_single_key_arguments(tool: WorldMcpTool, client: Any) -> None:
    observation = _observation(TaskScene.WALK, Facts.Overlay.NONE)

    tool.execute(FromHarnessToGameToolExecuteReq(action=Action(key="a"), observation=observation))
    tool.press("up", settle=False)

    assert client.calls == [
        (
            "step",
            {
                "key": "a",
                "settle": True,
                "enforce_mask": True,
                "client_id": "test-runner",
            },
        ),
        (
            "step",
            {
                "key": "up",
                "settle": False,
                "enforce_mask": False,
                "client_id": "test-runner",
            },
        ),
    ]
    assert all("segments" not in arguments for _, arguments in client.calls)


def test_structured_observation_fields_cross_the_real_mcp_serialization(
    tool: WorldMcpTool, world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    observation = _observation(TaskScene.WALK, Facts.Overlay.NONE)
    observation.facts = Facts(
        neighbor_cells={"up": "G"},
        cells=["##########"] * 9,
        option_grid=[["YES", "NO"]],
        cursor_cell=(0, 1),
        option_annotations=["", "×2"],
        terrain_visible=True,
    )
    monkeypatch.setattr(world, "_observation", lambda: observation)

    response = tool.perceive_task()

    assert response.observation.facts.model_dump() == observation.facts.model_dump()
    assert response.observation.observation_flags == observation.observation_flags

"""当前帧使用新契约始终给出的限制标志。"""

from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY

from pokemon_agent.prompt import DecideActionParams, PromptGateway


def render_frame() -> str:
    observation: dict[str, object] = {
        "step": 0,
        "scene": "dialog",
        "facts": {"overlay": "dialog"},
        "menu_decode_complete": False,
    }
    observation["observation_flags"] = ["no_text", "incomplete_menu"]
    params = DecideActionParams.model_validate(
        {
            "goals": [{"goal": "g", "success_criteria": "c"}],
            "observation": observation,
            "space": {"names": ["a"]},
            "terrain_meanings": {"#": "墙"},
        }
    )
    return PromptGateway(DEFAULT_PROMPT_REGISTRY).render("decide_action", params).text


def test_current_frame_keeps_limit_notes_from_the_required_flags_field() -> None:
    rendered = render_frame()

    for phrase in (
        "未解码出屏幕文字，不能据此判断界面已结束",
        "选单切分不完整，不能用空选项判断没有选单",
    ):
        assert phrase in rendered

"""评测 profile 的逐链路 thinking：覆盖层必须按 profile 显式给值、缺项即错。

思考开与关不共用 prompt 缓存，所以四条链路必须各自显式声明，不能靠根配置继承。
"""

import copy

import pytest

from evals.agent_goal_run.dataset.loader import load
from evals.common.overlay import eval_overlay, sample_overlay, write_overlay
from evals.runconfig import MODEL_LINKS, load_config
from pokemon_agent.settings import load_config as load_app_config

PROFILES = ("short", "mid", "long", "mid_composition")

_LINK_OF_PARAM = {
    "text_model": "text",
    "judge_model": "judge",
    "summary_model": "summary",
    "plan_model": "plan",
}


def test_overlay_carries_every_link_model_and_thinking():
    config = load_config(profile="mid_composition")

    overlay = eval_overlay(config)

    assert set(overlay["models"]) == set(_LINK_OF_PARAM.values())
    for param, link in _LINK_OF_PARAM.items():
        assert overlay["models"][link]["model"] == config["models"][param]
        assert overlay["models"][link]["thinking"] is config["model_thinking"][param]


@pytest.mark.parametrize("profile", PROFILES)
def test_overlay_thinking_matches_the_selected_profile(profile):
    config = load_config(profile=profile)

    overlay = eval_overlay(config)

    thinking = {link: entry["thinking"] for link, entry in overlay["models"].items()}
    assert thinking == {
        _LINK_OF_PARAM[param]: config["model_thinking"][param] for param in MODEL_LINKS
    }


def test_short_profiles_keep_root_inheritance_and_mid_composition_turns_judge_on():
    """short/mid/long 与根配置等价；mid_composition 让 judge 与 summary 一起开思考。"""
    inherited = {"text": False, "judge": False, "summary": False, "plan": True}

    for profile in ("short", "mid", "long"):
        overlay = eval_overlay(load_config(profile=profile))
        assert {link: entry["thinking"] for link, entry in overlay["models"].items()} == (
            {"text": False, "judge": True, "summary": True, "plan": True}
            if profile == "short"
            else inherited
        )

    baseline = eval_overlay(load_config(profile="mid_composition"))
    assert {link: entry["thinking"] for link, entry in baseline["models"].items()} == {
        "text": False,
        "judge": True,
        "summary": True,
        "plan": True,
    }


def test_missing_link_thinking_is_rejected_not_inherited():
    config = copy.deepcopy(load_config())
    del config["model_thinking"]["summary_model"]

    with pytest.raises(ValueError, match="summary_model"):
        eval_overlay(config)


def test_missing_model_thinking_object_is_rejected():
    config = copy.deepcopy(load_config())
    del config["model_thinking"]

    with pytest.raises(ValueError, match="model_thinking"):
        eval_overlay(config)


@pytest.mark.parametrize("value", ["true", 1, None, "false"])
def test_non_boolean_link_thinking_is_rejected(value):
    config = copy.deepcopy(load_config())
    config["model_thinking"]["judge_model"] = value

    with pytest.raises(ValueError, match="judge_model"):
        eval_overlay(config)


@pytest.mark.parametrize("profile", ("short", "mid_composition"))
def test_overlay_passes_strict_app_config_validation(profile, tmp_path):
    sample = load("v20261028_short_frozen")[0]
    config = load_config(profile=profile)

    overlay = {
        **eval_overlay(config),
        **sample_overlay(
            run_id="thinking-test",
            work=tmp_path / sample.sample_id,
            sample=sample,
            config=config,
        ),
    }
    path, _ = write_overlay(tmp_path / "run_config.json", overlay)

    app = load_app_config(path).config

    assert (app.models.text.thinking, app.models.judge.thinking) == (
        False,
        config["model_thinking"]["judge_model"],
    )
    assert (app.models.summary.thinking, app.models.plan.thinking) == (
        config["model_thinking"]["summary_model"],
        True,
    )

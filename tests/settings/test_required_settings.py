"""Required settings fields reject implicit defaults before runtime assembly."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from pokemon_agent.settings import AppConfig, ModelLink, load_config

_CONFIG_PATH = Path(__file__).parents[2] / "config.json"


def _repository_config() -> dict[str, object]:
    return json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))


def _model_link() -> dict[str, object]:
    return {
        "model": "deepseek-flash",
        "temperature": 0.0,
        "max_tokens": 25600,
        "timeout_s": 90.0,
        "thinking": True,
        "cache_marker": None,
    }


def test_models_config_requires_an_explicit_retrieve_link() -> None:
    data = _repository_config()
    del data["models"]["retrieve"]

    with pytest.raises(ValidationError) as caught:
        AppConfig.model_validate(data)

    assert any(error["loc"] == ("models", "retrieve") for error in caught.value.errors())


def test_model_link_requires_thinking() -> None:
    link = _model_link()
    del link["thinking"]

    with pytest.raises(ValidationError) as caught:
        ModelLink.model_validate(link)

    assert any(error["loc"] == ("thinking",) for error in caught.value.errors())


def test_model_link_requires_cache_marker() -> None:
    link = _model_link()
    del link["cache_marker"]

    with pytest.raises(ValidationError) as caught:
        ModelLink.model_validate(link)

    assert any(error["loc"] == ("cache_marker",) for error in caught.value.errors())


@pytest.mark.parametrize("service", ["memory_server_url", "world_server_url"])
def test_service_urls_reject_null(service: str) -> None:
    data = _repository_config()
    data["services"][service] = None

    with pytest.raises(ValidationError) as caught:
        AppConfig.model_validate(data)

    assert any(error["loc"] == ("services", service) for error in caught.value.errors())


def test_repository_config_loads_with_all_required_settings() -> None:
    resolved = load_config()

    assert isinstance(resolved.config, AppConfig)

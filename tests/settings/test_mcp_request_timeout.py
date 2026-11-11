"""`services.mcp_request_timeout_s` 必填且必须为正数。"""

import json
from pathlib import Path

import pytest

import pokemon_agent.settings.loader as loader
from pokemon_agent.settings import ConfigValidationError, load_config


def test_loading_services_without_mcp_timeout_fails_immediately(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = json.loads(loader.GLOBAL_CONFIG_PATH.read_text(encoding="utf-8"))
    del config["services"]["mcp_request_timeout_s"]
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.setattr(loader, "GLOBAL_CONFIG_PATH", path)

    with pytest.raises(ConfigValidationError) as caught:
        load_config()

    assert any("services.mcp_request_timeout_s" in issue for issue in caught.value.issues)


@pytest.mark.parametrize("timeout", [0, -1])
def test_loading_a_nonpositive_mcp_timeout_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, timeout: int
) -> None:
    config = json.loads(loader.GLOBAL_CONFIG_PATH.read_text(encoding="utf-8"))
    config["services"]["mcp_request_timeout_s"] = timeout
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.setattr(loader, "GLOBAL_CONFIG_PATH", path)

    with pytest.raises(ConfigValidationError) as caught:
        load_config()

    assert any("mcp_request_timeout_s" in issue for issue in caught.value.issues)

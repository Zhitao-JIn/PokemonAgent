"""Empty-registry construction and raw configuration wiring do not call any model."""

import ast
import json
from pathlib import Path

import pytest
from _harness_fixtures.app_config import DEFAULT_APP_CONFIG
from pydantic import ValidationError

from pokemon_agent.direct.brain_tool import BrainTool
from pokemon_agent.prompt import PromptGateway
from pokemon_agent.settings import load_config
from pokemon_agent.settings.schema import PromptSection
from tests._doubles.prompt_examples.unit_fixtures import ExampleParams, make_registry, make_unit

ROOT = Path(__file__).resolve().parents[2]


def build_tool(registry: str | None = None) -> BrainTool:
    app = load_config().config
    return BrainTool.build(
        links=(),
        models=app.models,
        retry=app.retry,
        image_cap=app.memory.scope_image_cap,
        prompt_registry=registry if registry is not None else app.prompt.registry,
    )


def test_prompt_configuration_is_one_required_registry_pointer(tmp_path: Path) -> None:
    overlay = tmp_path / "overlay.json"
    overlay.write_bytes(json.dumps({"prompt": {"registry": "fixtures/registry.json"}}).encode())

    defaults = load_config().config
    overridden = load_config(overlay).config

    assert set(PromptSection.model_fields) == {"registry"}
    assert PromptSection.model_fields["registry"].is_required()
    assert defaults.prompt.registry == "pokemon_agent/prompt/registry.json"
    assert overridden.prompt.registry == "fixtures/registry.json"
    with pytest.raises(ValidationError):
        PromptSection(registry=None, version="v1")


def test_the_factory_injects_one_gateway_into_all_seven_model_capabilities() -> None:
    """七个模型能力共用同一个网关；`Reflector` 不调模型，不持网关（决定 D）。"""
    tool = build_tool()

    capabilities = [value for value in vars(tool).values() if hasattr(value, "_prompt_gateway")]
    gateways = [capability._prompt_gateway for capability in capabilities]

    assert len(gateways) == 7
    assert not hasattr(tool.reflector, "_prompt_gateway")
    assert all(isinstance(gateway, PromptGateway) for gateway in gateways)
    assert all(gateway is gateways[0] for gateway in gateways)
    other = build_tool()
    assert other.planner._prompt_gateway is not gateways[0]


def test_brain_tool_builds_four_link_providers_without_calling_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """装配只造 provider 不调它；text / judge / summary / plan 四条链路按位各接一个。"""
    from importlib import import_module

    providers = import_module("pokemon_agent.brain.build_llm_providers")

    class Provider:
        multimodal = False
        PROVIDER_NAME = "synthetic"
        model_name = "synthetic-link"

        def complete(self, _req, *, timeout_s=None):
            raise AssertionError("provider must not be called while wiring")

        def describe(self, _req, *, timeout_s=None):
            raise AssertionError("provider must not be called while wiring")

        def config(self) -> dict[str, str]:
            return {}

    built = tuple(Provider() for _ in range(4))
    monkeypatch.setattr(providers, "build_llm_providers", lambda _config: built)
    app = load_config().config

    tool = BrainTool.build(
        links=("text", "judge", "summary", "plan"),
        models=app.models,
        retry=app.retry,
        image_cap=app.memory.scope_image_cap,
        prompt_registry=DEFAULT_APP_CONFIG.prompt.registry,
    )

    brain = tool.planner._brain
    wired = [brain._decide, brain._judge_llm, brain._summary_llm, brain._plan_llm]
    assert [link._provider for link in wired] == list(built)
    assert not hasattr(tool, "selector") and not hasattr(brain, "_retrieve_llm")


def test_a_registry_path_is_relative_to_the_repository_not_the_launch_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_unit(tmp_path)
    registry = make_registry(tmp_path, example="v1")
    relative = registry.relative_to(ROOT)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    tool = build_tool(str(relative))
    rendered = tool.planner._prompt_gateway.render("example", ExampleParams(value="Red"))

    assert rendered.text == "Hello Red.\n"


def test_the_shared_assembly_factory_passes_the_registry_to_all_three_layers() -> None:
    tree = ast.parse((ROOT / "pokemon_agent/build.py").read_bytes())
    factory = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "brain"
    )
    build_call = next(
        node
        for node in ast.walk(factory)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "build"
    )

    registry = next(
        keyword.value for keyword in build_call.keywords if keyword.arg == "prompt_registry"
    )
    callers = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "brain"
    ]

    assert ast.unparse(registry) == "app.prompt.registry"
    assert len(callers) == 3

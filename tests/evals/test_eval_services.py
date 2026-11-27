"""评测服务上下文的隔离、配置与清理用法。"""

from __future__ import annotations

import asyncio
import os
import tempfile
from datetime import datetime as RealDatetime
from pathlib import Path
from types import SimpleNamespace

import pytest

import evals.common.eval_services as services


def _install_fakes(monkeypatch, tmp_path: Path):
    monkeypatch.delenv("MCP_WORLD_SERVER_URL", raising=False)
    calls: dict[str, list] = {"start": [], "ready": [], "stop": []}
    roots: list[Path] = []
    timestamp = 0
    ports = iter(range(41000, 41020))

    def make_temp(**_kwargs):
        root = Path(tempfile.mkdtemp(prefix="service-root-", dir=tmp_path))
        roots.append(root)
        return str(root)

    def start(arguments, log, environment):
        process = SimpleNamespace(name=Path(log).stem, returncode=None)
        Path(log).write_text(process.name, encoding="utf-8")
        calls["start"].append((arguments, Path(log), environment, process))
        return process

    def ready(process, address):
        calls["ready"].append((process, address))

    def stop(process):
        calls["stop"].append(process)

    def next_timestamp():
        nonlocal timestamp
        timestamp += 1
        return RealDatetime(2026, 1, 1, 0, 0, timestamp)

    monkeypatch.setattr(services, "tempfile", SimpleNamespace(mkdtemp=make_temp))
    monkeypatch.setattr(services, "datetime", SimpleNamespace(now=next_timestamp))
    monkeypatch.setattr(services, "available_port", lambda: next(ports))
    monkeypatch.setattr(services, "start_process", start)
    monkeypatch.setattr(services, "wait_ready", ready)
    monkeypatch.setattr(services, "stop_process", stop)
    monkeypatch.setattr(services, "REPO_ROOT", tmp_path)
    calls["roots"] = roots
    return calls


def test_eval_services_exports_clean_urls_and_restores_environment(monkeypatch, tmp_path) -> None:
    calls = _install_fakes(monkeypatch, tmp_path)
    monkeypatch.delenv("MCP_WORLD_SERVER_URL", raising=False)
    monkeypatch.setenv("PYTHONUTF8", "before")
    monkeypatch.delenv("PYTHONIOENCODING", raising=False)

    with services.eval_services(world=True) as environment:
        assert environment["MCP_WORLD_SERVER_URL"] == "http://127.0.0.1:41000"
        service_urls = [value for key, value in environment.items() if key.startswith("MCP_")]
        assert all(not value.endswith("/") and "/mcp" not in value for value in service_urls)
        assert environment["PYTHONUTF8"] == os.environ["PYTHONUTF8"] == "1"
        assert environment["PYTHONIOENCODING"] == os.environ["PYTHONIOENCODING"] == "utf-8"

    assert os.environ["PYTHONUTF8"] == "before"
    assert "PYTHONIOENCODING" not in os.environ
    assert len(calls["start"]) == 1
    assert len(calls["stop"]) == 1
    assert not calls["roots"][0].exists()
    copied = list((tmp_path / "eval_results" / "eval_runs").glob("*/*.log"))
    assert {path.name for path in copied} == {"world.log"}


def test_eval_services_without_export_never_changes_parent_environment(
    monkeypatch, tmp_path
) -> None:
    _install_fakes(monkeypatch, tmp_path)
    for key in ("MCP_WORLD_SERVER_URL", "PYTHONUTF8", "PYTHONIOENCODING"):
        monkeypatch.delenv(key, raising=False)

    with services.eval_services(world=True, export_env=False) as environment:
        assert environment["PYTHONUTF8"] == "1"
        assert environment["PYTHONIOENCODING"] == "utf-8"
        assert all(key not in os.environ for key in environment)

    assert all(key not in os.environ for key in environment)


def test_eval_services_reuses_world_url_without_starting_a_process(monkeypatch, tmp_path) -> None:
    calls = _install_fakes(monkeypatch, tmp_path)
    monkeypatch.setenv("MCP_WORLD_SERVER_URL", "http://world.example")

    with services.eval_services(world=True, export_env=False) as environment:
        assert environment["MCP_WORLD_SERVER_URL"] == "http://world.example"

    assert calls["start"] == calls["stop"] == []


def test_eval_services_starts_world_only_when_requested(monkeypatch, tmp_path) -> None:
    calls = _install_fakes(monkeypatch, tmp_path)

    with services.eval_services(world=True, export_env=False) as env:
        assert "MCP_WORLD_SERVER_URL" in env
    assert len(calls["start"]) == 1
    assert calls["start"][0][0][1] == "pokemon_agent.mcp_servers.world_server"

    with services.eval_services(world=False, export_env=False) as env:
        assert "MCP_WORLD_SERVER_URL" not in env
    assert len(calls["start"]) == 1


@pytest.mark.parametrize("failure", [None, RuntimeError("block failed"), asyncio.CancelledError()])
def test_eval_services_always_stops_copies_logs_and_removes_temp_root(
    monkeypatch, tmp_path, failure
) -> None:
    calls = _install_fakes(monkeypatch, tmp_path)

    if failure is None:
        with services.eval_services(world=True, export_env=False):
            pass
    else:
        with (
            pytest.raises(type(failure)),
            services.eval_services(world=True, export_env=False),
        ):
            raise failure

    root = calls["roots"][0]
    assert len(calls["stop"]) == 1
    assert not root.exists()
    assert len(list((tmp_path / "eval_results" / "eval_runs").glob("*/world.log"))) == 1


def test_eval_services_overlapping_contexts_are_independent(monkeypatch, tmp_path) -> None:
    calls = _install_fakes(monkeypatch, tmp_path)
    monkeypatch.delenv("MCP_WORLD_SERVER_URL", raising=False)

    first = services.eval_services(world=True, export_env=False)
    first_env = first.__enter__()
    second = services.eval_services(world=True, export_env=False)
    second_env = second.__enter__()
    assert first_env["MCP_WORLD_SERVER_URL"] != second_env["MCP_WORLD_SERVER_URL"]
    assert calls["roots"][0] != calls["roots"][1]

    first_output_root = tmp_path / "first-output"
    monkeypatch.setattr(services, "REPO_ROOT", first_output_root)
    first.__exit__(None, None, None)
    assert len(calls["stop"]) == 1
    assert calls["stop"][0] is calls["start"][0][3]

    second_output_root = tmp_path / "second-output"
    monkeypatch.setattr(services, "REPO_ROOT", second_output_root)
    second.__exit__(None, None, None)
    assert len(calls["stop"]) == 2
    assert len(list(first_output_root.glob("eval_results/eval_runs/*/world.log"))) == 1
    assert len(list(second_output_root.glob("eval_results/eval_runs/*/world.log"))) == 1

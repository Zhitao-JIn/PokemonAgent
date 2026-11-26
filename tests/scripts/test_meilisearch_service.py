"""Meilisearch 启动 / 探活 / 清理脚本的离线用法示范。

每个测试都按真实调用姿势走脚本的公开 `run` 入口，外部依赖经注入参数换成假实现：
HTTP 用 httpx.MockTransport、子进程用假启动器、端口占用用假探测函数。不连真实
服务、不占真实端口、不把密钥值写进任何输出。
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import httpx
import pytest

import scripts.meilisearch_cleanup as cleanup
import scripts.meilisearch_service as service
from pokemon_agent.schemas.memory.datastore.knowledge_atom import Atom
from pokemon_agent.settings import load_config
from tests._doubles.knowledge import write_test_atom

PLACEHOLDER_KEY = "x" * 20
PREFIX = "pokemon-knowledge"


class FakeBackend:
    """一个 httpx.MockTransport，覆盖 health / version / indexes / tasks。"""

    def __init__(
        self,
        *,
        version: str = service.EXPECTED_VERSION,
        health: int = 200,
        version_status: int = 200,
        indexes: list[str] | None = None,
    ) -> None:
        self.version = version
        self.health = health
        self.version_status = version_status
        self.indexes = list(indexes or [])
        self.deleted: list[str] = []
        self.requests: list[httpx.Request] = []
        self.next_task_uid = 0
        self.transport = httpx.MockTransport(self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        """按路径分派，记录每个请求，返回 Meilisearch 形状的响应。"""
        self.requests.append(request)
        path = request.url.path
        if path == "/health":
            return httpx.Response(self.health, json={"status": "available"})
        if path == "/version":
            if self.version_status != 200:
                return httpx.Response(self.version_status, json={"message": "denied"})
            return httpx.Response(200, json={"pkgVersion": self.version})
        if path == "/indexes" and request.method == "GET":
            offset = int(request.url.params.get("offset", "0"))
            limit = int(request.url.params.get("limit", "20"))
            page = self.indexes[offset : offset + limit]
            return httpx.Response(
                200,
                json={
                    "results": [{"uid": uid} for uid in page],
                    "offset": offset,
                    "limit": limit,
                    "total": len(self.indexes),
                },
            )
        if path.startswith("/indexes/") and request.method == "DELETE":
            uid = path.removeprefix("/indexes/")
            self.deleted.append(uid)
            self.indexes.remove(uid)
            task = self.next_task_uid
            self.next_task_uid += 1
            return httpx.Response(202, json={"taskUid": task})
        if path.startswith("/tasks/") and request.method == "GET":
            return httpx.Response(200, json={"status": "succeeded", "error": None})
        raise AssertionError(f"unexpected request: {request.method} {path}")


class FakeLauncher:
    """记录每次启动请求；--version 返回可配置的版本串。"""

    def __init__(self, *, version_output: str | None = None, returncode: int = 0) -> None:
        self.version_output = (
            version_output
            if version_output is not None
            else f"meilisearch {service.EXPECTED_VERSION}"
        )
        self.returncode = returncode
        self.requests: list[service.LaunchRequest] = []

    def __call__(self, request: service.LaunchRequest) -> service.LaunchResult:
        self.requests.append(request)
        if "--version" in request.argv:
            return service.LaunchResult(returncode=0, stdout=self.version_output)
        return service.LaunchResult(returncode=self.returncode)


def _env(key: str | None = PLACEHOLDER_KEY) -> dict[str, str]:
    """模拟进程环境；密钥只经这里进入脚本。"""
    return {} if key is None else {"MEILI_MASTER_KEY": key}


def _service_run(
    argv: list[str],
    *,
    backend: FakeBackend | None = None,
    launcher: FakeLauncher | None = None,
    env: dict[str, str] | None = None,
    port_in_use: bool = False,
    transport: httpx.BaseTransport | None = None,
) -> int:
    """按真实调用姿势注入全部外部依赖后调用 service.run。"""
    fake = backend if backend is not None else FakeBackend()
    return service.run(
        argv,
        transport=transport if transport is not None else fake.transport,
        launcher=launcher if launcher is not None else FakeLauncher(),
        environ=env if env is not None else _env(),
        port_in_use=lambda host, port: port_in_use,
        clock=lambda: 0.0,
    )


def _cleanup_run(
    argv: list[str],
    *,
    backend: FakeBackend,
    env: dict[str, str] | None = None,
    corpus_dir: Path | None = None,
) -> int:
    """按真实调用姿势注入假 HTTP 与真实时钟后调用 cleanup.run。"""
    return cleanup.run(
        argv,
        transport=backend.transport,
        environ=env if env is not None else _env(),
        clock=time.monotonic,
        corpus_dir=corpus_dir,
    )


def _overlay(tmp_path: Path, payload: dict[str, object], name: str = "overlay.json") -> str:
    """写一份稀疏配置覆盖文件（临时产物），返回路径。"""
    path = tmp_path / name
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return str(path)


def _binary(tmp_path: Path) -> Path:
    """造一个占位文件代表已下载的二进制；不会真的执行它。"""
    path = tmp_path / "meilisearch.exe"
    path.write_bytes(b"")
    return path


def _seed_corpus(directory: Path) -> None:
    """造一条合法的知识原子，供 current_index_uid 复算当前索引。"""
    directory.mkdir(parents=True, exist_ok=True)
    uuid = "a" * 32
    write_test_atom(
        directory / f"{uuid}.md",
        Atom(
            uuid=uuid,
            title="Title",
            source="guide.md",
            topic="guide",
            scene=[],
            overlay=[],
            action=[],
            evidence=[],
            verified="unverified",
            origin=[],
            body="Body\n",
        ),
    )


# ---------------------------------------------------------------- probe


def test_probe_reports_available_service_as_one_json_line(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = _service_run(["probe"], backend=FakeBackend())
    output = capsys.readouterr().out
    status = json.loads(output)

    assert code == service.EXIT_OK
    assert len(output.strip().splitlines()) == 1
    assert status["reachable"] is True
    assert status["version"] == service.EXPECTED_VERSION
    assert status["api_key_env"] == "MEILI_MASTER_KEY"
    assert status["api_key_set"] is True
    assert status["exit_code"] == 0
    assert PLACEHOLDER_KEY not in output


def _connection_fails(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("injected connection failure", request=request)


def test_probe_exit_2_when_connection_fails(capsys: pytest.CaptureFixture[str]) -> None:
    code = _service_run(["probe"], transport=httpx.MockTransport(_connection_fails))
    output = capsys.readouterr().out
    status = json.loads(output)

    assert code == service.EXIT_UNREACHABLE
    assert status["reachable"] is False
    assert "连接失败" in status["reason"]
    assert PLACEHOLDER_KEY not in output


def test_probe_exit_2_on_non_2xx_health(capsys: pytest.CaptureFixture[str]) -> None:
    code = _service_run(["probe"], backend=FakeBackend(health=503))

    status = json.loads(capsys.readouterr().out)
    assert code == service.EXIT_UNREACHABLE
    assert "HTTP 503" in status["reason"]


def test_probe_exit_3_on_version_mismatch(capsys: pytest.CaptureFixture[str]) -> None:
    code = _service_run(["probe"], backend=FakeBackend(version="1.54.0"))

    status = json.loads(capsys.readouterr().out)
    assert code == service.EXIT_VERSION_MISMATCH
    assert status["version"] == "1.54.0"
    assert service.EXPECTED_VERSION in status["reason"]


def test_probe_exit_4_when_key_env_missing(capsys: pytest.CaptureFixture[str]) -> None:
    code = _service_run(["probe"], backend=FakeBackend(), env=_env(None))

    status = json.loads(capsys.readouterr().out)
    assert code == service.EXIT_AUTH
    assert status["api_key_set"] is False
    assert "MEILI_MASTER_KEY" in status["reason"]


def test_probe_exit_4_on_unauthorized_version(capsys: pytest.CaptureFixture[str]) -> None:
    code = _service_run(["probe"], backend=FakeBackend(version_status=401))

    status = json.loads(capsys.readouterr().out)
    assert code == service.EXIT_AUTH
    assert "401" in status["reason"]


# ---------------------------------------------------------------- start


def test_start_dry_run_prints_command_and_env_names_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    binary = _binary(tmp_path)
    launcher = FakeLauncher()

    code = _service_run(["start", "--binary", str(binary), "--dry-run"], launcher=launcher)
    output = capsys.readouterr().out

    assert code == service.EXIT_OK
    assert str(binary) in output
    for name in service.CHILD_ENV_NAMES:
        assert name in output
    assert PLACEHOLDER_KEY not in output
    assert [("--version" in request.argv) for request in launcher.requests] == [True]


def test_start_refuses_when_binary_not_specified(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = _service_run(["start", "--dry-run"])

    output = capsys.readouterr().out
    assert code == service.EXIT_REFUSED
    assert service.RUNBOOK in output


def test_start_refuses_when_binary_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = _service_run(["start", "--binary", str(tmp_path / "nope.exe"), "--dry-run"])

    assert code == service.EXIT_REFUSED
    assert "二进制不存在" in capsys.readouterr().out


def test_start_refuses_on_binary_version_mismatch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    binary = _binary(tmp_path)
    code = _service_run(
        ["start", "--binary", str(binary), "--dry-run"],
        launcher=FakeLauncher(version_output="meilisearch 1.54.0"),
    )

    output = capsys.readouterr().out
    assert code == service.EXIT_REFUSED
    assert service.EXPECTED_VERSION in output


def test_start_refuses_when_key_is_too_short(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    binary = _binary(tmp_path)
    code = _service_run(["start", "--binary", str(binary), "--dry-run"], env=_env("short"))

    output = capsys.readouterr().out
    assert code == service.EXIT_REFUSED
    assert "16" in output
    assert "short" not in output


def test_start_refuses_non_loopback_host(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    binary = _binary(tmp_path)
    config = _overlay(tmp_path, {"memory": {"meilisearch": {"url": "http://192.168.1.10:7700"}}})
    code = _service_run(["start", "--config", config, "--binary", str(binary), "--dry-run"])

    assert code == service.EXIT_REFUSED
    assert "loopback" in capsys.readouterr().out


def test_start_refuses_when_port_is_occupied(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    binary = _binary(tmp_path)
    code = _service_run(["start", "--binary", str(binary), "--dry-run"], port_in_use=True)

    assert code == service.EXIT_REFUSED
    assert "占用" in capsys.readouterr().out


def test_start_runs_in_foreground_with_child_environment(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    binary = _binary(tmp_path)
    launcher = FakeLauncher(returncode=7)

    code = _service_run(["start", "--binary", str(binary)], launcher=launcher)
    output = capsys.readouterr().out

    assert code == 7
    assert len(launcher.requests) == 2
    foreground = launcher.requests[-1]
    assert foreground.argv == [str(binary)]
    assert foreground.capture_output is False
    child_env = foreground.env or {}
    assert set(service.CHILD_ENV_NAMES) <= set(child_env)
    assert child_env["MEILI_MASTER_KEY"] == PLACEHOLDER_KEY
    assert child_env["MEILI_HTTP_ADDR"] == "127.0.0.1:7700"
    assert child_env["MEILI_ENV"] == "production"
    assert child_env["MEILI_NO_ANALYTICS"] == "true"
    assert PLACEHOLDER_KEY not in output


# ---------------------------------------------------------------- cleanup


def test_cleanup_dry_run_lists_only_prefixed_indexes(
    capsys: pytest.CaptureFixture[str],
) -> None:
    backend = FakeBackend(indexes=[f"{PREFIX}-aaa", f"{PREFIX}-bbb", PREFIX, "unrelated-index"])

    code = _cleanup_run([], backend=backend)
    output = capsys.readouterr().out
    status = json.loads(output)

    assert code == cleanup.EXIT_OK
    assert status["dry_run"] is True
    assert status["matched"] == [f"{PREFIX}-aaa", f"{PREFIX}-bbb"]
    assert status["targets"] == status["matched"]
    assert status["deleted"] == []
    assert backend.deleted == []
    assert PLACEHOLDER_KEY not in output


def test_cleanup_apply_deletes_only_prefixed_indexes(
    capsys: pytest.CaptureFixture[str],
) -> None:
    backend = FakeBackend(indexes=[f"{PREFIX}-a", f"{PREFIX}-b", "other-keep"])

    code = _cleanup_run(["--apply"], backend=backend)
    status = json.loads(capsys.readouterr().out)

    assert code == cleanup.EXIT_OK
    assert status["deleted"] == [f"{PREFIX}-a", f"{PREFIX}-b"]
    assert backend.deleted == status["deleted"]
    assert "other-keep" in backend.indexes


def test_cleanup_paginates_all_indexes(capsys: pytest.CaptureFixture[str]) -> None:
    indexes = [f"{PREFIX}-{i:02d}" for i in range(25)] + ["other"]
    backend = FakeBackend(indexes=indexes)

    code = _cleanup_run([], backend=backend)
    status = json.loads(capsys.readouterr().out)

    assert code == cleanup.EXIT_OK
    assert len(status["matched"]) == 25
    assert f"{PREFIX}-24" in status["matched"]


def test_cleanup_keep_current_preserves_current_uid(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    corpus = tmp_path / "corpus"
    _seed_corpus(corpus)
    uid = cleanup.current_index_uid(load_config(), corpus)
    assert uid is not None
    backend = FakeBackend(indexes=[uid, f"{PREFIX}-old", "other"])

    code = _cleanup_run(["--apply", "--keep-current"], backend=backend, corpus_dir=corpus)
    status = json.loads(capsys.readouterr().out)

    assert code == cleanup.EXIT_OK
    assert status["kept"] == uid
    assert status["deleted"] == [f"{PREFIX}-old"]
    assert uid not in backend.deleted


def test_cleanup_refuses_empty_prefix(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    config = _overlay(tmp_path, {"memory": {"meilisearch": {"index_prefix": ""}}})

    code = _cleanup_run(["--config", config], backend=FakeBackend())
    status = json.loads(capsys.readouterr().out)

    assert code == cleanup.EXIT_REFUSED
    assert "拒绝运行" in status["reason"]
    assert "前缀" in status["reason"]


def test_cleanup_refuses_when_key_env_missing(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = _cleanup_run([], backend=FakeBackend(), env=_env(None))

    status = json.loads(capsys.readouterr().out)
    assert code == cleanup.EXIT_REFUSED
    assert "MEILI_MASTER_KEY" in status["reason"]


def test_cleanup_refuses_when_config_file_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = _cleanup_run(["--config", str(tmp_path / "missing.json")], backend=FakeBackend())

    status = json.loads(capsys.readouterr().out)
    assert code == cleanup.EXIT_REFUSED
    assert "拒绝运行" in status["reason"]

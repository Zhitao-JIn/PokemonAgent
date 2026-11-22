"""Meilisearch 服务的探活（probe）与前台启动（start）。

顶层 `run` 只写流程骨架；每类检查分别下沉到具名函数，外部系统（HTTP / 子进程 /
端口 / 时钟）全部经注入参数进入，测试可整体换成假实现。密钥只从环境变量读取，
任何输出都不含密钥值。

【流程图】

@startuml
start
:parse_args → load_config;
if (子命令) then (probe)
  :GET /health（无鉴权）;
  if (可达) then (是)
    :读密钥环境变量;
    if (已设置) then (是)
      :GET /version（Bearer）;
      :核对 pkgVersion;
      :输出一行 JSON + 退出码;
    else (否)
      :退出码 4;
    endif
  else (否)
    :退出码 2;
  endif
else (start)
  :二进制 → 版本 → 密钥 → loopback → 端口;
  if (检查通过) then (是)
    if (--dry-run) then (是)
      :打印命令与环境变量名;
    else (否)
      :前台启动子进程;
    endif
  else (否)
    :拒绝启动并说明原因;
  endif
endif
stop
@enduml

【数据流图】

@startuml
config.json --> load_config : --config 覆盖
load_config --> ServiceConfig : url / api_key_env / request_timeout_s
环境变量 --> ServiceConfig : 密钥（唯一取值处）
ServiceConfig --> probe : GET /health, GET /version
probe --> ProbeStatus : 一行 JSON（不含密钥值）
ServiceConfig --> start : StartPlan（含子进程 env）
StartPlan --> 子进程 : 5 个 MEILI_* 变量
@enduml
"""

from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pokemon_agent.settings import (  # noqa: E402
    ConfigFileError,
    ConfigValidationError,
    ResolvedConfig,
    load_config,
)

EXPECTED_VERSION = "1.55.0"
RUNBOOK = "docs/knowledge_recall/meilisearch_runbook.md"
MASTER_KEY_ENV = "MEILI_MASTER_KEY"
BINARY_ENV = "MEILISEARCH_BIN"
MIN_KEY_BYTES = 16
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost"})
CHILD_ENV_NAMES = (
    MASTER_KEY_ENV,
    "MEILI_ENV",
    "MEILI_NO_ANALYTICS",
    "MEILI_HTTP_ADDR",
    "MEILI_DB_PATH",
)
DEFAULT_DATA_DIR = Path.home() / ".pokemon_agent" / "meilisearch" / "data"

EXIT_OK = 0
EXIT_REFUSED = 1
EXIT_UNREACHABLE = 2
EXIT_VERSION_MISMATCH = 3
EXIT_AUTH = 4


class MeilisearchServiceError(Exception):
    """本脚本的失败根类型；不把外部模块的错误词汇透给调用方。"""


class ServiceRefusal(MeilisearchServiceError):
    """启动前检查不通过；消息可直接给人读。"""


class BackendCallError(MeilisearchServiceError):
    """HTTP 或子进程调用失败；由上层转成具名退出码。"""


class ServiceConfig(BaseModel):
    """脚本自用的连接参数（从生效配置投影出来的类型化形状）。"""

    url: str
    api_key_env: str
    request_timeout_s: float


class ProbeStatus(BaseModel):
    """probe 的一行 JSON 输出；刻意不含密钥值。"""

    url: str
    reachable: bool
    version: str | None
    api_key_env: str
    api_key_set: bool
    expected_version: str
    exit_code: int
    reason: str


class HealthResult(BaseModel):
    """GET /health 的类型化读数。"""

    reachable: bool
    status_code: int | None
    reason: str


class VersionEnvelope(BaseModel):
    """Meilisearch /version 响应在本脚本内的类型化形状。"""

    pkgVersion: str


class VersionResult(BaseModel):
    """GET /version 的类型化读数。"""

    status_code: int | None
    pkg_version: str | None
    reason: str


class LaunchRequest(BaseModel):
    """一次子进程调用：argv、可选的子进程环境、是否捕获输出。"""

    argv: list[str]
    env: dict[str, str] | None
    capture_output: bool


class LaunchResult(BaseModel):
    """一次子进程调用的类型化返回值。"""

    returncode: int
    stdout: str = ""
    stderr: str = ""


class StartPlan(BaseModel):
    """检查通过后产出的启动计划；env 含密钥，只用于执行，不用于打印。"""

    binary: str
    argv: list[str]
    env: dict[str, str]
    env_names: tuple[str, ...]
    http_addr: str
    data_dir: str


Launcher = Callable[[LaunchRequest], LaunchResult]
PortProbe = Callable[[str, int], bool]


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """解析子命令与选项；--config 可重复，后者胜。"""
    parser = argparse.ArgumentParser(description="Meilisearch 探活与前台启动")
    commands = parser.add_subparsers(dest="command", required=True)

    probe = commands.add_parser("probe", help="探活并核对版本")
    probe.add_argument("--config", action="append", type=Path)

    start = commands.add_parser("start", help="在前台启动 Meilisearch")
    start.add_argument("--binary", default=None, help="二进制路径，或设环境变量 MEILISEARCH_BIN")
    start.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    start.add_argument("--config", action="append", type=Path)
    start.add_argument("--dry-run", action="store_true")
    return parser.parse_args(argv)


def _service_config(resolved: ResolvedConfig) -> ServiceConfig:
    """从生效配置投影出脚本自用的连接参数。"""
    backend = resolved.config.memory.meilisearch
    return ServiceConfig(
        url=backend.url,
        api_key_env=backend.api_key_env,
        request_timeout_s=backend.request_timeout_s,
    )


def _client(
    config: ServiceConfig, transport: httpx.BaseTransport | None, *, key: str | None = None
) -> httpx.Client:
    """构造不受代理环境变量影响的 HTTP 客户端；密钥只进请求头。"""
    headers = {"Authorization": f"Bearer {key}"} if key else None
    return httpx.Client(
        base_url=config.url,
        headers=headers,
        timeout=config.request_timeout_s,
        transport=transport,
        trust_env=False,
    )


def _probe_health(config: ServiceConfig, transport: httpx.BaseTransport | None) -> HealthResult:
    """GET /health：连接失败 / 超时 / 非 2xx 一律归为不可达。"""
    try:
        with _client(config, transport) as client:
            response = client.get("/health")
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        return HealthResult(
            reachable=False,
            status_code=None,
            reason=f"健康检查连接失败：{type(exc).__name__}（服务未启动或地址不对）",
        )
    if not 200 <= response.status_code < 300:
        return HealthResult(
            reachable=False,
            status_code=response.status_code,
            reason=f"健康检查返回 HTTP {response.status_code}",
        )
    return HealthResult(reachable=True, status_code=response.status_code, reason="健康检查通过")


def _probe_version(
    config: ServiceConfig, key: str, transport: httpx.BaseTransport | None
) -> VersionResult:
    """GET /version：带 Bearer 鉴权；401/403 留给授权类退出码。"""
    try:
        with _client(config, transport, key=key) as client:
            response = client.get("/version")
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        return VersionResult(
            status_code=None,
            pkg_version=None,
            reason=f"版本查询连接失败：{type(exc).__name__}",
        )
    if response.status_code in (401, 403):
        return VersionResult(
            status_code=response.status_code,
            pkg_version=None,
            reason=f"密钥被服务拒绝（HTTP {response.status_code}），检查密钥是否与服务端一致",
        )
    if not 200 <= response.status_code < 300:
        return VersionResult(
            status_code=response.status_code,
            pkg_version=None,
            reason=f"版本查询返回 HTTP {response.status_code}",
        )
    try:
        envelope = VersionEnvelope.model_validate_json(response.content)
    except ValidationError as exc:
        return VersionResult(
            status_code=response.status_code,
            pkg_version=None,
            reason=f"版本响应缺少 pkgVersion 或格式不合法：{exc.error_count()} 处字段错误",
        )
    return VersionResult(
        status_code=response.status_code, pkg_version=envelope.pkgVersion, reason="版本查询通过"
    )


def _emit(status: ProbeStatus) -> None:
    """只输出一行 JSON；人能读的失败原因在 reason 字段里。"""
    print(status.model_dump_json())


def _probe(
    resolved: ResolvedConfig,
    *,
    transport: httpx.BaseTransport | None,
    environ: Mapping[str, str],
) -> int:
    """探活流程骨架：health → 密钥 → version → 版本核对。"""
    config = _service_config(resolved)
    key = (environ.get(config.api_key_env) or "").strip()
    status = ProbeStatus(
        url=config.url,
        reachable=False,
        version=None,
        api_key_env=config.api_key_env,
        api_key_set=bool(key),
        expected_version=EXPECTED_VERSION,
        exit_code=EXIT_OK,
        reason="",
    )

    # 步骤 1：无鉴权探活
    health = _probe_health(config, transport)
    if not health.reachable:
        status.exit_code = EXIT_UNREACHABLE
        status.reason = health.reason
        _emit(status)
        return status.exit_code
    status.reachable = True

    # 步骤 2：密钥存在性
    if not key:
        status.exit_code = EXIT_AUTH
        status.reason = f"环境变量 {config.api_key_env} 未设置或为空（见 {RUNBOOK}）"
        _emit(status)
        return status.exit_code

    # 步骤 3：带鉴权查版本
    version = _probe_version(config, key, transport)
    status.version = version.pkg_version
    if version.status_code in (401, 403):
        status.exit_code = EXIT_AUTH
    elif version.pkg_version is None:
        status.exit_code = EXIT_UNREACHABLE
    elif version.pkg_version != EXPECTED_VERSION:
        status.exit_code = EXIT_VERSION_MISMATCH
        status.reason = f"版本不符：服务为 {version.pkg_version}，要求 {EXPECTED_VERSION}"
    else:
        status.reason = f"服务可用，版本 {EXPECTED_VERSION} 符合"
    if not status.reason:
        status.reason = version.reason
    _emit(status)
    return status.exit_code


def _resolve_binary(args: argparse.Namespace, environ: Mapping[str, str]) -> Path:
    """确定二进制路径：--binary 优先，其次环境变量；都没有则指向运行说明。"""
    value = args.binary or environ.get(BINARY_ENV, "").strip()
    if not value:
        raise ServiceRefusal(
            f"未指定 Meilisearch 二进制：用 --binary 或设置 {BINARY_ENV}（见 {RUNBOOK}）"
        )
    return Path(value)


def _check_binary_exists(binary: Path) -> None:
    """二进制必须是一个存在的文件。"""
    if not binary.is_file():
        raise ServiceRefusal(f"二进制不存在：{binary}（见 {RUNBOOK}）")


def _check_binary_version(binary: Path, launcher: Launcher) -> None:
    """运行 <binary> --version，输出必须包含固定版本号。"""
    try:
        result = launcher(
            LaunchRequest(argv=[str(binary), "--version"], env=None, capture_output=True)
        )
    except (OSError, MeilisearchServiceError) as exc:
        raise ServiceRefusal(f"无法执行 <binary> --version：{exc}") from exc
    output = f"{result.stdout}\n{result.stderr}"
    if result.returncode != 0 or EXPECTED_VERSION not in output:
        raise ServiceRefusal(
            f"二进制版本不符：要求输出包含 {EXPECTED_VERSION}，实际退出码 "
            f"{result.returncode}、输出 {output.strip()[:120]!r}"
        )


def _resolve_key(resolved: ResolvedConfig, environ: Mapping[str, str]) -> str:
    """密钥只从配置指定的环境变量取；生产模式要求至少 16 字节。"""
    name = resolved.config.memory.meilisearch.api_key_env
    key = (environ.get(name) or "").strip()
    if not key:
        raise ServiceRefusal(f"环境变量 {name} 未设置或为空（见 {RUNBOOK}）")
    if len(key.encode("utf-8")) < MIN_KEY_BYTES:
        raise ServiceRefusal(f"环境变量 {name} 的密钥不足 {MIN_KEY_BYTES} 字节，拒绝启动")
    return key


def _check_listen_address(url: str) -> tuple[str, int]:
    """只许监听 loopback；端口必须显式写在 url 里。"""
    try:
        parsed = urlsplit(url)
        host, port = parsed.hostname, parsed.port
    except ValueError as exc:
        raise ServiceRefusal(f"配置里的 meilisearch.url 非法：{exc}") from exc
    if parsed.scheme not in ("http", "https"):
        raise ServiceRefusal(f"拒绝非 HTTP(S) 地址：{parsed.scheme}")
    if host not in LOOPBACK_HOSTS:
        raise ServiceRefusal(f"拒绝监听非 loopback 主机：{host}（只允许 127.0.0.1 或 localhost）")
    if port is None:
        raise ServiceRefusal(f"配置里的 meilisearch.url 未显式给出端口：{url}")
    return host, port


def _check_port_free(host: str, port: int, port_in_use: PortProbe) -> None:
    """端口已被占用则拒绝，避免两个服务实例并存。"""
    if port_in_use(host, port):
        raise ServiceRefusal(f"端口 {host}:{port} 已被占用，先停止已有服务再启动")


def _build_start_plan(
    args: argparse.Namespace,
    resolved: ResolvedConfig,
    *,
    launcher: Launcher,
    environ: Mapping[str, str],
    port_in_use: PortProbe,
) -> StartPlan:
    """按顺序跑完五项检查，产出可打印 / 可执行的启动计划。"""
    # 步骤 1：二进制位置与版本
    binary = _resolve_binary(args, environ)
    _check_binary_exists(binary)
    _check_binary_version(binary, launcher)
    # 步骤 2：密钥
    key = _resolve_key(resolved, environ)
    # 步骤 3：监听地址与端口
    config = _service_config(resolved)
    host, port = _check_listen_address(config.url)
    _check_port_free(host, port, port_in_use)
    # 步骤 4：子进程环境（值只在这里组装，不进任何输出）
    child_env = dict(environ)
    child_env.update(
        {
            MASTER_KEY_ENV: key,
            "MEILI_ENV": "production",
            "MEILI_NO_ANALYTICS": "true",
            "MEILI_HTTP_ADDR": f"{host}:{port}",
            "MEILI_DB_PATH": str(args.data_dir),
        }
    )
    return StartPlan(
        binary=str(binary),
        argv=[str(binary)],
        env=child_env,
        env_names=tuple(sorted(CHILD_ENV_NAMES)),
        http_addr=f"{host}:{port}",
        data_dir=str(args.data_dir),
    )


def _print_dry_run(plan: StartPlan) -> None:
    """只打印将要执行的命令与将设置的环境变量名，不打印任何值。"""
    print(f"命令：{subprocess.list2cmdline(plan.argv)}")
    print(f"将设置的环境变量名：{', '.join(plan.env_names)}")
    print("（dry-run：未启动子进程；环境变量的值不打印）")


def _start(
    args: argparse.Namespace,
    resolved: ResolvedConfig,
    *,
    launcher: Launcher,
    environ: Mapping[str, str],
    port_in_use: PortProbe,
    clock: Callable[[], float],
) -> int:
    """启动流程骨架：检查 → dry-run 打印或前台执行。"""
    try:
        plan = _build_start_plan(
            args, resolved, launcher=launcher, environ=environ, port_in_use=port_in_use
        )
    except ServiceRefusal as exc:
        print(f"拒绝启动：{exc}")
        return EXIT_REFUSED

    if args.dry_run:
        _print_dry_run(plan)
        return EXIT_OK

    before = clock()
    try:
        result = launcher(LaunchRequest(argv=plan.argv, env=plan.env, capture_output=False))
    except MeilisearchServiceError as exc:
        print(f"启动失败：{exc}")
        return EXIT_REFUSED
    elapsed = max(0.0, clock() - before)
    print(f"子进程已退出（退出码 {result.returncode}，运行 {elapsed:.1f}s）")
    return result.returncode


def default_launcher(request: LaunchRequest) -> LaunchResult:
    """真实子进程启动器：--version 捕获输出，前台运行不捕获。"""
    try:
        completed = subprocess.run(
            request.argv,
            env=request.env,
            capture_output=request.capture_output,
            text=True,
            check=False,
        )
    except OSError as exc:
        raise BackendCallError(f"无法启动子进程：{exc}") from exc
    return LaunchResult(
        returncode=completed.returncode,
        stdout=completed.stdout or "",
        stderr=completed.stderr or "",
    )


def default_port_in_use(host: str, port: int) -> bool:
    """真实端口探测：只连已校验过的 loopback 地址。"""
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def run(
    argv: Sequence[str] | None = None,
    *,
    transport: httpx.BaseTransport | None = None,
    launcher: Launcher = default_launcher,
    environ: Mapping[str, str] | None = None,
    port_in_use: PortProbe = default_port_in_use,
    clock: Callable[[], float] = time.monotonic,
) -> int:
    """顶层流程：解析 → 读配置 → 分派子命令。"""
    args = parse_args(argv)
    env: Mapping[str, str] = environ if environ is not None else os.environ
    try:
        resolved = load_config(args.config)
    except (ConfigFileError, ConfigValidationError) as exc:
        if args.command == "probe":
            _emit(
                ProbeStatus(
                    url="",
                    reachable=False,
                    version=None,
                    api_key_env="",
                    api_key_set=False,
                    expected_version=EXPECTED_VERSION,
                    exit_code=EXIT_UNREACHABLE,
                    reason=f"配置不可用：{exc}",
                )
            )
            return EXIT_UNREACHABLE
        print(f"配置不可用：{exc}")
        return EXIT_REFUSED
    if args.command == "probe":
        return _probe(resolved, transport=transport, environ=env)
    return _start(
        args,
        resolved,
        launcher=launcher,
        environ=env,
        port_in_use=port_in_use,
        clock=clock,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """入口只做装配：注入真实 HTTP、子进程、环境、端口与时钟。"""
    return run(
        argv,
        transport=None,
        launcher=default_launcher,
        environ=os.environ,
        port_in_use=default_port_in_use,
        clock=time.monotonic,
    )


if __name__ == "__main__":
    raise SystemExit(main())

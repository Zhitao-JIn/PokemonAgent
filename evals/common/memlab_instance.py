"""Per-attempt memlab process, optional knowledge import, event seeds and data export."""

import hashlib
import os
import secrets
import shutil
import stat
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import mkdtemp
from types import TracebackType

import yaml

from pokemon_agent.knowledge.atom_format import read_atom, sidecar_path
from pokemon_agent.mcpclient import McpClient, MemlabMcpTool, mcp_endpoint
from scripts.convert_memory_seeds import convert_seed, load_seed

from .eval_services import available_port, start_process, stop_process, wait_ready

_CLEANUP_RETRY_INTERVAL_S = 0.5
_CLEANUP_TIMEOUT_S = 20.0


class MemlabKnowledgeConfigurationError(RuntimeError):
    """Knowledge search cannot be configured in this evaluation process."""


class MemlabKnowledgeImportError(RuntimeError):
    """The service imported a different number of chunks than the atom count."""


class MemlabInstanceCleanupError(RuntimeError):
    """The instance directory remained locked after the cleanup deadline."""


@dataclass(frozen=True)
class MemlabInstance:
    url: str
    token: str
    data_root: Path


@contextmanager
def memlab_instance(
    base_config: Path,
    tmp_dir: Path,
    *,
    command: Sequence[str] = ("memlab",),
    seed: Path | None = None,
    export_memory_dir: Path | None = None,
    search_enabled: bool = False,
    knowledge_source: Path | None = None,
    knowledge_exclude_topics: Sequence[str] = (),
) -> Iterator[MemlabInstance]:
    """Start an isolated service, importing any selected atoms before yielding it."""
    assert knowledge_source is None or search_enabled, "knowledge_source requires search_enabled"
    if search_enabled and not os.getenv("MEMLAB_MEILI_MASTER_KEY"):
        raise MemlabKnowledgeConfigurationError("search requires MEMLAB_MEILI_MASTER_KEY")

    tmp_dir.mkdir(parents=True, exist_ok=True)
    root = Path(mkdtemp(prefix="memlab-", dir=tmp_dir)).resolve()
    try:
        port = available_port()
        data_root = root / "data"
        knowledge_dir = root / "knowledge"
        config = _instance_config(base_config, data_root, port)
        config["search"]["enabled"] = search_enabled
        if search_enabled:
            _configure_meilisearch(config["search"], base_config, command)
        atom_count = _prepare_knowledge(
            config["search"], knowledge_source, knowledge_dir, knowledge_exclude_topics
        )
        config_path = root / "service.yaml"
        config_path.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
        token = secrets.token_urlsafe(32)
        url = f"http://127.0.0.1:{port}"
        process = start_process(
            ["serve", "--config", str(config_path)],
            root / "memlab.log",
            {**os.environ, "MEMLAB_TOKEN": token},
            executable=list(command),
        )
        acquired = False
        try:
            wait_ready(process, url, require_ready=False)
            if atom_count is not None:
                _import_knowledge(knowledge_dir, atom_count, url, token)
            if seed is not None:
                _load_seed(seed, root / "seed", url, token)
            acquired = True
            yield MemlabInstance(url=url, token=token, data_root=data_root)
        finally:
            stop_process(process)
            if acquired and export_memory_dir is not None:
                shutil.copytree(data_root, export_memory_dir)
    finally:
        _remove_instance_directory(root)


def _remove_instance_directory(root: Path) -> None:
    """Retry locked instance files until the cleanup deadline."""
    deadline = time.monotonic() + _CLEANUP_TIMEOUT_S
    while True:
        try:
            shutil.rmtree(root, onerror=_retry_readonly_unlink)
            return
        except PermissionError as error:
            remaining = deadline - time.monotonic()
            if remaining > 0:
                time.sleep(min(_CLEANUP_RETRY_INTERVAL_S, remaining))
                if time.monotonic() < deadline:
                    continue
            raise MemlabInstanceCleanupError(f"Could not clean up {root}: {error}") from error


def _retry_readonly_unlink(
    operation: Callable[[str], None],
    path: str,
    error_info: tuple[type[BaseException], BaseException, TracebackType | None],
) -> None:
    """Clear a Windows read-only file attribute before retrying its unlink."""
    _, error, traceback = error_info
    if (
        operation is os.unlink
        and isinstance(error, PermissionError)
        and getattr(error, "winerror", None) == 5
    ):
        info = Path(path).lstat()
        if stat.S_ISREG(info.st_mode) and info.st_file_attributes & stat.FILE_ATTRIBUTE_READONLY:
            os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
            operation(path)
            return
    raise error.with_traceback(traceback)


def _instance_config(base_config: Path, data_root: Path, port: int) -> dict[str, dict | str]:
    """Read deployment settings and bind the service to its own loopback port and data root."""
    config = yaml.safe_load(base_config.read_text(encoding="utf-8"))
    config["server"].update(host="127.0.0.1", port=port)
    config["data_root"] = str(data_root)
    return config


def _prepare_knowledge(
    search: dict[str, object],
    source: Path | None,
    destination: Path,
    exclude_topics: Sequence[str],
) -> int | None:
    if source is None:
        return None
    count = _copy_knowledge(source, destination, exclude_topics)
    search["knowledge_index"] = _knowledge_index(destination)
    search.pop("semantic_ratio", None)
    return count


def _configure_meilisearch(
    search: dict[str, object], base_config: Path, command: Sequence[str]
) -> None:
    """Give an instance-owned Meilisearch its own port and resolve its binary."""
    configured = search.get("binary")
    binary = (base_config.parent / str(configured)).resolve() if configured else None
    if binary is None and (found := shutil.which("meilisearch")):
        binary = Path(found).resolve()
    if binary is None and (executable := shutil.which(command[0])):
        checkout = Path(executable).resolve().parent.parent.parent
        candidate = checkout / "tools" / "meilisearch" / "meilisearch.exe"
        if candidate.is_file():
            binary = candidate
    if binary is None:
        raise MemlabKnowledgeConfigurationError(
            "knowledge search needs a Meilisearch binary in search.binary or on PATH"
        )
    search.update(binary=str(binary), host="127.0.0.1", port=available_port(), manage_process=True)
    search.pop("data_dir", None)


def _copy_knowledge(source: Path, destination: Path, exclude_topics: Sequence[str]) -> int:
    destination.mkdir()
    count = 0
    for path in sorted(source.glob("*.md")):
        files = read_atom(path)
        if files.atom.topic in exclude_topics:
            continue
        (destination / path.name).write_bytes(files.markdown)
        sidecar_path(destination / path.name).write_bytes(files.sidecar)
        count += 1
    return count


def _knowledge_index(directory: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(directory.iterdir()):
        digest.update(path.name.encode("utf-8"))
        digest.update(path.read_bytes())
    return "knowledge-" + digest.hexdigest()[:12]


def _import_knowledge(source: Path, expected: int, url: str, token: str) -> None:
    client = McpClient(mcp_endpoint(url), 300, headers={"Authorization": f"Bearer {token}"})
    client.start()
    try:
        count = MemlabMcpTool(client).knowledge_import(str(source))
    finally:
        client.stop()
    if count != expected:
        raise MemlabKnowledgeImportError(
            f"memlab imported {count} knowledge chunks, expected {expected} atoms"
        )


def _load_seed(source: Path, converted: Path, url: str, token: str) -> None:
    convert_seed(source, converted)
    client = McpClient(mcp_endpoint(url), 60, headers={"Authorization": f"Bearer {token}"})
    client.start()
    try:
        load_seed(converted, MemlabMcpTool(client))
    finally:
        client.stop()

"""Per-attempt memlab process, event seed loading and data export."""

import os
import secrets
import shutil
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml

from pokemon_agent.mcpclient import McpClient, MemlabMcpTool, mcp_endpoint
from scripts.convert_memory_seeds import convert_seed, load_seed

from .eval_services import available_port, start_process, stop_process, wait_ready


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
) -> Iterator[MemlabInstance]:
    """Start a dedicated service and remove its owned temporary directory on exit."""
    tmp_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="memlab-", dir=tmp_dir) as directory:
        root = Path(directory).resolve()
        config = yaml.safe_load(base_config.read_text(encoding="utf-8"))
        port = available_port()
        data_root = root / "data"
        config["server"].update(host="127.0.0.1", port=port)
        config["data_root"] = str(data_root)
        config["search"]["enabled"] = False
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
            if seed is not None:
                _load_seed(seed, root / "seed", url, token)
            acquired = True
            yield MemlabInstance(url=url, token=token, data_root=data_root)
        finally:
            stop_process(process)
            if acquired and export_memory_dir is not None:
                shutil.copytree(data_root, export_memory_dir)


def _load_seed(source: Path, converted: Path, url: str, token: str) -> None:
    convert_seed(source, converted)
    client = McpClient(mcp_endpoint(url), 60, headers={"Authorization": f"Bearer {token}"})
    client.start()
    try:
        load_seed(converted, MemlabMcpTool(client))
    finally:
        client.stop()

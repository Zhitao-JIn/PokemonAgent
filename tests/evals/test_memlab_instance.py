"""An isolated evaluation starts a fake executable, exports data and cleans up."""

import hashlib
import os
import shutil
import stat
import sys
from pathlib import Path

import pytest
import yaml

import evals.common.memlab_instance as instance_module
from evals.common.memlab_instance import (
    MemlabInstanceCleanupError,
    MemlabKnowledgeConfigurationError,
    MemlabKnowledgeImportError,
    memlab_instance,
)
from evals.paths import REPO_ROOT
from pokemon_agent.knowledge.atom_format import parse_atom, sidecar_path

FAKE_SERVICE = """
import http.server
import json
import os
import sys
from pathlib import Path

import yaml

config = yaml.safe_load(Path(sys.argv[-1]).read_text(encoding="utf-8"))
assert sys.argv[1:3] == ["serve", "--config"]
assert os.environ.get("MEMLAB_TOKEN")
assert config["search"]["enabled"] is False
root = Path(config["data_root"])
root.mkdir()
(root / "fixture.txt").write_text("ready", encoding="utf-8")

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path == "/health" else 404)
        self.end_headers()
        self.wfile.write(json.dumps({"status": "ok", "knowledge": "disabled"}).encode())

server = http.server.HTTPServer((config["server"]["host"], config["server"]["port"]), Handler)
server.serve_forever()
"""


def test_sample_service_lifecycle_and_export(tmp_path: Path) -> None:
    executable = tmp_path / "fake_memlab.py"
    executable.write_text(FAKE_SERVICE, encoding="utf-8")
    parent = tmp_path / "owned"
    exported = tmp_path / "export"

    with memlab_instance(
        REPO_ROOT / "memlab_service.yaml",
        parent,
        command=(sys.executable, str(executable)),
        export_memory_dir=exported,
    ) as instance:
        assert instance.url.startswith("http://127.0.0.1:")
        assert instance.token
        assert instance.data_root.is_relative_to(parent)
        assert (instance.data_root / "fixture.txt").exists()

    assert (exported / "fixture.txt").read_text(encoding="utf-8") == "ready"
    assert not list(parent.iterdir())


def test_knowledge_source_requires_enabled_search(tmp_path: Path) -> None:
    with (
        pytest.raises(AssertionError, match="knowledge_source requires search_enabled"),
        memlab_instance(REPO_ROOT / "memlab_service.yaml", tmp_path, knowledge_source=tmp_path),
    ):
        pytest.fail("configuration must be rejected before startup")


def test_enabled_search_requires_meilisearch_master_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MEMLAB_MEILI_MASTER_KEY", raising=False)

    with (
        pytest.raises(MemlabKnowledgeConfigurationError, match="MEMLAB_MEILI_MASTER_KEY"),
        memlab_instance(REPO_ROOT / "memlab_service.yaml", tmp_path, search_enabled=True),
    ):
        pytest.fail("configuration must be rejected before startup")


@pytest.mark.parametrize("reported_count", [1, 2])
def test_instance_imports_only_the_selected_atom_pairs_after_startup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reported_count: int
) -> None:
    original = REPO_ROOT / "memory" / "knowledge_memory"
    kept = sorted(original.glob("*.md"))[0]
    excluded = next(
        path
        for path in sorted(original.glob("*.md"))
        if parse_atom(path).topic != parse_atom(kept).topic
    )
    source = tmp_path / "source"
    source.mkdir()
    for path in (kept, excluded):
        shutil.copyfile(path, source / path.name)
        shutil.copyfile(sidecar_path(path), source / sidecar_path(path).name)
    file_names = sorted((kept.name, sidecar_path(kept).name))
    digest = hashlib.sha256(
        b"".join(name.encode("utf-8") + (source / name).read_bytes() for name in file_names)
    ).hexdigest()
    executable = tmp_path / "fake_memlab.py"
    executable.write_text(
        FAKE_SERVICE.replace(
            'assert config["search"]["enabled"] is False',
            'assert config["search"]["enabled"] is True\n'
            'assert os.environ.get("MEMLAB_MEILI_MASTER_KEY") == "test-key"',
        ),
        encoding="utf-8",
    )
    base_config = tmp_path / "base.yaml"
    base = yaml.safe_load((REPO_ROOT / "memlab_service.yaml").read_text(encoding="utf-8"))
    base["search"].update(binary=executable.name, data_dir="shared", semantic_ratio=0.1)
    base_config.write_text(yaml.safe_dump(base), encoding="utf-8")
    imports: list[Path] = []

    class Client:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        def start(self) -> None:
            pass

        def stop(self) -> None:
            pass

        def call_tool_sync(self, name, arguments):
            assert name == "knowledge_import"
            directory = Path(arguments["source_dir"])
            imports.append(directory)
            assert (directory.parent / "data" / "fixture.txt").is_file()
            assert sorted(path.name for path in directory.iterdir()) == file_names
            assert all(
                (directory / name).read_bytes() == (source / name).read_bytes()
                for name in file_names
            )
            config_text = (directory.parent / "service.yaml").read_text(encoding="utf-8")
            config = yaml.safe_load(config_text)
            assert config["search"]["knowledge_index"] == f"knowledge-{digest[:12]}"
            assert config["search"]["binary"] == str(executable)
            assert config["search"]["host"] == "127.0.0.1"
            assert config["search"]["manage_process"] is True
            assert "data_dir" not in config["search"]
            assert "semantic_ratio" not in config["search"]
            assert "test-key" not in config_text
            return {"count": reported_count}

    monkeypatch.setenv("MEMLAB_MEILI_MASTER_KEY", "test-key")
    monkeypatch.setattr(instance_module, "McpClient", Client)

    context = memlab_instance(
        base_config,
        tmp_path / "owned",
        command=(sys.executable, str(executable)),
        search_enabled=True,
        knowledge_source=source,
        knowledge_exclude_topics=(parse_atom(excluded).topic,),
    )
    if reported_count == 1:
        with context as instance:
            assert imports == [instance.data_root.parent / "knowledge"]
    else:
        with (
            pytest.raises(
                MemlabKnowledgeImportError, match="imported 2 knowledge chunks, expected 1"
            ),
            context,
        ):
            pytest.fail("partial knowledge startup must not yield")
    assert len(imports) == 1


def test_instance_cleanup_retries_two_permission_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    executable = tmp_path / "fake_memlab.py"
    executable.write_text(FAKE_SERVICE, encoding="utf-8")
    parent = tmp_path / "owned"
    original_rmtree = shutil.rmtree
    attempts: list[Path] = []

    def intermittently_locked(directory: Path, *, onerror) -> None:
        attempts.append(directory)
        if len(attempts) <= 2:
            raise PermissionError("file temporarily locked")
        original_rmtree(directory, onerror=onerror)

    monkeypatch.setattr(shutil, "rmtree", intermittently_locked)
    monkeypatch.setattr(instance_module, "_CLEANUP_RETRY_INTERVAL_S", 0.001)

    with memlab_instance(
        REPO_ROOT / "memlab_service.yaml", parent, command=(sys.executable, str(executable))
    ) as instance:
        root = instance.data_root.parent
        if os.name == "nt":
            (instance.data_root / "fixture.txt").chmod(stat.S_IREAD)

    assert attempts == [root, root, root]
    assert not list(parent.iterdir())


def test_instance_cleanup_reports_the_last_permission_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    executable = tmp_path / "fake_memlab.py"
    executable.write_text(FAKE_SERVICE, encoding="utf-8")
    parent = tmp_path / "owned"
    errors: list[PermissionError] = []

    def permanently_locked(directory: Path, *, onerror) -> None:
        error = PermissionError(f"file still locked on attempt {len(errors) + 1}: {directory}")
        errors.append(error)
        raise error

    monkeypatch.setattr(shutil, "rmtree", permanently_locked)
    monkeypatch.setattr(instance_module, "_CLEANUP_RETRY_INTERVAL_S", 0.001)
    monkeypatch.setattr(instance_module, "_CLEANUP_TIMEOUT_S", 0.02)

    with (
        pytest.raises(MemlabInstanceCleanupError) as raised,
        memlab_instance(
            REPO_ROOT / "memlab_service.yaml", parent, command=(sys.executable, str(executable))
        ) as instance,
    ):
        root = instance.data_root.parent

    assert root.is_dir()
    assert str(root) in str(raised.value)
    assert str(errors[-1]) in str(raised.value)
    assert raised.value.__cause__ is errors[-1]

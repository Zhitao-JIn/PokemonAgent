"""An isolated evaluation starts a fake executable, exports data and cleans up."""

import sys
from pathlib import Path

from evals.common.memlab_instance import memlab_instance
from evals.paths import REPO_ROOT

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

"""Exercise the same v3 contracts against the fake and enabled live service."""

import os
from pathlib import Path
from tempfile import mkdtemp

import pytest
from _harness_fixtures.memlab import FakeMemlabMcpTool

from scripts.memlab_bench import ROOT, StopLiveRun, live_remote

SCOPE = "campaign/c/run/r/episode/e"


@pytest.fixture(params=("fake", "live"))
def remote(request):
    if request.param == "fake":
        yield FakeMemlabMcpTool([SCOPE])
        return
    if os.getenv("MEMLAB_LIVE") != "1":
        pytest.skip("MEMLAB_LIVE=1 enables the live MCP contract")
    root = ROOT / "930-live"
    root.mkdir(parents=True, exist_ok=True)
    try:
        with live_remote(Path(mkdtemp(prefix="contract-", dir=root))) as (tool, _data):
            yield tool
    except StopLiveRun as error:
        pytest.exit(str(error), returncode=2)

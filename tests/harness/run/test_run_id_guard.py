"""Starting a run does not consult the legacy run-id guard."""

from pathlib import Path

import pytest
from _harness_fixtures.harness import GOAL, build_fake


def test_run_start_does_not_consult_legacy_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = build_fake(tmp_path, run_id="r1")

    def unexpected(_request: object) -> None:
        pytest.fail("run start queried legacy memory")

    monkeypatch.setattr(fake.memory, "run_exists", unexpected)

    fake.harness.run("r1", [GOAL])

    assert {run.run_id for run in fake.memory.runs} == {"r1"}

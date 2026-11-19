"""Show that M12 current-prompt rendering uses the local recording provider."""

from __future__ import annotations

import json
from importlib import import_module
from pathlib import Path

from evals.common.node_rerender import render_m12


def test_m12_rerender_captures_current_prompt_without_a_network_call(tmp_path: Path) -> None:
    source = Path(__file__).parent / "node_fixtures/m12_case.json"
    case = json.loads(source.read_text(encoding="utf-8"))
    case_path = tmp_path / "m12_case.json"
    case_path.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")

    rendered = render_m12(case_path)
    version_dir = (
        Path(__file__).resolve().parents[2] / "pokemon_agent/prompt/tasks/decide_action/v20"
    )
    meta = json.loads((version_dir / "meta.json").read_text(encoding="utf-8"))
    version_hash = import_module("pokemon_agent.prompt.meta").version_hash

    assert rendered.task == "decide_action"
    assert rendered.version == "v20"
    assert rendered.hash == meta["hash"] == version_hash(version_dir)
    assert "visible_grass" in rendered.text
    assert rendered.raw == '{"action":"a"}'
    assert rendered.keys

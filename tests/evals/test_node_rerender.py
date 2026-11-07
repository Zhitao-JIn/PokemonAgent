"""Show that M12 current-prompt rendering uses the local recording provider."""

from __future__ import annotations

import json
from pathlib import Path

from evals.common.node_rerender import render_m12
from evals.common.node_scan_config import PROJECT_ROOT


def test_m12_rerender_captures_current_prompt_without_a_network_call(tmp_path: Path) -> None:
    source = PROJECT_ROOT / "evals/choose_single_node/case.json"
    case = json.loads(source.read_text(encoding="utf-8"))
    case_path = tmp_path / "m12_case.json"
    case_path.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")

    rendered = render_m12(case_path)

    assert rendered.task == "decide_action"
    assert rendered.version == "v19"
    assert rendered.hash == "e9bb51f7c6b2151600fbed30ce0f201a5b50904f293e3780be370e82294573fc"
    assert "visible_grass" in rendered.text
    assert rendered.raw == '{"action":"a"}'
    assert rendered.keys

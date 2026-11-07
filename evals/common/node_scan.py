"""Scan the 871 baseline traces and write a deterministic single-node summary."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime

from .node_scan_config import PROJECT_ROOT
from .node_scan_report import _build_report, _markdown


def main() -> int:
    """Run the baseline scan and write its JSON detail and Markdown summary."""
    report = _build_report()
    parent = PROJECT_ROOT / ".tmp" / "node_set"
    parent.mkdir(parents=True, exist_ok=True)
    output = parent / f"scan_{datetime.now(UTC).strftime('%Y%m%dT%H%M%S.%fZ')}"
    output.mkdir(exist_ok=False)
    payload = json.dumps(
        report.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, indent=2
    )
    (output / "details.json").write_text(payload + "\n", encoding="utf-8")
    (output / "summary.md").write_text(_markdown(report), encoding="utf-8")
    print(f"[node-scan] wrote {output.as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Render a directory-only selection prompt without loading record details."""

import json
from pathlib import Path

from ...interfaces.assembly import Compose
from .params import SelectExpansionParams


def assemble(params: SelectExpansionParams, compose: Compose) -> str:
    """Append the current purpose, situation, catalog, and remaining budget to fixed rules."""
    del compose
    rules = Path(__file__).with_name("prompt.md").read_text(encoding="utf-8")
    catalog = [entry.model_dump(mode="json") for entry in params.catalog]
    return "\n\n".join(
        (
            rules,
            "## Purpose\n" + params.purpose,
            "## Situation\n" + (params.situation or "(not available)"),
            "## Directory\n" + json.dumps(catalog, ensure_ascii=False, indent=2),
            "## Selection state\n"
            + json.dumps(
                {
                    "expanded": params.expanded,
                    "rounds_left": params.rounds_left,
                    "max_ids": params.max_ids,
                },
                ensure_ascii=False,
            ),
        )
    )

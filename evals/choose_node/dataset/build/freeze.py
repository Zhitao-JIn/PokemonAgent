"""Freeze reviewed choose candidates into the pilot dataset (read-only on traces)."""

from __future__ import annotations

from pathlib import Path

from evals.common.node_freeze import freeze_node

DATASET_DIR = Path(__file__).resolve().parents[1]


def freeze() -> None:
    """Write confirmed choose cases and the manifest next to the loader."""
    manifest = freeze_node("choose", DATASET_DIR)
    print(f"choose_node frozen: {manifest['count']} cases, gaps={manifest['gaps']}")


if __name__ == "__main__":
    freeze()

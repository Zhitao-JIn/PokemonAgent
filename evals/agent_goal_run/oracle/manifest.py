from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

EXPECTED_BEDROOM_SHA256 = "95b2cabd5b83d7d6922f4504f6602bd4d121de146b34c1a59db13c8a8a977158"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hashes_match(first: bytes, second: bytes) -> bool:
    return sha256_bytes(first) == sha256_bytes(second)


def manifest_record(
    *,
    name: str,
    filename: str,
    data: bytes,
    map_id: int,
    x: int,
    y: int,
    party: list[dict[str, Any]],
    bag: list[dict[str, Any]],
    money: int,
    d74e: int,
    oracle: str,
    step: int,
) -> dict[str, Any]:
    return {
        "name": name,
        "filename": filename,
        "sha256": sha256_bytes(data),
        "map_id": map_id,
        "x": x,
        "y": y,
        "party": party,
        "bag": bag,
        "money": money,
        "D74E": f"0x{d74e:02X}",
        "oracle": oracle,
        "step": step,
    }


def write_manifest(path: Path, records: list[dict[str, Any]]) -> None:
    path.write_text(
        json.dumps({"states": records}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

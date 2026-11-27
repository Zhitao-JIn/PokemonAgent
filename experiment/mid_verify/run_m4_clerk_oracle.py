"""Run the full M4 oracle with the non-parcel clerk check as its first action."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from experiment.mid_verify.continue_m3_m4 import OUT, m4  # noqa: E402


def main() -> None:
    result = m4(include_clerk_check=True)
    path = OUT / "m4_clerk_oracle.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "predicate_passed": result["predicate_passed"],
                "clerk_scene": result["clerk_nonparcel_check"]["frame"]["scene"],
                "clerk_dialog": result["clerk_nonparcel_check"]["interaction"]["dialog"],
                "clerk_D74E": result["clerk_nonparcel_check"]["D74E"],
                "item70": result["clerk_nonparcel_check"]["item70_present"],
                "final": result["final"],
                "counts": result["counts"],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()

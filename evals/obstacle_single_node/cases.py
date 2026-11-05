"""三个 obstacle 冻结样本的统一形状：pallet 两份 prompt，poison 一份 prompt 加图片。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

CASE_FILE = Path(__file__).with_name("case.json")
CASES_DIR = Path(__file__).with_name("cases")

BASELINE = "baseline"
GUIDANCE = "guidance"


class ObstacleCase(BaseModel):
    """一个冻结 obstacle 样本：动作空间、输入、判据一次给全。"""

    case_id: str = Field(description="样本名，与文件名里的 case_id 一致")
    scene: str = Field(description="脚本场景，决定 `script_entries(scene)`")
    keys: list[str] = Field(description="当时可用的基础按键")
    images: list[str] = Field(default_factory=list, description="data URI，原样发给模型")
    prompts: dict[str, str] = Field(description="处理组 -> 冻结 prompt")
    expected: dict[str, Any] = Field(description="判据，交给 `ExpectedAction`")
    model: str = Field(description="产生该样本的型号")
    task_description: str = Field(description="一句话任务描述，不含答案")


def _load(path: Path) -> ObstacleCase:
    """读一个冻结文件并折成统一形状。

    pallet 存 `baseline_prompt` / `guidance_prompt` 两份，没有图片（沿用 `run.py`
    的 `images=[]`）；poison 存单份 `prompt` 与 data URI 图片，型号在 `source.model`。
    """
    raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    prompts: dict[str, str] = {BASELINE: raw.get("baseline_prompt") or raw["prompt"]}
    if "guidance_prompt" in raw:
        prompts[GUIDANCE] = raw["guidance_prompt"]
    return ObstacleCase(
        case_id=raw["case_id"],
        scene=raw["scene"],
        keys=raw["keys"],
        images=list(raw.get("images", [])),
        prompts=prompts,
        expected=raw["expected"],
        model=raw.get("model") or raw["source"]["model"],
        task_description=raw["task_description"],
    )


def load_cases() -> list[ObstacleCase]:
    """按 `case.json`、再按 `cases/*.json` 的文件名顺序读全部冻结样本。"""
    return [_load(CASE_FILE), *(_load(path) for path in sorted(CASES_DIR.glob("*.json")))]

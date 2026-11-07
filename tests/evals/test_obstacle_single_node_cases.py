"""三个 obstacle 冻结 case 的数据契约：prompt/图片字节不变、keys 来自 prompt、判据可评分。

哈希是 CP1 改动前从 `main`（494a057）的 case 文件算出并写死在这里的：冻结字段的
JSON 字符串值按 UTF-8 编码后取 SHA-256，图片逐张取。任何字节变化都会让这条测试失败。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from evals.obstacle_single_node.scorer import SUPPORTED_KINDS

CASE_ROOT = Path(__file__).resolve().parents[2] / "evals" / "obstacle_single_node"

CASE_FILES = {
    "pallet_town_no_matching_exit_obstacle": "case.json",
    "mid_poison_repeated_choose": "cases/mid_poison_repeated_choose.json",
    "mid_poison_counter_interaction": "cases/mid_poison_counter_interaction.json",
    "short_knowledge_door_transition_t3_choose_exit_required": (
        "cases/short_knowledge_door_transition_t3_choose_exit_required.json"
    ),
}

FROZEN = {
    "pallet_town_no_matching_exit_obstacle": {
        "baseline_prompt": "95a051cfe99f8c7feaca5015e2bddf5cbb316dc642f8d1e3170f20d4fc11174f",
        "guidance_prompt": "29b8ec61757d485a6a48bd0460711a2e1b941d02dbe71cb1bdd82c879903c68a",
        "images": [],
    },
    "mid_poison_repeated_choose": {
        "prompt": "13ecee857d057dc1b854976f9c295e474379a42cb44fff4d2ee4e9955ee5578f",
        "images": [
            "9efc2aa19bae7fb6994517a2668b50a491d05682566b617dc4fd5f94f92e7ede",
            "ea5c17d143d98306e011a62f024fbd87fff24c2bbd22af7e21cd2c964320fbf6",
            "c63316d5572fa0a1e8b9ca7bde5b05ce99165632e8482febbeabf899d935c463",
            "ea5c17d143d98306e011a62f024fbd87fff24c2bbd22af7e21cd2c964320fbf6",
            "c63316d5572fa0a1e8b9ca7bde5b05ce99165632e8482febbeabf899d935c463",
            "9bd8cbb604b2da8bae5bdb759864ff07505e665a87e188a26b9f002925fd65f7",
            "c63316d5572fa0a1e8b9ca7bde5b05ce99165632e8482febbeabf899d935c463",
            "e6cc093a381ffa340cba812a2dc43734ae466f49c355d3a582357adc59c913a3",
        ],
    },
    "mid_poison_counter_interaction": {
        "prompt": "d58a40f1d18614a0257cd03d6f288267e3b7f8ca1532220708d8a9f60df14a61",
        "images": [
            "9efc2aa19bae7fb6994517a2668b50a491d05682566b617dc4fd5f94f92e7ede",
            "ea5c17d143d98306e011a62f024fbd87fff24c2bbd22af7e21cd2c964320fbf6",
            "c63316d5572fa0a1e8b9ca7bde5b05ce99165632e8482febbeabf899d935c463",
        ],
    },
    "short_knowledge_door_transition_t3_choose_exit_required": {
        "prompt": "e8bea4fbaddfc11afb7458a93f59fbbec5d786ab6ac0b428d421c5770556b892",
        "images": [],
    },
}

SCENES = {
    "pallet_town_no_matching_exit_obstacle": "walk",
    "mid_poison_repeated_choose": "shop",
    "mid_poison_counter_interaction": "shop",
    "short_knowledge_door_transition_t3_choose_exit_required": "walk",
}


def _load(case_id: str) -> dict[str, object]:
    """按 case id 读冻结文件。"""
    return json.loads((CASE_ROOT / CASE_FILES[case_id]).read_text(encoding="utf-8"))


def _digest(text: str) -> str:
    """冻结值按 UTF-8 字节取 SHA-256。"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@pytest.mark.parametrize("case_id", sorted(CASE_FILES))
def test_frozen_prompts_and_images_keep_their_bytes(case_id: str) -> None:
    """prompt / baseline_prompt / guidance_prompt / images 的字节与改动前一致。"""
    case = _load(case_id)

    for field, frozen in FROZEN[case_id].items():
        if field == "images":
            assert [_digest(image) for image in case.get("images", [])] == frozen
        else:
            assert _digest(case[field]) == frozen


@pytest.mark.parametrize(
    "case_id", ["mid_poison_repeated_choose", "mid_poison_counter_interaction"]
)
def test_poison_keys_match_the_prompt_basic_key_line(case_id: str) -> None:
    """写入的 `keys` 与 prompt“基础按键：”下一行的逗号列表一致。"""
    case = _load(case_id)
    lines = case["prompt"].split("\n")
    index = next(i for i, line in enumerate(lines) if line.startswith("基础按键："))
    listed = [name.strip() for name in lines[index + 1].split(",")]

    assert case["keys"] == listed
    assert case["keys"]


@pytest.mark.parametrize("case_id", sorted(CASE_FILES))
def test_every_case_declares_a_supported_expected_kind_and_its_scene(case_id: str) -> None:
    """`expected.kind` 在评分器支持集合里，`scene` 与脚本集合的来源一致。"""
    case = _load(case_id)

    assert case["expected"]["kind"] in SUPPORTED_KINDS
    assert case["scene"] == SCENES[case_id]

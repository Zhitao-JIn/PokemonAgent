"""cases.py 的加载契约：四个冻结样本、场景脚本非空、处理组与图片按文件内容给出。"""

from __future__ import annotations

import pytest

from evals.obstacle_single_node.cases import load_cases
from pokemon_agent.world.scripts.catalog import script_entries

CASE_IDS = [
    "pallet_town_no_matching_exit_obstacle",
    "mid_poison_counter_interaction",
    "mid_poison_repeated_choose",
    "short_knowledge_door_transition_t3_choose_exit_required",
]


def test_loader_reads_all_four_frozen_cases_in_file_order() -> None:
    """`case.json` 在前，`cases/*.json` 按文件名顺序，共四个。"""
    assert [case.case_id for case in load_cases()] == CASE_IDS


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_each_case_has_a_scene_with_scripts(case_id: str) -> None:
    """场景名非空，且能查到脚本集合——否则 chooser 的动作空间不完整。"""
    case = next(case for case in load_cases() if case.case_id == case_id)

    assert case.scene
    assert script_entries(case.scene)


def test_only_pallet_has_a_guidance_arm() -> None:
    """pallet 存两份 prompt，其余冻结样本只有 baseline。"""
    by_id = {case.case_id: case for case in load_cases()}

    assert set(by_id["pallet_town_no_matching_exit_obstacle"].prompts) == {"baseline", "guidance"}
    assert set(by_id["mid_poison_repeated_choose"].prompts) == {"baseline"}
    assert set(by_id["mid_poison_counter_interaction"].prompts) == {"baseline"}
    assert set(by_id["short_knowledge_door_transition_t3_choose_exit_required"].prompts) == {
        "baseline"
    }


def test_images_and_model_come_from_each_files_own_layout() -> None:
    """pallet 没有图片且型号在顶层；poison 的图片是 data URI，型号在 `source.model`。"""
    by_id = {case.case_id: case for case in load_cases()}

    assert by_id["pallet_town_no_matching_exit_obstacle"].images == []
    assert len(by_id["mid_poison_repeated_choose"].images) == 8
    assert len(by_id["mid_poison_counter_interaction"].images) == 3
    assert all(case.model == "deepseek-flash" for case in by_id.values())

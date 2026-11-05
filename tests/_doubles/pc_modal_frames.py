"""CP0 冻结帧：PC 覆盖对话取证用到的原始 20×18 tile 缓冲。

来源：钉死存档 `evals/agent_goal_run/dataset/v20261103_mid_composition/states/`
`mid_pc_deposit_then_capture.state` 在 `assets/rom` 上加按键取帧
（脚本 `scripts/pc_modal_probe.py`）；`mart_buy_menu` 与 `battle_menu` 来自
`experiment/experiment_states/knowledge/` 下的存档。行数据是 `wTileMap` 原样字节，
没有经过「渲染成文字再编码」的往返。

用法：

    from _doubles.pc_modal_frames import frame_of, memory_of

    text = frame_of("bill_deposit_result")
"""

from __future__ import annotations

from pokemon_agent.world.interface import ScreenText
from pokemon_agent.world.ram import SCREEN_COLS, W_TILEMAP
from pokemon_agent.world.screen_text import W_IS_IN_BATTLE, read_screen_text

ROW_BYTES = SCREEN_COLS


class FrozenMemory:
    """按地址取字节的假内存：只有屏幕缓冲与战斗标志，其余为 0。"""

    def __init__(self, rows: tuple[str, ...], *, in_battle: bool) -> None:
        self._bytes: dict[int, int] = {W_IS_IN_BATTLE: int(in_battle)}
        for r, row in enumerate(rows):
            tiles = bytes.fromhex(row)
            assert len(tiles) == ROW_BYTES, f"row {r} is {len(tiles)} bytes"
            for c, tile in enumerate(tiles):
                self._bytes[W_TILEMAP + r * ROW_BYTES + c] = tile

    def __getitem__(self, address: int) -> int:
        return self._bytes.get(address, 0)


FRAMES: dict[str, tuple[str, ...]] = {
    "pc_main_menu_clean": (
        "797a7a7a7a7a7a7a7a7a7a7a7a7a7a7b00000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c00000000",
        "7ced928e8c848e8d84bd7f8f827f7f7c00000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c00000000",
        "7c7f918483bd7f8f827f7f7f7f7f7f7c00000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c00000000",
        "7c7f8f918e85e88e808abd7f8f827f7c00000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c00000000",
        "7c7f8b8e867f8e85857f7f7f7f7f7f7c00000000",
        "7d7a7a7a7a7a7a7a7a7a7a7a7a7a7a7e00000000",
        "010b010b010b010b010b00000000000000000000",
        "111b111b111b111b111b00000000000000000000",
        "010b010b010b2021202100000000000000000000",
        "111b111b111b3031303100000000000000000000",
        "010b010b010b2223222300000000000000000000",
        "111b111b111b3233323300000000000000000000",
        "0000000000000000000000000000000000000000",
        "0000000000000000000000000000000000000000",
    ),
    "pc_item_menu": (
        "797a7a7a7a7a7a7a7a7a7a7a7a7a7a7b00000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c00000000",
        "7ced96889387839180967f8893848c7c00000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c00000000",
        "7c7f83848f8e9288937f8893848c7f7c00000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c00000000",
        "7c7f938e92927f8893848c7f7f7f7f7c00000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c00000000",
        "7c7f8b8e867f8e85857f7f7f7f7f7f7c00000000",
        "7d7a7a7a7a7a7a7a7a7a7a7a7a7a7a7e00000000",
        "010b010b010b010b010b00000000000000000000",
        "111b111b111b111b111b00000000000000000000",
        "797a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7b",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7c96a7a0b37fa3ae7fb8aeb47fb6a0adb37f7f7c",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7cb3ae7fa3aee67f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7d7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7e",
    ),
    "pc_item_list": (
        "797a7a7a7a7a7a7a7a7a7a7a7a7a7a7b00000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c00000000",
        "7cec9688797a7a7a7a7a7a7a7a7a7a7a7a7a7a7b",
        "7c7f7f7f7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7c7f83847ced8f8e93888e8d7f7f7f7f7f7f7f7c",
        "7c7f7f7f7c7f7f7f7f7f7f7f7f7ff17ff77f7f7c",
        "7c7f938e7c7f82808d82848b7f7f7f7f7f7f7f7c",
        "7c7f7f7f7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7c7f8b8e7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7d7a7a7a7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "010b010b7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "111b111b7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "797a7a7a7d7a7a7a7a7a7a7a7a7a7a7a7a7a7a7e",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7c96a7a0b37fa3ae7fb8aeb47fb6a0adb37f7f7c",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7cb3ae7fb6a8b3a7a3b1a0b6e67f7f7f7f7f7f7c",
        "7d7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7e",
    ),
    "pc_quantity_box": (
        "797a7a7a7a7a7a7a7a7a7a7a7a7a7a7b00000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c00000000",
        "7cec9688797a7a7a7a7a7a7a7a7a7a7a7a7a7a7b",
        "7c7f7f7f7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7c7f83847cec8f8e93888e8d7f7f7f7f7f7f7f7c",
        "7c7f7f7f7c7f7f7f7f7f7f7f7f7ff17ff77f7f7c",
        "7c7f938e7c7f82808d82848b7f7f7f7f7f7f7f7c",
        "7c7f7f7f7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7c7f8b8e7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7d7a7a7a7c7f7f7f7f7f7f7f7f7f7f797a7a7a7b",
        "010b010b7c7f7f7f7f7f7f7f7f7f7f7cf1f6f77c",
        "111b111b7c7f7f7f7f7f7f7f7f7f7f7d7a7a7a7e",
        "797a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7b",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7c87aeb67faca0adb8e67f7f7f7f7f7f7f7f7f7c",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7d7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7e",
    ),
    "bill_menu": (
        "797a7a7a7a7a7a7a7a7a7a7a7a7b000000000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7c000000000000",
        "7ced96889387839180967fe1e27c000000000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7c000000000000",
        "7c7f83848f8e9288937fe1e27f7c000000000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7c000000000000",
        "7c7f91848b848092847fe1e27f7c000000000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7c000000000000",
        "7c7f8287808d86847f818e977f7c000000000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7c000000000000",
        "7c7f9284847f9880e77f7f7f7f7c000000000000",
        "7d7a7a7a7a7a7a7a7a7a7a7a7a7e000000000000",
        "797a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7b",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7c96a7a0b3e67f7f7f797a7a7a7a7a7a7a7a7a7b",
        "7c7f7f7f7f7f7f7f7f7c7f7f7f7f7f7f7f7f7f7c",
        "7c7f7f7f7f7f7f7f7f7c818e977f8daee87ff77c",
        "7d7a7a7a7a7a7a7a7a7d7a7a7a7a7a7a7a7a7a7e",
    ),
    "bill_party_list": (
        "797a7a7a7a7a7a7a7a7a7a7a7a7b000000000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7c000000000000",
        "7c7f9688797a7a7a7a7a7a7a7a7a7a7a7a7a7a7b",
        "7c7f7f7f7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7cec83847ced81948b8180928094917f7f7f7f7c",
        "7c7f7f7f7c7f7f7f7f7f7f7f7f7f6ef7f67f7f7c",
        "7c7f91847c7f8f88838684987f7f7f7f7f7f7f7c",
        "7c7f7f7f7c7f7f7f7f7f7f7f7f7f6efb7f7f7f7c",
        "7c7f82877c7f9384808cf87f7f7f7f7f7f7f7f7c",
        "7c7f7f7f7c7f7f7f7f7f7f7f7f7f6ef7f67f7f7c",
        "7c7f92847c7f9384808cf97f7f7f7f7f7f7f7f7c",
        "7d7a7a7a7c7f7f7f7f7f7f7f7f7f6ef7f67f7f7c",
        "797a7a7a7d7a7a7a7a7a7a7a7a7a7a7a7a7a7a7e",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7c96a7a0b3e67f7f7f797a7a7a7a7a7a7a7a7a7b",
        "7c7f7f7f7f7f7f7f7f7c7f7f7f7f7f7f7f7f7f7c",
        "7c7f7f7f7f7f7f7f7f7c818e977f8daee87ff77c",
        "7d7a7a7a7a7a7a7a7a7d7a7a7a7a7a7a7a7a7a7e",
    ),
    "bill_deposit_result": (
        "797a7a7a7a7a7a7a7a7a7a7a7a7b000000000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7c000000000000",
        "7c7f9688797a7a7a7a7a7a7a7a7a7a7a7a7a7a7b",
        "7c7f7f7f7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7cec83847c7f81948b8180928094917f7f7f7f7c",
        "7c7f7f7f7c7f7f7f7f7f7f7f7f7f6ef7f67f7f7c",
        "7c7f91847cec8f88838684987f7f7f7f7f7f7f7c",
        "7c7f7f7f7c7f7f7f7f7f7f7f7f7f6efb7f7f7f7c",
        "7c7f82877c7f9384808cf87f7f7f7f7f7f7f7f7c",
        "7c7f7f7f7c7f7f7f7f7f7f7f7f7f6ef7f67f7f7c",
        "7c7f92847c7f938480797a7a7a7a7a7a7a7a7a7b",
        "7d7a7a7a7c7f7f7f7f7c7f7f7f7f7f7f7f7f7f7c",
        "797a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7b",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7c8f88838684987fb6a0b27f7f7f7f7f7f7f7f7c",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7cb2b3aeb1a4a37fa8ad7f81aeb77ff7e87fee7c",
        "7d7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7e",
    ),
    "bill_box_list": (
        "797a7a7a7a7a7a7a7a7a7b797a7a7a7a7a7a7a7b",
        "7c7f7f7f7f7f7f7f7f7f7c7ced818e977ff77f7c",
        "7c818e977f8daee87ff77c7c7f818e977ff87f7c",
        "7d7a7a7a7a7a7a7a7a7a7e7c7f818e977ff97f7c",
        "7c7f83848f8e9288937fe17c7f818e977ffa7f7c",
        "7c7f7f7f7f7f7f7f7f7f7f7c7f818e977ffb7f7c",
        "7c7f91848b848092847fe17c7f818e977ffc7f7c",
        "7c7f7f7f7f7f7f7f7f7f7f7c7f818e977ffd7f7c",
        "7cec8287808d86847f818e7c7f818e977ffe7f7c",
        "7c7f7f7f7f7f7f7f7f7f7f7c7f818e977fff7f7c",
        "7c7f9284847f9880e77f7f7c7f818e97f7f67f7c",
        "7d7a7a7a7a7a7a7a7a7a7a7c7f818e97f7f77f7c",
        "797a7a7a7a7a7a7a7a7a7a7c7f818e97f7f87f7c",
        "7c7f7f7f7f7f7f7f7f7f7f7d7a7a7a7a7a7a7a7e",
        "7c82a7aeaeb2a47fa07f7f7f7f7f7f7f7f7f7f7c",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7ce1e27f818e97e87f7f7f7f7f7f7f7f7f7f7f7c",
        "7d7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7e",
    ),
    "pc_accessed_item_storage": (
        "797a7a7a7a7a7a7a7a7a7a7a7a7a7a7b00000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c00000000",
        "7c7f928e8c848e8d84bd7f8f827f7f7c00000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c00000000",
        "7ced918483bd7f8f827f7f7f7f7f7f7c00000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c00000000",
        "7c7f8f918e85e88e808abd7f8f827f7c00000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c00000000",
        "7c7f8b8e867f8e85857f7f7f7f7f7f7c00000000",
        "7d7a7a7a7a7a7a7a7a7a7a7a7a7a7a7e00000000",
        "010b010b010b010b010b00000000000000000000",
        "111b111b111b111b111b00000000000000000000",
        "797a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7b",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7c80a2a2a4b2b2a4a37f88b3a4ac7f7f7f7f7f7c",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7c92b3aeb1a0a6a47f92b8b2b3a4ace87f7fee7c",
        "7d7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7e",
    ),
    "pc_accessed_pokemon_storage": (
        "797a7a7a7a7a7a7a7a7a7a7a7a7a7a7b00000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c00000000",
        "7ced928e8c848e8d84bd7f8f827f7f7c00000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c00000000",
        "7c7f918483bd7f8f827f7f7f7f7f7f7c00000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c00000000",
        "7c7f8f918e85e88e808abd7f8f827f7c00000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c00000000",
        "7c7f8b8e867f8e85857f7f7f7f7f7f7c00000000",
        "7d7a7a7a7a7a7a7a7a7a7a7a7a7a7a7e00000000",
        "010b010b010b010b010b00000000000000000000",
        "111b111b111b111b111b00000000000000000000",
        "797a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7b",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7c80a2a2a4b2b2a4a37f8f8e8aba8c8e8d7f7f7c",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7c92b3aeb1a0a6a47f92b8b2b3a4ace87f7fee7c",
        "7d7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7e",
    ),
    "pc_change_box_notice": (
        "797a7a7a7a7a7a7a7a7a7a7a7a7b000000000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7c000000000000",
        "7c7f96889387839180967fe1e27c000000000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7c000000000000",
        "7c7f83848f8e9288937fe1e27f7c000000000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7c000000000000",
        "7c7f91848b848092847fe1e27f7c000000000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7c000000000000",
        "7cec8287808d86847f818e977f7c000000000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7c000000000000",
        "7c7f9284847f9880e77f7f7f7f7c000000000000",
        "7d7a7a7a7a7a7a7a7a7a7a7a7a7e000000000000",
        "797a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7b",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7c8f8e8aba8c8e8d7f818e97f47fa3a0b3a07f7c",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7cb6a8abab7fa1a47fb2a0b5a4a3e87f7f7fee7c",
        "7d7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7e",
    ),
    "pc_change_box_yes_no": (
        "797a7a7a7a7a7a7a7a7a7a7a7a7b000000000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7c000000000000",
        "7c7f96889387839180967fe1e27c000000000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7c000000000000",
        "7c7f83848f8e9288937fe1e27f7c000000000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7c000000000000",
        "7c7f91848b848092847fe1e27f7c000000000000",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7c797a7a7a7a7b",
        "7cec8287808d86847f818e977f7c7ced9884927c",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7c7c7f7f7f7f7c",
        "7c7f9284847f9880e77f7f7f7f7c7c7f8d8e7f7c",
        "7d7a7a7a7a7a7a7a7a7a7a7a7a7e7d7a7a7a7a7e",
        "797a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7b",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7c88b27fb3a7a0b37faeaaa0b8e67f7f7f7f7f7c",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7d7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7e",
    ),
    "mart_buy_menu": (
        "797a7a7a7a7a7a7a7a7a7b797a8c8e8d84987a7b",
        "7ced8194987f7f7f7f7f7c7c7f7ff0f9f6f6f67c",
        "7c7f7f7f7f7f7f7f7f7f7c7d7a7a7a7a7a7a7a7e",
        "7c7f92848b8b7f7f7f7f7c1b111b111b111b111b",
        "7c7f7f7f7f7f7f7f7f7f7c0b4041414340414143",
        "7c7f909488937f7f7f7f7c1b5051515350515153",
        "7d7a7a7a7a7a7a7a7a7a7e0b4445454744454547",
        "00000000282810291a1b111b5455555754555557",
        "00000000360b0e0f360b010b010b010b010b010b",
        "000000001a1b1e1f1a1b111b111b111b111b111b",
        "0000000038081029360b010b010b010b010b010b",
        "00000000191819181a1b111b111b111b111b111b",
        "797a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7b",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7c88b27fb3a7a4b1a47fa0adb8b3a7a8ada67f7c",
        "7c7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7c",
        "7ca4abb2a47f887fa2a0ad7fa3aee67f7f7f7f7c",
        "7d7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7e",
    ),
    "battle_menu": (
        "7f8f88838684987f7f7f7f7f00070e151c232a7f",
        "7f7f7f7f6ef97f7f7f7f7f7f01080f161d242b7f",
        "7f7371626b6b6b6b6b6b6c7f020910171e252c7f",
        "7f747676767676767676787f030a11181f262d7f",
        "7f7f7f7f7f7f7f7f7f7f7f7f040b121920272e7f",
        "7f31383f464d545b7f7f7f7f050c131a21282f7f",
        "7f323940474e555c7f7f7f7f060d141b2229307f",
        "7f333a41484f565d7f7f81948b8180928094917f",
        "7f343b424950575e7f7f7f7f7f7f6efd7f7f7f7f",
        "7f353c434a51585f7f7f71626b6b6b6b6b6b6d7f",
        "7f363d444b5259607f7f7f7ff8fbf37ff8fb737f",
        "7f373e454c535a617f6f7676767676767676777f",
        "797a7a7a7a7a7a7a797a7a7a7a7a7a7a7a7a7a7b",
        "7c7f7f7f7f7f7f7f7c7f7f7f7f7f7f7f7f7f7f7c",
        "7c7f7f7f7f7f7f7f7ced85888687937fe1e27f7c",
        "7c7f7f7f7f7f7f7f7c7f7f7f7f7f7f7f7f7f7f7c",
        "7c7f7f7f7f7f7f7f7c7f8893848c7f7f91948d7c",
        "7d7a7a7a7a7a7a7a7d7a7a7a7a7a7a7a7a7a7a7e",
    ),
}


def memory_of(name: str, *, in_battle: bool = False) -> FrozenMemory:
    """冻结帧 → 可按地址取字节的内存。"""
    return FrozenMemory(FRAMES[name], in_battle=in_battle)


def frame_of(name: str, *, in_battle: bool = False) -> ScreenText:
    """冻结帧 → `read_screen_text` 的 decode 结果。"""
    return read_screen_text(memory_of(name, in_battle=in_battle))


__all__ = ["FRAMES", "FrozenMemory", "frame_of", "memory_of"]

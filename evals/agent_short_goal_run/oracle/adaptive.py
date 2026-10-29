from __future__ import annotations

from pokemon_agent.world.ram import SPRITE_STRIDE, W_SPRITES

from .runner import OracleConsole


def npc_approach_candidates(
    npc_position: tuple[int, int],
    player_position: tuple[int, int],
    occupied_positions: set[tuple[int, int]],
) -> list[tuple[int, int, str]]:
    npc_x, npc_y = npc_position
    player_x, player_y = player_position
    neighbors = (
        (npc_x, npc_y - 1, "south"),
        (npc_x, npc_y + 1, "north"),
        (npc_x - 1, npc_y, "east"),
        (npc_x + 1, npc_y, "west"),
    )
    candidates = [(x, y, facing) for x, y, facing in neighbors if (x, y) not in occupied_positions]
    if not candidates:
        raise ValueError(f"no free adjacent tile for NPC at {npc_position}")
    return sorted(candidates, key=lambda item: abs(player_x - item[0]) + abs(player_y - item[1]))


def _npc_position(console: OracleConsole, picture_id: int) -> tuple[int, int]:
    matches = []
    for slot in range(1, 16):
        base = W_SPRITES + slot * SPRITE_STRIDE
        if int(console.memory[base]) == picture_id:
            matches.append(
                (
                    int(console.memory[0xC205 + SPRITE_STRIDE * slot]) - 4,
                    int(console.memory[0xC204 + SPRITE_STRIDE * slot]) - 4,
                )
            )
    if len(matches) != 1:
        raise RuntimeError(f"expected one live NPC picture {picture_id}, found {matches}")
    return matches[0]


def _approach_customer(console: OracleConsole, picture_id: int) -> str:
    for _attempt in range(12):
        npc_x, npc_y = _npc_position(console, picture_id)
        player = console.pos()
        occupied = {
            (npc_x + dx, npc_y + dy)
            for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0))
            if console.is_npc(npc_x + dx, npc_y + dy)
        }
        options = npc_approach_candidates((npc_x, npc_y), (player.x, player.y), occupied)
        for target_x, target_y, _facing in options:
            moved = console.run_script("walk_to", {"x": target_x, "y": target_y, "max_steps": 60})
            if not moved.ok:
                break
            npc_x, npc_y = _npc_position(console, picture_id)
            player = console.pos()
            delta = (npc_x - player.x, npc_y - player.y)
            if abs(delta[0]) + abs(delta[1]) == 1:
                return {(-1, 0): "west", (1, 0): "east", (0, -1): "north", (0, 1): "south"}[delta]
            break
    raise RuntimeError(f"could not reach a current adjacent tile for NPC {picture_id}")

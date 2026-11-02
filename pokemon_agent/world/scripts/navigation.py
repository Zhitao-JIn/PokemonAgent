"""导航 / 场所类脚本（§7.5）：exit_map / heal_at_center。

两者都依赖 `tables/` 静态表（`engine.WARPS` / `engine.POKECENTER_LAYOUTS`）——
表里坐标过期导致的换图失败 → `warp_failed`（修表，不是脚本兜底）。

**机械确认 YES**：`heal_at_center` 走到护士的"是否回血"YES/NO 选项时，按
脚本目的（回血）机械选 YES——与 `shop_buy` 代答确认是同性质的"固定流程确认"，
不是模型分叉，故在 `choice_presented` 钩子上直接确认并继续，不冻结。
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from ..interface import PLAYER_CELL
from ..interface.domain.map_names import MAP_NAMES, map_name
from ..ram import W_LAST_MAP, read_warp_destinations
from ..readout import read_party
from .engine import (
    POKECENTER_LAYOUTS,
    WARPS,
    Halt,
    ScriptResult,
    ScriptRun,
    WorldConsole,
)
from .interruptions import field_policy, navigation_policy
from .movement import BUTTON_OF, DIRECTIONS, STEP_OF, _run, _walk_to, face_direction, walk_to
from .policies import StableWait
from .timing import HEAL_STABLE_POLLS, HEAL_TIMEOUT_FRAMES


class _StillTalking(Exception):
    """对话预算耗尽的内部信号（不污染脚本结局码命名空间）。"""


# ---- exit_map ----


def exit_map(console: WorldConsole, target_warp: int = -1) -> ScriptResult:
    """列出当前视野内的 D 门与当前地图连接表中的边缘出口。

    - 未指定 `target_warp`：返回可见出口坐标与索引，不执行移动；
    - 门 warp：先踩入 D；未立即换图时，留在 D 上朝相邻 `#` 按键，再尝试离开并重新踩入；
    - 方向正确并换图（`MapChanged` 钩子）→ `ok`；
    - 门只使用当前可见 D；静态表仅提供同坐标门的方向与目标提示；
    - 边缘出口来自当前地图连接表，不代表视野中的门，也不是世界全局出口清单；
    - 当前无可见 D 且无静态边缘出口 → `no_visible_door`；索引越界 → `rejected`。
    """
    if target_warp >= 0:
        preflight = _run(console, budget=1)
        preflight.policy = navigation_policy()
        try:
            for interrupt in preflight.policy.interruptions:
                interrupt(preflight)
        except Halt as halt:
            return preflight.finish(ok=halt.ok, code=halt.code, extra=halt.extra)
    layout = WARPS.get(str(console.map_id()))
    static_doors = list(layout.get("door_warps", []) or []) if layout else []
    edges = list(layout.get("edge_exits", []) or []) if layout else []
    doors = _visible_door_candidates(console, static_doors)
    exits = doors + edges
    if not exits:
        return ScriptResult(
            ok=False,
            code="no_visible_door",
            data={
                "map_id": console.map_id(),
                "visible_doors": [],
                "message": "当前视图无可见门",
            },
        )
    candidates = [_exit_candidate(index, exit) for index, exit in enumerate(exits)]
    if target_warp < 0:
        return ScriptResult(
            ok=False,
            code="target_required",
            data={"map_id": console.map_id(), "visible_exits": candidates},
        )
    idx = target_warp
    if not (0 <= idx < len(exits)):
        return ScriptResult(
            ok=False,
            code="rejected",
            data={"target_warp": target_warp, "visible_exits": candidates},
        )
    exit = exits[idx]

    # 门 warp：按 D 坐标定位；有些门踏上即触发，有些需要从 D 朝边界按键。
    if "x" in exit and "y" in exit:
        return _enter_door(console, exit)

    direction = exit.get("dir")
    # 表里的 dir 两种口径都收：语义方向（north → BUTTON_OF 换算）或直接按键名（up）
    button = BUTTON_OF.get(direction, direction)
    if button not in set(BUTTON_OF.values()):
        return ScriptResult(ok=False, code="rejected", data={"dir": direction})
    run = _run(console, budget=80)
    run.policy = navigation_policy()
    try:
        while run.budget > 0:
            run.budget -= 1
            if not run.press(button):
                return run.finish(
                    ok=False,
                    code="blocked",
                    extra={"dir": direction},
                )
            # MapChanged 钩子会抛 Halt
        return run.finish(
            ok=False, code="warp_failed", extra={"dir": direction, "map_id": console.map_id()}
        )
    except Halt as halt:
        if halt.code == "map_changed":
            return run.finish(
                ok=True, code="ok", extra={"dir": direction, "to_map": halt.extra.get("map_id")}
            )
        # 中途进战斗 / 出选项：如实上报
        return run.finish(ok=halt.ok, code=halt.code, extra=halt.extra)


def _visible_door_candidates(
    console: WorldConsole, doors: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """只返回本帧可见 D；静态表只可匹配坐标，不可增加视野外门。"""
    by_coordinate = {
        (int(door["x"]), int(door["y"])): door for door in doors if "x" in door and "y" in door
    }
    ram_warps = read_warp_destinations(console.memory)
    visible: list[dict[str, Any]] = []
    seen: set[tuple[int, int]] = set()

    def add_door(coordinate: tuple[int, int]) -> None:
        x, y = coordinate
        door = dict(by_coordinate.get(coordinate, {}))
        if coordinate in ram_warps:
            _, raw_destination = ram_warps[coordinate]
            dynamic = raw_destination == 0xFF
            destination = int(console.memory[W_LAST_MAP]) if dynamic else raw_destination
            door["to_map"] = destination if destination in MAP_NAMES else None
            if dynamic:
                door["dynamic_return"] = True
        door.update({"x": x, "y": y})
        visible.append(door)
        seen.add(coordinate)

    for landmark in console.terrain().landmarks():
        coordinate = (landmark.x, landmark.y)
        if landmark.kind == "门" and coordinate not in seen:
            add_door(coordinate)
    player = console.pos()
    player_coordinate = (player.x, player.y)
    if (
        player_coordinate in by_coordinate.keys() | ram_warps.keys()
        and player_coordinate not in seen
    ):
        add_door(player_coordinate)
    return visible


def _exit_candidate(index: int, exit: dict[str, Any]) -> dict[str, Any]:
    """面向调用方描述一个可见门或地图边缘出口。"""
    target = exit.get("to_map")
    destination = {
        "to_map": target,
        "to_map_name": map_name(target) if isinstance(target, int) else None,
    }
    if "x" in exit and "y" in exit:
        candidate: dict[str, Any] = {
            "index": index,
            "kind": "door",
            "x": int(exit["x"]),
            "y": int(exit["y"]),
        }
        candidate.update(destination)
        if exit.get("dynamic_return"):
            candidate["dynamic_return"] = True
        return candidate
    return {"index": index, "kind": "edge", "dir": exit.get("dir"), **destination}


def _enter_door(console: WorldConsole, door: dict[str, Any]) -> ScriptResult:
    """走到可见 D；按边界方向尝试后，再离开并重新踩入门格。"""
    x, y = int(door["x"]), int(door["y"])
    start_map = console.map_id()
    reached = _walk_to(console, x, y, allow_door=True)
    if reached.code == "map_changed":
        reached.ok, reached.code = True, "ok"
        reached.data["to_map"] = console.map_id()
        return reached
    if not reached.ok:
        return reached

    directions = _door_directions(console, door)
    tried: list[str] = []
    for direction in directions:
        tried.append(direction)
        run = _run(console, budget=1)
        run.policy = navigation_policy()
        try:
            run.press(BUTTON_OF[direction])
        except Halt as halt:
            if halt.code == "map_changed":
                return run.finish(
                    ok=True,
                    code="ok",
                    extra={"dir": direction, "to_map": halt.extra.get("map_id")},
                )
            return run.finish(ok=halt.ok, code=halt.code, extra=halt.extra)
        if console.map_id() != start_map:
            return run.finish(
                ok=True, code="ok", extra={"dir": direction, "to_map": console.map_id()}
            )
        if console.pos().x != x or console.pos().y != y:
            break

    if console.map_id() == start_map:
        position = console.pos()
        if position.x != x or position.y != y:
            returned = _walk_to(console, x, y, max_steps=20, allow_door=True)
            if returned.code == "map_changed":
                return _door_warp_succeeded(returned, console)
            if not returned.ok:
                return returned
        if console.pos().x == x and console.pos().y == y:
            for direction in _door_reentry_directions(console):
                dx, dy = STEP_OF[direction]
                leave = walk_to(console, x + dx, y + dy, max_steps=4)
                if leave.code == "map_changed":
                    return _door_warp_succeeded(leave, console)
                if not leave.ok:
                    continue
                tried.append(f"leave_{direction}_and_reenter")
                reenter = _walk_to(console, x, y, max_steps=4, allow_door=True)
                if reenter.code == "map_changed":
                    return _door_warp_succeeded(reenter, console)
                if console.map_id() != start_map:
                    return _door_warp_succeeded(reenter, console)
                if not reenter.ok or console.pos().x != x or console.pos().y != y:
                    return reenter

    return ScriptResult(
        ok=False,
        code="warp_failed",
        data={
            "door": {"x": x, "y": y},
            "tried_directions": tried,
            "final_pos": console.pos().model_dump(),
        },
    )


def _door_directions(console: WorldConsole, door: dict[str, Any]) -> list[str]:
    """从 D 邻接的墙边推导外向按键，并优先使用表中已知方向。"""
    button_direction = {button: direction for direction, button in BUTTON_OF.items()}
    preferred = door.get("dir")
    preferred = BUTTON_OF.get(preferred, preferred)
    preferred = button_direction.get(preferred, preferred)
    terrain = console.terrain()
    here = console.pos()
    column, row = PLAYER_CELL
    door_column = column + int(door["x"]) - here.x
    door_row = row + int(door["y"]) - here.y
    outward = [
        direction
        for direction in DIRECTIONS
        if 0 <= door_column + STEP_OF[direction][0] < len(terrain.cells[0])
        and 0 <= door_row + STEP_OF[direction][1] < len(terrain.cells)
        and terrain.at(door_column + STEP_OF[direction][0], door_row + STEP_OF[direction][1]) == "#"
    ]
    if preferred in outward:
        outward.remove(preferred)
        outward.insert(0, preferred)
    elif not outward and preferred in DIRECTIONS:
        outward.append(preferred)
    return outward


def _door_reentry_directions(console: WorldConsole) -> list[str]:
    """列出门格旁可走的方向，供离开后重新踩入门格。"""
    neighbors = console.terrain().neighbors()
    return [direction for direction in DIRECTIONS if neighbors[BUTTON_OF[direction]] in (".", "G")]


def _door_warp_succeeded(result: ScriptResult, console: WorldConsole) -> ScriptResult:
    """把换图中断或状态变化统一转换成门 warp 成功结果。"""
    result.ok = True
    result.code = "ok"
    result.data["to_map"] = console.map_id()
    return result


# ---- heal_at_center ----


def heal_at_center(console: WorldConsole, max_steps: int = 60) -> ScriptResult:
    """在宝可梦中心回满血：查表定位护士与站位 → `walk_to` 到站位 → 面朝护士 →
    按 a 触发对话 → 遇"是否回血"YES/NO 选项机械确认 YES → 推进对话到回野外 →
    读队伍 RAM 校验全满。

    - map 非白名单 → `unsupported_map`；
    - 去站位途中被挡 / 预算耗尽 → 透传 `walk_to` 的码；
    - 对话推不完 → `still_talking`；
    - 队伍 HP 未全满 → `verify_failed`。
    """
    layout = POKECENTER_LAYOUTS.get(str(console.map_id()))
    if layout is None:
        return ScriptResult(ok=False, code="unsupported_map", data={"map_id": console.map_id()})
    stand = layout["stand"]

    # ① 走到站位（面朝护士）
    res = walk_to(console, int(stand["x"]), int(stand["y"]), max_steps=max_steps)
    if not res.ok:
        return res

    # ② 面朝护士（护士格应不可走，否则会位移；face_direction 已面向则 no-op）
    face_direction(console, stand["facing"])

    # ③ 触发并推进对话（钩子在 YES/NO 选项处抛 choice_presented，就地确认 YES）
    run = _run(console, budget=max_steps)
    run.policy = replace(run.policy, wait=_heal_wait())
    try:
        run.press("a")  # 开场白
        _advance_to_walk(run, console)
    except _StillTalking:
        return run.finish(ok=False, code="still_talking", extra=_heal_extra(run, console))
    except Halt as halt:
        if halt.code == "choice_presented" and console.read().options in (
            ["YES", "NO"],
            ["HEAL", "CANCEL"],
        ):
            _confirm_heal(console)
            try:
                _advance_to_walk(run, console)
            except _StillTalking:
                return run.finish(ok=False, code="still_talking", extra=_heal_extra(run, console))
            except Halt as halt2:
                return run.finish(ok=halt2.ok, code=halt2.code, extra=halt2.extra)
        else:
            return run.finish(ok=halt.ok, code=halt.code, extra=halt.extra)

    # ④ 校验队伍 HP 全满
    party = read_party(console.memory)
    if not party or any(m.hp < m.max_hp for m in party):
        return run.finish(
            ok=False,
            code="verify_failed",
            extra={
                "party": [{"species": m.species, "hp": m.hp, "max_hp": m.max_hp} for m in party]
            },
        )
    return run.finish(ok=True, code="ok", extra={"healed": True, "party_size": len(party)})


def _advance_to_walk(run: ScriptRun, console: WorldConsole) -> None:
    """对话推进循环：反复按 a 直到回野外；预算耗尽抛 `_StillTalking`；
    中途的 choice / battle 由 `ScriptRun.press` 抛 `Halt` 透传给调用方。"""
    while True:
        if run.budget <= 0:
            raise _StillTalking
        run.budget -= 1
        run.press("a")
        if console.scene() == "walk":
            return


def _confirm_heal(console: WorldConsole) -> None:
    """在 YES/NO 或 HEAL/CANCEL 上确认回血：先把光标移到第一项，再按 a。

    本步骤经 ScriptRun，等待动画且不启用选项中断；目标第一项来自已核对的回血选项。
    """
    run = ScriptRun(
        console,
        budget=0,
        start_map_id=console.map_id(),
        start_pos=console.pos(),
        policy=replace(field_policy(), wait=_heal_wait()),
    )
    text = console.read()
    if text.cursor and text.cursor != text.options[0]:
        run.press("up")
    run.press("a")


def _heal_wait() -> StableWait:
    """治疗链路的专用稳定帧数与总预算。"""
    return StableWait(stable_polls=HEAL_STABLE_POLLS, timeout_frames=HEAL_TIMEOUT_FRAMES)


def _heal_extra(run: ScriptRun, console: WorldConsole) -> dict[str, Any]:
    return {
        "final_screen_text": console.read().screen,
    }


__all__ = ["exit_map", "heal_at_center"]

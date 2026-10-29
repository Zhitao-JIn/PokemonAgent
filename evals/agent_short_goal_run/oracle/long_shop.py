from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pokemon_agent.world.pyboy_world import PyBoyWorld
from pokemon_agent.world.scripts.engine import ScriptRun

from .manifest import (
    EXPECTED_BEDROOM_SHA256,
    hashes_match,
    manifest_record,
    sha256_bytes,
    write_manifest,
)
from .runner import OracleConsole, OracleResult, finish, mark, new_ledger, snapshot, world_session


def run_and_save(
    console: OracleConsole, *, idle_frames: int = 0
) -> tuple[OracleResult, bytes, list[dict[str, Any]]]:
    ledger = new_ledger(console)
    observations: list[dict[str, Any]] = []
    if idle_frames:
        console.world.evolve(idle_frames)
        console.frames += idle_frames
    entry = console.run_script("walk_to", {"x": 29, "y": 19, "max_steps": 180})
    observations.append({"stage": "enter_mart", "result": entry.code, **snapshot(console)})
    if console.map_id() != 42:
        raise RuntimeError(f"expected Viridian Mart map 42 after entry, got {console.map_id()}")
    observations[-1]["dialog_text"] = console.read().dialog_text
    for page in range(1, 5):
        if console.read().dialog_text == "Will you take it to him?":
            break
        if not console.read().dialog_text:
            raise RuntimeError("automatic clerk dialogue ended before the parcel offer")
        press = ScriptRun(console, budget=1, start_map_id=console.map_id(), start_pos=console.pos())
        press.press("a")
        observations.append({"stage": f"clerk_dialogue_page_{page}", **snapshot(console)})
    if console.read().dialog_text != "Will you take it to him?":
        raise RuntimeError(f"parcel offer page was not reached: {console.read().dialog_text!r}")
    if console.bag_count("OAK's PARCEL") != 0:
        raise RuntimeError("parcel was already accepted before the saved prompt")
    mark(console, ledger, "clerk_prompt")
    data = console.world.save_state()
    return finish("long_shop", console, ledger), data, observations


def run(
    world_or_state: OracleConsole | PyBoyWorld | str | Path | bytes, *, idle_frames: int = 0
) -> OracleResult:
    if isinstance(world_or_state, OracleConsole):
        return run_and_save(world_or_state, idle_frames=idle_frames)[0]
    with world_session(world_or_state, task_id="long-shop") as console:
        return run_and_save(console, idle_frames=idle_frames)[0]


def generate_starts(rom: Path, output_dir: Path, keys_path: Path | None = None) -> dict[str, Any]:
    """生成卧室、常青市到达与店员提示三个状态，均以游戏 state 保存。"""
    from evals.agent_short_goal_run.oracle.long_route import generate_start

    output_dir.mkdir(parents=True, exist_ok=True)
    bedroom_a, bedroom_b, cold_readouts = generate_start(rom, keys_path)
    if not hashes_match(bedroom_a, bedroom_b):
        raise ValueError("cold-start bedroom state was not deterministic")
    bedroom_hash = sha256_bytes(bedroom_a)
    if bedroom_hash != EXPECTED_BEDROOM_SHA256:
        raise ValueError(
            f"bedroom hash mismatch: {bedroom_hash}; expected {EXPECTED_BEDROOM_SHA256}"
        )

    route_results, arrivals, clerk_results, clerk_states, clerk_observations = _run_replicates(
        bedroom_a, rom
    )
    _verify_replicates(route_results, arrivals, clerk_results, clerk_states)
    records = _write_outputs(
        output_dir,
        bedroom_a,
        cold_readouts[0],
        arrivals[0],
        route_results[0],
        clerk_states[0],
        clerk_results[0],
        clerk_observations,
    )
    return {
        "routes": route_results,
        "shops": clerk_results,
        "records": records,
        "route_deterministic": True,
        "shop_deterministic": True,
        "bedroom_sha256": bedroom_hash,
    }


def _run_replicates(
    bedroom: bytes, rom: Path
) -> tuple[
    list[OracleResult], list[bytes], list[OracleResult], list[bytes], list[list[dict[str, Any]]]
]:
    from evals.agent_short_goal_run.oracle.long_route import run as run_long_route
    from evals.agent_short_goal_run.oracle.runner import world_session

    route_results: list[OracleResult] = []
    arrivals: list[bytes] = []
    clerk_results: list[OracleResult] = []
    clerk_states: list[bytes] = []
    clerk_observations: list[list[dict[str, Any]]] = []
    for replicate in range(2):
        with world_session(bedroom, rom=rom, task_id=f"long-route-{replicate}") as console:
            route_results.append(run_long_route(console))
            arrivals.append(console.world.save_state())
        with world_session(arrivals[-1], rom=rom, task_id=f"long-shop-{replicate}") as console:
            clerk_result, clerk_state, observations = run_and_save(console)
            clerk_results.append(clerk_result)
            clerk_states.append(clerk_state)
            clerk_observations.append(observations)
    return route_results, arrivals, clerk_results, clerk_states, clerk_observations


def _verify_replicates(
    route_results: list[OracleResult],
    arrivals: list[bytes],
    clerk_results: list[OracleResult],
    clerk_states: list[bytes],
) -> None:
    first_route, second_route = route_results
    if (first_route.decision_steps, first_route.milestones, first_route.final) != (
        second_route.decision_steps,
        second_route.milestones,
        second_route.final,
    ):
        raise ValueError("long route runs differed in steps, milestones, or final readout")
    if not hashes_match(*arrivals):
        raise ValueError("Viridian arrival state hashes differed")
    if (clerk_results[0].decision_steps, clerk_results[0].milestones, clerk_results[0].final) != (
        clerk_results[1].decision_steps,
        clerk_results[1].milestones,
        clerk_results[1].final,
    ):
        raise ValueError("long shop runs differed in steps, milestones, or final readout")
    if not hashes_match(*clerk_states):
        raise ValueError("clerk prompt state hashes differed")

    return None


def _write_outputs(
    output_dir: Path,
    bedroom: bytes,
    bedroom_readout: dict[str, Any],
    arrival: bytes,
    route: OracleResult,
    clerk_state: bytes,
    clerk_result: OracleResult,
    clerk_observations: list[list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    state_names = (
        (
            "new_game_bedroom",
            "new_game_bedroom.state",
            bedroom,
            bedroom_readout,
            "cold_start",
            0,
        ),
        (
            "viridian_city_arrival",
            "viridian_city_arrival.state",
            arrival,
            route.final,
            "long_route",
            route.decision_steps,
        ),
        (
            "viridian_mart_clerk_prompt",
            "viridian_mart_clerk_prompt.state",
            clerk_state,
            clerk_result.final,
            "long_shop",
            clerk_result.decision_steps,
        ),
    )
    records = _records_for_states(state_names)
    _write_state_files(output_dir, state_names)
    write_manifest(output_dir / "MANIFEST.json", records)
    (output_dir / "oracle_probe_observations.json").write_text(
        json.dumps(clerk_observations, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return records


def _records_for_states(
    state_names: tuple[tuple[str, str, bytes, dict[str, Any], str, int], ...],
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for name, filename, data, readout, oracle, step in state_names:
        party = _serialize_items(readout.get("party", []))
        bag = _serialize_items(readout.get("bag", []))
        records.append(
            manifest_record(
                name=name,
                filename=filename,
                data=data,
                map_id=int(readout["map_id"]),
                x=int(readout["x"]),
                y=int(readout["y"]),
                party=party,
                bag=bag,
                money=int(readout["money"]),
                d74e=int(readout.get("D74E", 0)),
                oracle=oracle,
                step=step,
            )
        )
    return records


def _serialize_items(items: list[Any]) -> list[dict[str, Any]]:
    return [item.model_dump(mode="json") if hasattr(item, "model_dump") else item for item in items]


def _write_state_files(
    output_dir: Path,
    state_names: tuple[tuple[str, str, bytes, dict[str, Any], str, int], ...],
) -> None:
    for _name, filename, data, _readout, _oracle, _step in state_names:
        (output_dir / filename).write_bytes(data)

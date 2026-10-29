from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from evals.agent_short_goal_run.oracle.adaptive import npc_approach_candidates
from evals.agent_short_goal_run.oracle.manifest import (
    hashes_match,
    manifest_record,
    write_manifest,
)
from evals.agent_short_goal_run.oracle.runner import (
    OracleLedger,
    OracleMilestone,
    OracleResult,
    finish,
    mark,
)
from pokemon_agent.world.interface import PlaceInWorld
from pokemon_agent.world.ram import W_CUR_MAP, W_X_COORD, W_Y_COORD


def test_oracle_result_exposes_accounting_and_milestone_fields() -> None:
    milestone = OracleMilestone(name="arrival", steps=4, map_id=1, x=2, y=3, party=("BULBASAUR",))

    result = OracleResult(
        name="synthetic",
        decision_steps=4,
        script_calls=2,
        internal_keys=2,
        simulated_frames=60,
        map_changes=(1,),
        milestones=(milestone,),
        encounters=(),
        final={"map_id": 1, "x": 2, "y": 3},
    )

    assert result.decision_steps == result.script_calls + result.internal_keys
    assert result.milestones[0].party == ("BULBASAUR",)
    assert result.final["map_id"] == 1


def test_manifest_record_and_determinism_comparison_use_synthetic_state() -> None:
    first = b"synthetic state"
    second = b"synthetic state"
    record = manifest_record(
        name="arrival",
        filename="arrival.state",
        data=first,
        map_id=1,
        x=2,
        y=3,
        party=[],
        bag=[],
        money=3000,
        d74e=0,
        oracle="long_route",
        step=334,
    )

    assert hashes_match(first, second)
    assert not hashes_match(first, b"different state")
    assert record["sha256"] == hashlib.sha256(first).hexdigest()
    assert record["D74E"] == "0x00"


def test_runner_accounts_synthetic_calls_keys_frames_and_milestone() -> None:
    console = SimpleNamespace(
        memory=bytearray(0x10000),
        script_calls=[{"name": "walk_to"}, {"name": "heal_at_center"}],
        keypresses=["a", "down"],
        frames=40,
        _map_change_log=[41],
        scene=lambda: "walk",
        map_id=lambda: 41,
        pos=lambda: PlaceInWorld(map_id=41, x=3, y=3),
        read=lambda: SimpleNamespace(dialog_text=""),
    )
    console.memory[W_CUR_MAP] = 41
    console.memory[W_X_COORD] = 3
    console.memory[W_Y_COORD] = 3
    ledger = OracleLedger(start_frames=10)

    milestone = mark(console, ledger, "healed")
    result = finish("synthetic", console, ledger)

    assert milestone.steps == 4
    assert result.decision_steps == 4
    assert result.script_calls == 2 and result.internal_keys == 2
    assert result.simulated_frames == 30
    assert result.map_changes == (41,)
    assert result.milestones == (milestone,)


def test_runner_counts_only_operations_after_the_ledger_starts() -> None:
    console = SimpleNamespace(
        memory=bytearray(0x10000),
        script_calls=[{"name": "previous"}, {"name": "walk_to"}],
        keypresses=["a", "down"],
        frames=80,
        _map_change_log=[40, 41],
        scene=lambda: "walk",
        map_id=lambda: 41,
        pos=lambda: PlaceInWorld(map_id=41, x=3, y=3),
        read=lambda: SimpleNamespace(dialog_text=""),
    )
    console.memory[W_CUR_MAP] = 41
    console.memory[W_X_COORD] = 3
    console.memory[W_Y_COORD] = 3
    ledger = OracleLedger(start_frames=50, start_calls=1, start_keys=1, start_map_changes=1)

    result = finish("synthetic", console, ledger)

    assert result.decision_steps == 2
    assert result.script_calls == 1 and result.internal_keys == 1
    assert result.simulated_frames == 30
    assert result.map_changes == (41,)


def test_adaptive_npc_selector_picks_nearest_free_tile_and_rejects_full_ring() -> None:
    selected = npc_approach_candidates((5, 5), (4, 5), {(5, 4), (5, 6), (6, 5)})

    assert selected == [(4, 5, "east")]
    with pytest.raises(ValueError, match="no free adjacent tile"):
        npc_approach_candidates((5, 5), (4, 5), {(5, 4), (5, 6), (4, 5), (6, 5)})


def test_manifest_writer_emits_required_record_shape(tmp_path: Path) -> None:
    state = b"synthetic save"
    record = manifest_record(
        name="viridian_mart_clerk_prompt",
        filename="prompt.state",
        data=state,
        map_id=42,
        x=2,
        y=5,
        party=[{"species": "BULBASAUR"}],
        bag=[],
        money=3000,
        d74e=0,
        oracle="long_shop",
        step=52,
    )
    path = tmp_path / "MANIFEST.json"

    write_manifest(path, [record])
    payload = json.loads(path.read_text(encoding="utf-8"))

    assert payload["states"] == [record]
    assert set(payload["states"][0]) == {
        "name",
        "filename",
        "sha256",
        "map_id",
        "x",
        "y",
        "party",
        "bag",
        "money",
        "D74E",
        "oracle",
        "step",
    }

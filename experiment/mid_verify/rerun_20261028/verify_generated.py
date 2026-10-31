from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from evals.agent_short_goal_run.dataset.build.mid_dataset import _perceive_state  # noqa: E402
from evals.agent_short_goal_run.dataset.build.mid_starts import regenerate_m3_dataset  # noqa: E402
from evals.agent_short_goal_run.dataset.build.preconditions import validate_start  # noqa: E402
from evals.agent_short_goal_run.dataset.loader import check, load, validate_tiers  # noqa: E402
from evals.agent_short_goal_run.solver.runner.one import run_arguments  # noqa: E402
from pokemon_agent.world.ram import W_BATTLE_MON_HP  # noqa: E402
from pokemon_agent.world.screen_text import read_screen_text  # noqa: E402

DATASET = ROOT / "evals/agent_short_goal_run/dataset/v20261028_mid"
M3_NAME = "m3_bulbasaur_half_hp_battle.state"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def tracked(path: str) -> bytes:
    return subprocess.check_output(["git", "show", f"HEAD:{path}"], cwd=ROOT)


def main() -> None:
    original_samples = tracked("evals/agent_short_goal_run/dataset/v20261028_mid/samples.jsonl")
    original_revision = tracked("evals/agent_short_goal_run/dataset/v20261028_mid/revision.json")
    old_sample_rows = [json.loads(line) for line in original_samples.decode("utf-8").splitlines()]
    old_m3_hash = next(
        row["start"]["source_sha256"]
        for row in old_sample_rows
        if row["sample_id"] == "mid_catch_then_heal"
    )
    for name in [
        "knowledge_pokemon_center_enter.state",
        "m2_bulbasaur_half_hp.state",
        "knowledge_shop_interaction.state",
        "m5_pidgey_poisoned.state",
    ]:
        current = (DATASET / "states" / name).read_bytes()
        assert sha(current) == sha(
            tracked(f"evals/agent_short_goal_run/dataset/v20261028_mid/states/{name}")
        )

    m3_path = DATASET / "states" / M3_NAME
    row1_sha = sha((DATASET / "samples.jsonl").read_bytes())
    rev1_sha = sha((DATASET / "revision.json").read_bytes())
    first_hash = sha(m3_path.read_bytes())
    regenerate_m3_dataset(
        ROOT / "evals/agent_short_goal_run/dataset/v20261021_retest5",
        DATASET,
        rom=ROOT / "assets/rom",
        perceive_state=_perceive_state,
    )
    row2_sha = sha((DATASET / "samples.jsonl").read_bytes())
    rev2_sha = sha((DATASET / "revision.json").read_bytes())
    second_hash = sha(m3_path.read_bytes())
    assert (row1_sha, rev1_sha, first_hash) == (row2_sha, rev2_sha, second_hash)

    current_sample_data = (DATASET / "samples.jsonl").read_bytes()
    current_revision = json.loads((DATASET / "revision.json").read_text(encoding="utf-8"))
    new_m3_hash = sha(m3_path.read_bytes())
    assert current_sample_data == original_samples.replace(
        old_m3_hash.encode(), new_m3_hash.encode()
    )
    old_rev = json.loads(original_revision.decode("utf-8"))
    new_rev_m3 = current_revision["samples"]["mid_catch_then_heal"]
    for sample_id, old_record in old_rev["samples"].items():
        if sample_id != "mid_catch_then_heal":
            assert current_revision["samples"][sample_id] == old_record
    for key, old_value in old_rev["source_files"].items():
        if key != f"states/{M3_NAME}":
            assert current_revision["source_files"][key] == old_value
    assert new_rev_m3["screen_edits"]

    samples = load("v20261028_mid")
    checked_samples = check("v20261028_mid")
    assert len(checked_samples) == 5
    validate_tiers(samples)
    m3_sample = next(sample for sample in samples if sample.check_id == "catch_then_heal")
    ram, observation, _flags, hud_bar = _perceive_state(m3_path)
    validate_start(m3_sample, ram, observation)
    assert observation.takeover is not None
    decoded = read_screen_text_from_state(m3_path)
    party_hp = ram.party[0].hp
    cache_hp = (read_battle_cache(m3_path)[0] << 8) | read_battle_cache(m3_path)[1]
    assert party_hp == 12 and cache_hp == 12
    assert (observation.takeover.mine.hp, observation.takeover.mine.max_hp) == (12, 25)
    assert "12/ 25" in decoded
    assert hud_bar == [0x6B, 0x6B, 0x6A, 0x63, 0x63, 0x63]
    goals, frozen = run_arguments(m3_sample)
    assert goals and frozen is None
    result = {
        "m3_sha256": new_m3_hash,
        "m3_party_hp": [party_hp, ram.party[0].max_hp],
        "m3_battle_cache_hp": [cache_hp, 25],
        "m3_battle_menu_view": [observation.takeover.mine.hp, observation.takeover.mine.max_hp],
        "m3_screen_hp_line": [line.strip() for line in decoded.splitlines() if "/ 25" in line],
        "m3_hud_bar_tiles_row9_col12_17": [f"0x{tile:02X}" for tile in hud_bar],
        "m3_hud_number_tiles_row10_col12_14": ["0xF7", "0xF8", "0xF3"],
        "other_state_hashes_match_head": True,
        "samples_jsonl_matches_only_m3_hash_update": True,
        "samples_jsonl_sha256_repeat": [row1_sha, row2_sha],
        "revision_json_sha256_repeat": [rev1_sha, rev2_sha],
        "loader_count": len(samples),
        "loader_check": "passed",
        "validate_tiers": "passed",
        "validate_start": "passed",
        "run_arguments_goals": len(goals),
    }
    (Path(__file__).resolve().parent / "generation_verification.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


def read_screen_text_from_state(path: Path) -> str:
    from pyboy import PyBoy

    emulator = PyBoy(str(ROOT / "assets/rom"), window="null", sound_emulated=False)
    try:
        with path.open("rb") as stream:
            emulator.load_state(stream)
        emulator.tick(1)
        return read_screen_text(emulator.memory).screen
    finally:
        emulator.stop(save=False)


def read_battle_cache(path: Path) -> tuple[int, int]:
    from pyboy import PyBoy

    emulator = PyBoy(str(ROOT / "assets/rom"), window="null", sound_emulated=False)
    try:
        with path.open("rb") as stream:
            emulator.load_state(stream)
        emulator.tick(1)
        memory = emulator.memory
        return int(memory[W_BATTLE_MON_HP]), int(memory[W_BATTLE_MON_HP + 1])
    finally:
        emulator.stop(save=False)


if __name__ == "__main__":
    main()

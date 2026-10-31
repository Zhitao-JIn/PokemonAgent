"""Run 1 real-model seed probe and preserve state, memory, trace context, and resume data."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import time
import traceback
import urllib.request
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pokemon_agent.brain import Goal
from pokemon_agent.build import build_real
from pokemon_agent.direct.trace import MODEL_CALL_KINDS, parse
from pokemon_agent.env import load_env_file
from pokemon_agent.harness import RunHarness
from pokemon_agent.mcpclient.world_tool import WorldMcpTool
from pokemon_agent.schemas.harness import TraceEvent
from pokemon_agent.schemas.harness.communication.FromHarnessToGameToolSaveStateResp import (
    FromHarnessToGameToolSaveStateResp,
)
from pokemon_agent.schemas.harness.domain import RunResult
from pokemon_agent.world import RamReadout
from pokemon_agent.world.items import item_name

ROOT = Path(__file__).resolve().parents[2]
MAIN_ROOT = Path(r"D:\Users\GummiGu\PycharmProjects\Pokemon_Agent")
SCRIPT_ROOT = Path(__file__).resolve().parent
CONFIG_PATH = SCRIPT_ROOT / "seed_run1.json"
EXPECTED_MAP_ITEM_ID = 5


@dataclass(frozen=True)
class SeedSettings:
    """Immutable settings for one authorized seed run."""

    start_state: Path
    expected_sha256: str
    expected_start: dict[str, Any]
    wall_clock_s: int
    model: str
    run_id: str
    rom: Path
    output_root: Path
    world_server_url: str
    memory_server_url: str
    app_config: dict[str, Any]


@dataclass
class RunRecord:
    """Mutable run facts needed by unconditional artifact finalization."""

    run_id: str
    run_dir: Path
    start_state_sha256: str | None = None
    run_started_epoch: float | None = None
    run_started_monotonic: float | None = None
    model_call_count: int = 0
    first_map_seen: dict[str, Any] | None = None
    final_map_name: str | None = None
    bag_has_map: bool = False
    stop_reason: str = "not_started"
    run_termination: str | None = None
    exception_type: str | None = None
    artifact_errors: list[str] = field(default_factory=list)
    events: list[TraceEvent] = field(default_factory=list)
    state_size: int | None = None
    state_sha256: str | None = None


def _load_settings() -> SeedSettings:
    """Load custom probe settings and keep them out of the strict AppConfig."""
    app_config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    probe = app_config.pop("probe")
    run_id = f"{probe['run_id_prefix']}-{datetime.now(UTC).strftime('%Y%m%dT%H%M%S.%fZ')}"
    return SeedSettings(
        start_state=Path(probe["start_state"]),
        expected_sha256=str(probe["expected_sha256"]).upper(),
        expected_start=dict(probe["expected_start"]),
        wall_clock_s=int(probe["wall_clock_s"]),
        model=str(probe["model"]),
        run_id=run_id,
        rom=Path(probe["rom"]),
        output_root=Path(probe["output_root"]),
        world_server_url=str(probe["world_server_url"]),
        memory_server_url=str(probe["memory_server_url"]),
        app_config=app_config,
    )


def _key_is_present(env_path: Path) -> bool:
    """Check key presence without returning or logging its value."""
    if not env_path.is_file():
        return False
    for line in env_path.read_text(encoding="utf-8").splitlines():
        entry = line.strip().removeprefix("export ")
        if entry.startswith("DEEPSEEK_API_KEY="):
            return bool(entry.partition("=")[2].strip().strip("'\""))
    return False


def _write_runtime_config(settings: SeedSettings, record: RunRecord) -> Path:
    """Write run-specific model, deadline, service, and isolated storage settings."""
    config = settings.app_config
    config["run"]["run_id"] = settings.run_id
    config["budget"].update(
        {"wall_clock_s": settings.wall_clock_s, "max_total_actions": None, "reserve_s": 30}
    )
    for link in ("text", "judge", "summary", "plan"):
        config["models"][link]["model"] = settings.model
    config["paths"] = {
        "runs_root": str(record.run_dir.resolve()),
        "trace": "trace",
        "memory": "memory-live",
        "config_snapshot": "config_snapshot",
    }
    config["services"] = {
        "world_server_url": settings.world_server_url,
        "memory_server_url": settings.memory_server_url,
    }
    target = record.run_dir / "runtime-config.json"
    target.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def _wait_ready(url: str, deadline: float, processes: list[subprocess.Popen[bytes]]) -> None:
    """Wait for a service health endpoint or fail if startup exceeds its deadline."""
    while time.monotonic() < deadline:
        if any(process.poll() is not None for process in processes):
            raise RuntimeError("an MCP service exited before readiness")
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.25)
    raise TimeoutError("an MCP service did not become ready within 120 seconds")


def _start_services(
    settings: SeedSettings, runtime_config: Path, run_dir: Path
) -> tuple[list[subprocess.Popen[bytes]], list[Any]]:
    """Start isolated world and memory MCP services, retaining their log handles."""
    world_log = (run_dir / "world-server.log").open("wb")
    memory_log = (run_dir / "memory-server.log").open("wb")
    processes: list[subprocess.Popen[bytes]] = []
    try:
        processes.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "pokemon_agent.mcp_servers.world_server",
                    "--rom",
                    str(settings.rom),
                    "--port",
                    "18767",
                ],
                cwd=ROOT,
                stdout=world_log,
                stderr=subprocess.STDOUT,
            )
        )
        processes.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "pokemon_agent.mcp_servers.memory_server",
                    "--config",
                    str(runtime_config),
                    "--port",
                    "18766",
                ],
                cwd=ROOT,
                stdout=memory_log,
                stderr=subprocess.STDOUT,
            )
        )
        deadline = time.monotonic() + 120
        _wait_ready(f"{settings.world_server_url}/health", deadline, processes)
        _wait_ready(f"{settings.memory_server_url}/health", deadline, processes)
    except Exception:
        _stop_services(processes, [world_log, memory_log])
        raise
    return processes, [world_log, memory_log]


def _gate_start(game: WorldMcpTool, settings: SeedSettings) -> str:
    """Load the read-only starting save and enforce its hash and exact first frame."""
    state_hash = hashlib.sha256(settings.start_state.read_bytes()).hexdigest().upper()
    if state_hash != settings.expected_sha256:
        raise RuntimeError("starting state SHA-256 mismatch")
    game.use_start_state(settings.start_state)
    game.reset()
    observation = game.perceive_task().observation
    place = observation.place
    actual = {
        "map_name": place.map_name if place else None,
        "map_id": place.map_id if place else None,
        "x": place.x if place else None,
        "y": place.y if place else None,
        "scene": observation.scene.value,
    }
    if actual != settings.expected_start:
        raise RuntimeError("starting observation did not match the configured gate")
    game.release_lease()
    return state_hash


def _ram_has_map(ram: RamReadout | None) -> bool:
    """Return the mechanical bag condition using the ROM item ID for Town Map."""
    return ram is not None and any(
        item.item_id == EXPECTED_MAP_ITEM_ID and item.quantity > 0 for item in ram.bag
    )


def _summarize_trace(events: list[TraceEvent], record: RunRecord) -> list[dict[str, Any]]:
    """Count model attempts and collect map acquisition plus trace-linked dialogues."""
    dialogues: list[dict[str, Any]] = []
    calls = 0
    for event in events:
        parsed = parse(event)
        kind = str(parsed.kind)
        if kind in MODEL_CALL_KINDS or kind == "call_failed":
            calls += 1
        if kind != "sense_frame":
            continue
        content = parsed.content
        ram = content.ram
        has_map = _ram_has_map(ram)
        if has_map and record.first_map_seen is None:
            elapsed = (
                max(0.0, event.ended_at - record.run_started_epoch)
                if record.run_started_epoch is not None
                else None
            )
            record.first_map_seen = {
                "wall_clock_s": elapsed,
                "step": parsed.meta.step,
                "model_call_count": calls,
                "trace_uuid": event.uuid,
            }
        if ram is not None and ram.decoded.dialog_text.strip():
            dialogues.append(
                {
                    "trace_uuid": event.uuid,
                    "trace_step": parsed.meta.step,
                    "trace_ended_at": event.ended_at,
                    "dialog_text": ram.decoded.dialog_text,
                    "map_in_bag": has_map,
                }
            )
        if content.place is not None:
            record.final_map_name = content.place.map_name
        record.bag_has_map = has_map
    record.model_call_count = calls
    if record.first_map_seen is not None:
        acquisition_step = record.first_map_seen["step"]
        for dialogue in dialogues:
            if dialogue["trace_step"] < acquisition_step:
                dialogue["relative_to_map"] = "before"
            elif dialogue["trace_step"] == acquisition_step:
                dialogue["relative_to_map"] = "acquisition_step"
            else:
                dialogue["relative_to_map"] = "after"
    else:
        for dialogue in dialogues:
            dialogue["relative_to_map"] = "map_not_seen_in_trace"
    return dialogues


def _save_final_state(game: WorldMcpTool, record: RunRecord) -> None:
    """Use the existing world MCP save_state operation and verify its response."""
    target = record.run_dir / "state.state"
    envelope = game._client.call_tool_sync("save_state", {"path": str(target)})
    if envelope.get("ok") is not True:
        raise RuntimeError("world MCP rejected final state save")
    response = FromHarnessToGameToolSaveStateResp.model_validate(envelope["data"])
    content = Path(response.path).read_bytes()
    if len(content) != response.size:
        raise OSError("saved state byte count did not match SaveStateResp")
    record.state_size = response.size
    record.state_sha256 = hashlib.sha256(content).hexdigest().upper()


def _copy_memory(record: RunRecord) -> None:
    """Copy the isolated live memory store into the requested final memory folder."""
    source = record.run_dir / "memory-live"
    destination = record.run_dir / "memory"
    if source.is_dir():
        shutil.copytree(source, destination, dirs_exist_ok=True)
    else:
        destination.mkdir(parents=True, exist_ok=True)


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write one UTF-8 JSON artifact with readable indentation."""
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _stop_services(processes: list[subprocess.Popen[bytes]], logs: list[Any]) -> None:
    """Stop only the two service processes started by this run and close their logs."""
    for process in reversed(processes):
        if process.poll() is None:
            process.terminate()
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
    for log in logs:
        log.close()


def _elapsed(record: RunRecord) -> float:
    """Return the monotonic run duration, excluding setup and final artifact copies."""
    if record.run_started_monotonic is None:
        return 0.0
    return max(0.0, time.monotonic() - record.run_started_monotonic)


def _finalize(
    record: RunRecord,
    harness: RunHarness | None,
    game: WorldMcpTool | None,
) -> None:
    """Read the final trace/frame and attempt all required artifacts independently."""
    if harness is not None:
        try:
            record.events = harness.read_events({"run_id": record.run_id})
            dialogues = _summarize_trace(record.events, record)
            if record.first_map_seen is not None:
                record.stop_reason = "map_acquired"
            _write_json(
                record.run_dir / "map_dialogue_trace.json",
                {
                    "run_id": record.run_id,
                    "map_item_id": EXPECTED_MAP_ITEM_ID,
                    "map_item_name": item_name(EXPECTED_MAP_ITEM_ID),
                    "first_map_seen": record.first_map_seen,
                    "dialogues": dialogues,
                },
            )
        except Exception as error:
            record.artifact_errors.append(f"trace:{type(error).__name__}")
    if game is not None:
        try:
            final_frame = game.perceive_task()
            place = final_frame.observation.place
            if place is not None:
                record.final_map_name = place.map_name
            record.bag_has_map = _ram_has_map(final_frame.ram)
        except Exception as error:
            record.artifact_errors.append(f"final_observation:{type(error).__name__}")
        try:
            _save_final_state(game, record)
        except Exception as error:
            record.artifact_errors.append(f"state:{type(error).__name__}")
    try:
        _copy_memory(record)
    except Exception as error:
        record.artifact_errors.append(f"memory:{type(error).__name__}")
    _write_resume(record)


def _write_resume(record: RunRecord) -> None:
    """Write the machine-readable continuation record without any manual verdict."""
    _write_json(
        record.run_dir / "resume.json",
        {
            "run_id": record.run_id,
            "start_state_sha256": record.start_state_sha256,
            "final_map_name": record.final_map_name,
            "bag_has_map": record.bag_has_map,
            "wall_clock_s": _elapsed(record),
            "model_call_count": record.model_call_count,
            "first_map_seen": record.first_map_seen,
            "run_termination": record.run_termination,
            "stop_reason": record.stop_reason,
            "state_path": str(record.run_dir / "state.state"),
            "state_size": record.state_size,
            "state_sha256": record.state_sha256,
            "memory_path": str(record.run_dir / "memory"),
            "artifact_errors": record.artifact_errors,
            "exception_type": record.exception_type,
        },
    )


def _set_stop_reason(record: RunRecord, result: RunResult) -> None:
    """Translate run termination while leaving the mechanical map verdict in trace data."""
    termination = str(result.termination)
    record.run_termination = termination
    if record.first_map_seen is not None:
        record.stop_reason = "map_acquired"
    elif termination == "time_exhausted":
        record.stop_reason = "wall_clock_timeout"
    elif termination == "budget_exhausted":
        record.stop_reason = "budget_exhausted"
    else:
        record.stop_reason = termination


def main() -> int:
    """Run one configured seed episode and finalize recoverable artifacts."""
    settings = _load_settings()
    run_dir = settings.output_root / "run1-seed" / datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
    run_dir.mkdir(parents=True, exist_ok=False)
    record = RunRecord(run_id=settings.run_id, run_dir=run_dir)
    runtime_config = run_dir / "runtime-config.json"
    processes: list[subprocess.Popen[bytes]] = []
    logs: list[Any] = []
    harness = None
    game: WorldMcpTool | None = None
    exit_code = 0
    try:
        record.start_state_sha256 = (
            hashlib.sha256(settings.start_state.read_bytes()).hexdigest().upper()
        )
        if record.start_state_sha256 != settings.expected_sha256:
            raise RuntimeError("starting state SHA-256 mismatch")
        env_path = MAIN_ROOT / ".env"
        if not _key_is_present(env_path):
            raise RuntimeError("DEEPSEEK_API_KEY is missing")
        load_env_file(env_path)
        runtime_config = _write_runtime_config(settings, record)
        processes, logs = _start_services(settings, runtime_config, run_dir)
        harness, game = build_real(config=[runtime_config])
        _gate_start(game, settings)
        record.run_started_epoch = time.time()
        record.run_started_monotonic = time.monotonic()
        result = harness.run(
            settings.run_id,
            [],
            run_goal=Goal(
                goal="取得地图道具",
                success_criteria="背包中出现地图道具（TOWN MAP，item_id 5）即达成目标。",
            ),
        )
        _set_stop_reason(record, result)
    except BaseException as error:
        exit_code = 1
        record.exception_type = type(error).__name__
        if record.stop_reason == "not_started":
            record.stop_reason = "exception"
        try:
            (record.run_dir / "python-traceback.txt").write_text(
                traceback.format_exc(), encoding="utf-8"
            )
        except OSError as trace_error:
            record.artifact_errors.append(
                f"python_traceback:{type(trace_error).__name__}:{trace_error}"
            )
    finally:
        try:
            _finalize(record, harness, game)
        finally:
            _stop_services(processes, logs)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

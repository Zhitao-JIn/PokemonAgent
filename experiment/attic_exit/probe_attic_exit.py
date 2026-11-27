"""Run the authorized attic exit probe through the project's real build entry."""

from __future__ import annotations

import contextlib
import json
import logging
import subprocess
import sys
import time
import traceback
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pokemon_agent.brain import Goal
from pokemon_agent.build import build_real
from pokemon_agent.direct.trace.parse import parse
from pokemon_agent.env import load_env_file
from pokemon_agent.schemas.harness import TraceEvent

ROOT = Path(__file__).resolve().parents[2]
MAIN_ROOT = Path(r"D:\Users\GummiGu\PycharmProjects\Pokemon_Agent")
ENV_FILE = MAIN_ROOT / ".env"
PROBE_ROOT = Path(__file__).resolve().parent
GLOBAL_CONFIG = Path(__file__).resolve().parents[2] / "config.json"
ROM = ROOT / "assets" / "rom"


@dataclass(frozen=True)
class ProbeSettings:
    """Values that define one reusable probe run."""

    start_state: Path
    expected_sha256: str
    expected_start: dict[str, Any]
    wall_clock_s: float
    model: str
    run_id: str


def _load_probe_settings() -> tuple[dict[str, Any], ProbeSettings]:
    """Load probe inputs and keep the custom section out of AppConfig."""
    global_config = json.loads(GLOBAL_CONFIG.read_text(encoding="utf-8"))
    experiment = global_config["eval"]["experiments"]["attic_exit"]
    config = dict(experiment["app"])
    probe = dict(experiment["probe"])
    run_id = probe.get("run_id") or (
        f"{probe['run_id_prefix']}-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"
    )
    if Path(run_id).name != run_id or run_id in {".", ".."}:
        raise ValueError("probe.run_id must be a single directory name")
    settings = ProbeSettings(
        start_state=Path(probe["start_state"]),
        expected_sha256=str(probe["expected_sha256"]).upper(),
        expected_start=dict(probe["expected_start"]),
        wall_clock_s=float(probe["wall_clock_s"]),
        model=str(probe["model"]),
        run_id=str(run_id),
    )
    if settings.wall_clock_s <= 0 or not settings.model:
        raise ValueError("probe.wall_clock_s and probe.model must be set")
    return config, settings


def _read_env_key_presence(path: Path) -> bool:
    """Check a named env entry without exposing its value."""
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip().removeprefix("export ")
        if stripped.startswith("DEEPSEEK_API_KEY="):
            return bool(stripped.partition("=")[2].strip().strip("'\""))
    return False


def _write_runtime_config(config: dict[str, Any], settings: ProbeSettings, run_dir: Path) -> Path:
    """Overlay run-specific model, budget, and isolated paths."""
    config["run"]["run_id"] = settings.run_id
    config["budget"]["wall_clock_s"] = settings.wall_clock_s
    for model_name in ("text", "judge", "summary", "plan"):
        config["models"][model_name]["model"] = settings.model
    config["paths"] = {
        "runs_root": str(run_dir.resolve()),
        "trace": "trace",
        "memory": "memory",
        "config_snapshot": "config_snapshot",
    }
    target = run_dir / "runtime-config.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def _git_metadata() -> tuple[str, str]:
    """Read the current branch and commit for the run report."""
    branch = subprocess.run(
        ["git", "-C", str(ROOT), "branch", "--show-current"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout.strip()
    head = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout.strip()
    return branch, head


def _wait_ready(url: str, deadline: float, processes: list[subprocess.Popen[bytes]]) -> None:
    """Wait for an MCP service health endpoint, failing at the startup deadline."""
    while time.monotonic() < deadline:
        stopped = [process.returncode for process in processes if process.poll() is not None]
        if stopped:
            raise RuntimeError(f"MCP service process exited before readiness: {stopped}")
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.25)
    raise TimeoutError(f"MCP service did not become ready: {url}")


def _event_dict(event: TraceEvent) -> dict[str, Any]:
    """Parse an event through the project's typed trace reader."""
    parsed = parse(event)
    return {
        "uuid": parsed.uuid,
        "kind": parsed.kind,
        "type": parsed.type,
        "started_at": parsed.started_at,
        "ended_at": parsed.ended_at,
        "meta": parsed.meta.model_dump(mode="json"),
        "content": parsed.content.model_dump(mode="json"),
    }


def _summarize(events: list[TraceEvent], run_started: float, expected_model: str) -> dict[str, Any]:
    """Compute exit, model usage, stall windows, and parse results from trace."""
    parsed = [_event_dict(event) for event in events]
    models: list[str] = []
    first_exit: dict[str, Any] | None = None
    last_place: dict[str, Any] | None = None
    scenes: list[dict[str, Any]] = []
    stalls: list[dict[str, Any]] = []
    current_scene: str | None = None
    for row in parsed:
        content = row["content"]
        if row["kind"].endswith("_call") and "model" in content:
            models.append(str(content["model"]))
        if row["kind"] == "sense_frame":
            place = content.get("place")
            scene = content.get("scene")
            current_scene = scene
            if place:
                last_place = place
                if first_exit is None and place.get("map_id", 999) <= 36:
                    first_exit = {
                        "map_name": place["map_name"],
                        "map_id": place.get("map_id"),
                        "x": place.get("x"),
                        "y": place.get("y"),
                        "step": int(row["meta"].get("step", 0)),
                        "wall_clock_s": max(0.0, row["ended_at"] - run_started),
                        "model_calls_so_far": len(models),
                    }
            scenes.append({"scene": scene, "time": row["ended_at"]})
        if row["kind"] == "check_stall":
            stalls.append(
                {
                    "time": row["ended_at"],
                    "scene": current_scene,
                    "stall_key": content.get("stall_key"),
                    "stall_count": content.get("stall_count"),
                }
            )
    scene_windows: list[dict[str, Any]] = []
    active: dict[str, Any] | None = None
    for frame in scenes:
        scene = frame["scene"]
        if scene in {"start_menu", "shop", "shop_items"}:
            if active is None or active["scene"] != scene:
                if active is not None:
                    active["duration_s"] = max(0.0, frame["time"] - active["started_at"])
                    scene_windows.append(active)
                active = {"scene": scene, "started_at": frame["time"]}
        elif active is not None:
            active["duration_s"] = max(0.0, frame["time"] - active["started_at"])
            scene_windows.append(active)
            active = None
    if active is not None:
        active["duration_s"] = max(0.0, events[-1].ended_at - active["started_at"])
        scene_windows.append(active)
    unexpected = sorted(set(models) - {expected_model})
    return {
        "trace_event_count": len(events),
        "trace_parse_errors": [],
        "model_call_count": len(models),
        "model_names": models,
        "unexpected_model_names": unexpected,
        "first_exit": first_exit,
        "last_place": last_place,
        "scene_windows": scene_windows,
        "stall_tail": stalls[-20:],
    }


def main() -> int:
    """Run one configured probe and preserve every run artifact."""
    runtime_config, settings = _load_probe_settings()
    run_dir = PROBE_ROOT / "runs" / settings.run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    logging.basicConfig(
        filename=run_dir / "probe.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    logger = logging.getLogger("attic_probe")
    logger.info(
        "run_id=%s wall_clock_limit_s=%s model=%s",
        settings.run_id,
        settings.wall_clock_s,
        settings.model,
    )
    state_hash = __import__("hashlib").sha256(settings.start_state.read_bytes()).hexdigest().upper()
    if state_hash != settings.expected_sha256:
        raise RuntimeError(f"starting state hash mismatch: {state_hash}")
    if not _read_env_key_presence(ENV_FILE):
        raise RuntimeError("DEEPSEEK_API_KEY missing from primary workspace .env")
    load_env_file(ENV_FILE)
    config_path = _write_runtime_config(runtime_config, settings, run_dir)
    world_log = (run_dir / "world-server.log").open("w", encoding="utf-8")
    memory_log = (run_dir / "memory-server.log").open("w", encoding="utf-8")
    processes: list[subprocess.Popen[bytes]] = []
    harness = None
    game = None
    started = 0.0
    stop_reason = "unknown"
    try:
        processes.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "pokemon_agent.mcp_servers.world_server",
                    "--rom",
                    str(ROM),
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
                    str(config_path),
                    "--port",
                    "18766",
                ],
                cwd=ROOT,
                stdout=memory_log,
                stderr=subprocess.STDOUT,
            )
        )
        startup_deadline = time.monotonic() + 120
        _wait_ready("http://127.0.0.1:18767/health", startup_deadline, processes)
        _wait_ready("http://127.0.0.1:18766/health", startup_deadline, processes)
        harness, game = build_real(config=[config_path])
        game.use_start_state(settings.start_state)
        game.reset()
        initial = game.perceive_task().observation
        place = initial.place
        gate = {
            "map_name": place.map_name if place else None,
            "map_id": place.map_id if place else None,
            "x": place.x if place else None,
            "y": place.y if place else None,
            "scene": initial.scene.value,
        }
        (run_dir / "preflight.json").write_text(json.dumps(gate, indent=2), encoding="utf-8")
        if gate != settings.expected_start:
            raise RuntimeError(f"starting observation mismatch: {gate}")
        game.release_lease()
        started = time.time()
        monotonic_start = time.monotonic()
        logger.info("harness_started_at=%s monotonic=%s", started, monotonic_start)
        result = harness.run(
            settings.run_id,
            [],
            run_goal=Goal(
                goal="走出房子",
                success_criteria=(
                    "玩家地图从 REDS_HOUSE_2F 或 REDS_HOUSE_1F 变为室外地图并保持在室外。"
                ),
            ),
        )
        elapsed = time.monotonic() - monotonic_start
        events = harness.read_events({"run_id": settings.run_id})
        summary = _summarize(events, started, settings.model)
        if summary["unexpected_model_names"]:
            raise RuntimeError(f"unexpected model requested: {summary['unexpected_model_names']}")
        stop_reason = (
            "goal_reached" if summary["first_exit"] else result.termination or "wall_clock_deadline"
        )
        branch, head = _git_metadata()
        report = {
            "run_id": settings.run_id,
            "branch": branch,
            "head": head,
            "state_sha256": state_hash,
            "wall_clock_limit_s": settings.wall_clock_s,
            "wall_clock_elapsed_s": elapsed,
            "stop_reason": stop_reason,
            "run_termination": result.termination,
            "result": result.model_dump(mode="json"),
            **summary,
            "events": [event.model_dump(mode="json") for event in events],
        }
        (run_dir / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        logger.info(
            "run_finished elapsed_s=%.3f model_calls=%s stop_reason=%s",
            elapsed,
            summary["model_call_count"],
            stop_reason,
        )
        print(
            json.dumps(
                {key: value for key, value in report.items() if key != "events"},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    except BaseException:
        stop_reason = "exception"
        logger.exception("probe failed")
        (run_dir / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise
    finally:
        if game is not None:
            with contextlib.suppress(OSError, RuntimeError):
                game.release_lease()
        if harness is not None:
            try:
                events = harness.read_events({"run_id": settings.run_id})
                parsed = [_event_dict(event) for event in events]
                (run_dir / "trace-parsed.json").write_text(
                    json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                (run_dir / "trace-raw.json").write_text(
                    json.dumps(
                        [event.model_dump(mode="json") for event in events],
                        ensure_ascii=False,
                        indent=2,
                    ),
                    encoding="utf-8",
                )
            except (OSError, ValueError, RuntimeError):
                logger.exception("trace readback failed")
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        world_log.close()
        memory_log.close()


if __name__ == "__main__":
    raise SystemExit(main())

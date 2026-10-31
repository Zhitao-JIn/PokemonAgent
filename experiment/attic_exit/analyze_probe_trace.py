"""Read a saved attic probe trace and print timing, action, and error summaries."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from pokemon_agent.direct.trace.parse import parse
from pokemon_agent.schemas.harness import TraceEvent


def _read_events(trace_root: Path) -> tuple[list[Any], list[dict[str, str]]]:
    """Parse trace files with the project's typed parser and retain parse failures."""
    events: list[Any] = []
    errors: list[dict[str, str]] = []
    for path in sorted(trace_root.glob("*.json")):
        try:
            raw = TraceEvent.model_validate_json(path.read_text(encoding="utf-8"))
            events.append(parse(raw))
        except (OSError, ValueError, TypeError) as error:
            errors.append({"file": path.name, "error": f"{type(error).__name__}: {error}"})
    return sorted(events, key=lambda event: (event.ended_at, event.uuid)), errors


def _call_analysis(events: list[Any]) -> dict[str, Any]:
    """Summarize completed model-call events and their recorded latency."""
    calls: list[dict[str, Any]] = []
    for event in events:
        content = event.content.model_dump(mode="json")
        if not event.kind.endswith("_call") or "model" not in content:
            continue
        calls.append(
            {
                "kind": event.kind,
                "step": event.meta.step,
                "model": content["model"],
                "ok": content.get("ok"),
                "seconds": max(0.0, event.ended_at - event.started_at),
                "started_at": event.started_at,
                "ended_at": event.ended_at,
            }
        )
    by_kind: dict[str, dict[str, float | int]] = {}
    for kind in sorted({call["kind"] for call in calls}):
        durations = sorted(call["seconds"] for call in calls if call["kind"] == kind)
        p95_index = min(math.ceil(0.95 * len(durations)) - 1, len(durations) - 1)
        by_kind[kind] = {
            "count": len(durations),
            "total_s": round(sum(durations), 3),
            "mean_s": round(statistics.mean(durations), 3),
            "median_s": round(statistics.median(durations), 3),
            "p95_s": round(durations[p95_index], 3),
            "max_s": round(durations[-1], 3),
        }
    return {
        "model_call_events": len(calls),
        "successful_call_events": sum(
            call["ok"] is True or call["ok"] == "true" for call in calls
        ),
        "failed_call_events": sum(
            call["ok"] is False or call["ok"] == "false" for call in calls
        ),
        "models": dict(Counter(call["model"] for call in calls)),
        "duration_by_kind": by_kind,
        "slowest_calls": [
            {**call, "seconds": round(call["seconds"], 3)}
            for call in sorted(calls, key=lambda call: call["seconds"], reverse=True)[:10]
        ],
        "total_call_s": round(sum(call["seconds"] for call in calls), 3),
    }


def _event_errors(events: list[Any]) -> dict[str, Any]:
    """Collect explicit failures, script failures, and budget-skipped work."""
    failures: list[dict[str, Any]] = []
    script_failures: list[dict[str, Any]] = []
    map_changes: list[dict[str, Any]] = []
    for event in events:
        content = event.content.model_dump(mode="json")
        if event.kind in {"call_failed", "call_exhausted", "run_error"}:
            failures.append(
                {
                    "kind": event.kind,
                    "step": event.meta.step,
                    "at": event.ended_at,
                    "details": content,
                }
            )
        if event.kind == "act_call" and content.get("code") == "map_changed":
            map_changes.append(
                {
                    "step": event.meta.step,
                    "script": content.get("script"),
                    "args": content.get("args", {}),
                    "observed_places": _observed_places(content),
                }
            )
        elif event.kind == "act_call" and content.get("ok") in (False, "false"):
            script_failures.append(
                {
                    "step": event.meta.step,
                    "script": content.get("script"),
                    "args": content.get("args", {}),
                    "code": content.get("code"),
                    "details": content.get("data"),
                }
            )
    return {
        "failures": failures,
        "script_failures": script_failures,
        "map_changes": map_changes,
        "budget_skipped_events": sum(event.kind == "budget_skipped" for event in events),
    }


def _action_history(events: list[Any]) -> list[dict[str, Any]]:
    """Extract chosen action and execution outcome without prompts or screenshots."""
    actions: list[dict[str, Any]] = []
    for event in events:
        if event.kind != "act_call":
            continue
        content = event.content.model_dump(mode="json")
        actions.append(
            {
                "step": event.meta.step,
                "script": content.get("script"),
                "args": content.get("args", {}),
                "sequence": content.get("sequence", []),
                "ok": content.get("ok"),
                "code": content.get("code"),
                "observed_places": _observed_places(content),
            }
        )
    return actions


def _observed_places(content: dict[str, Any]) -> list[dict[str, Any]]:
    """Keep action locations while excluding prompts, images, and unrelated fields."""
    return [
        {
            "map_name": observation.get("place", {}).get("map_name"),
            "map_id": observation.get("place", {}).get("map_id"),
            "x": observation.get("place", {}).get("x"),
            "y": observation.get("place", {}).get("y"),
        }
        for observation in content.get("observations") or []
    ]


def _log_span(run_dir: Path) -> float | None:
    """Return the first-to-last timestamp span in the run's probe log."""
    log_path = run_dir / "probe.log"
    if not log_path.exists():
        return None
    timestamps: list[datetime] = []
    for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if len(line) < 23:
            continue
        try:
            timestamps.append(datetime.strptime(line[:23], "%Y-%m-%d %H:%M:%S,%f"))
        except ValueError:
            continue
    if len(timestamps) < 2:
        return None
    return round((max(timestamps) - min(timestamps)).total_seconds(), 3)


def analyze(run_dir: Path) -> dict[str, Any]:
    """Analyze one completed or interrupted probe directory without modifying it."""
    trace_root = run_dir / "trace" if (run_dir / "trace").is_dir() else run_dir
    events, parse_errors = _read_events(trace_root)
    if not events:
        return {"run_dir": str(run_dir), "trace_event_count": 0, "parse_errors": parse_errors}
    counts = Counter(event.kind for event in events)
    starts = [event.ended_at for event in events if event.kind == "run_start"]
    trace_start = min(starts) if starts else min(event.started_at for event in events)
    trace_end = max(event.ended_at for event in events)
    places: list[dict[str, Any]] = []
    for event in events:
        if event.kind != "sense_frame":
            continue
        place = event.content.model_dump(mode="json").get("place")
        if place:
            places.append(
                {
                    "at": event.ended_at,
                    "step": event.meta.step,
                    "map_name": place.get("map_name"),
                    "map_id": place.get("map_id"),
                    "x": place.get("x"),
                    "y": place.get("y"),
                }
            )
    timeout_count = sum(
        event.kind == "call_failed"
        and event.content.model_dump(mode="json").get("exception") == "ToolTimeout"
        for event in events
    )
    run_errors = [
        event.content.model_dump(mode="json").get("error")
        for event in events
        if event.kind == "run_error"
    ]
    runtime_config_path = run_dir / "runtime-config.json"
    wall_clock_limit = None
    if runtime_config_path.exists():
        config = json.loads(runtime_config_path.read_text(encoding="utf-8"))
        wall_clock_limit = config.get("budget", {}).get("wall_clock_s")
    calls = _call_analysis(events)
    return {
        "run_dir": str(run_dir),
        "trace_event_count": len(events),
        "parse_errors": parse_errors,
        "event_counts": dict(sorted(counts.items())),
        "wall_clock_limit_s": wall_clock_limit,
        "trace_span_s": round(trace_end - trace_start, 3),
        "probe_log_span_s": _log_span(run_dir),
        "model_calls": calls,
        "provider_timeout_failures": timeout_count,
        "error_summary": _event_errors(events),
        "actions": _action_history(events),
        "last_place": places[-1] if places else None,
        "recent_places": places[-8:],
        "run_errors": run_errors,
    }


def main() -> int:
    """Print a compact JSON analysis for the requested probe run directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path, help="probe run directory containing trace/")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(json.dumps(analyze(args.run_dir), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""CP5 指标：只读 trace，算 (a)(b)(c) 与 (d)，输出 JSON（不调模型、不改被测对象）。

口径（与 spec 第五节一致）：

- (a) 同一无响应键的连续重复次数：某个按键动作前后观测在「位置（map_id,x,y）/ scene /
  overlay / 光标 / 对话文字」上完全相同，且连续出现同一个键，取最长长度；每个 task 一个值，
  run 取所有 task 的最大值。位置与 overlay/光标/对话文字就是 `Observation.stall_key()` 的口径，
  另加 scene（C4 的字段清单）。
- (b) 选 RED's PC 的次数：主菜单上（overlay=choice、光标 `RED's PC`）按 `a` 后进入
  `Accessed my PC.` 的次数。同一次进入内的连续帧只算 1 次，所以只数
  「按前是 choice/RED's PC、按后是 Accessed my PC.」这一个跳变。
- (c) 使用 `pc_*` 脚本的 task 占比：task 里至少有一个脚本动作（`act_call` 带 `script` 字段，
  且脚本名以 `pc_` 开头）的 task 数 / task 总数。只报告。
- (d) 终局通过率：从 `.eval` 的 `e2e_scorer.metadata.attempts[].mechanical_outcome` 读；
  `null` 记 unjudgeable（该 time 的 trace 未闭合，判据本身判不了）。

脚本只读 `runs/*/trace/*.json` 与可选的 `.eval`，不写输入目录。
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable, Sequence
from pathlib import Path

BUTTON_KEYS = frozenset({"a", "b", "up", "down", "left", "right", "start", "select"})
STALL_FIELDS = ("place", "scene", "overlay", "cursor", "dialog_text")


def read_events(trace_dir: Path) -> list[dict[str, object]]:
    """按 seq 排序读出一次运行的全部 trace 事件。"""
    events = [json.loads(p.read_text(encoding="utf-8-sig")) for p in trace_dir.glob("*.json")]
    events.sort(key=lambda event: int(event["seq"]))
    return events


def decode(event: dict[str, object]) -> dict[str, object]:
    """trace 的 content 是 JSON 字符串；统一解成 dict。"""
    content = event.get("content")
    if isinstance(content, str):
        return json.loads(content) if content else {}
    return content if isinstance(content, dict) else {}


def meta_of(event: dict[str, object]) -> dict[str, object]:
    """trace 的 meta 与 content 一样是 JSON 字符串。"""
    meta = event.get("meta")
    if isinstance(meta, str):
        return json.loads(meta) if meta else {}
    return meta if isinstance(meta, dict) else {}


def frame_key(content: dict[str, object]) -> tuple[object, ...]:
    """停摆键同口径 + scene：位置、scene、overlay、光标、对话文字。"""
    facts = content.get("facts") or {}
    place = content.get("place") or {}
    assert isinstance(facts, dict) and isinstance(place, dict)
    return (
        place.get("map_id"),
        place.get("x"),
        place.get("y"),
        content.get("scene"),
        facts.get("overlay"),
        facts.get("cursor"),
        facts.get("dialog_text"),
    )


def action_of(content: dict[str, object]) -> tuple[str, bool]:
    """返回 (动作名, 是否脚本动作)。按钮动作取 `sequence[0].name`。"""
    script = content.get("script")
    if isinstance(script, str):
        return script, True
    sequence = content.get("sequence") or []
    if isinstance(sequence, list) and sequence and isinstance(sequence[0], dict):
        return str(sequence[0].get("name", "")), False
    return "", False


def facts_of(content: dict[str, object]) -> dict[str, object]:
    facts = content.get("facts") or {}
    return facts if isinstance(facts, dict) else {}


def pairs(events: Sequence[dict[str, object]]) -> list[dict[str, object]]:
    """把每个 act 与它前后的最近一帧配对；缺前/后帧的 act 记 `paired=False`。"""
    frames = [
        (index, event) for index, event in enumerate(events) if event["kind"] == "sense_frame"
    ]
    out: list[dict[str, object]] = []
    for index, event in enumerate(events):
        if event["kind"] != "act_call":
            continue
        content = decode(event)
        name, is_script = action_of(content)
        before = next((f for i, f in reversed(frames) if i < index), None)
        after = next((f for i, f in frames if i > index), None)
        meta = meta_of(event)
        out.append(
            {
                "seq": int(event["seq"]),
                "task_id": str(meta.get("task_id", "")),
                "name": name,
                "script": is_script,
                "solution": bool(is_script and name.startswith("pc_")),
                "before": frame_key(decode(before)) if before else None,
                "after": frame_key(decode(after)) if after else None,
                "before_facts": facts_of(decode(before)) if before else None,
                "after_facts": facts_of(decode(after)) if after else None,
            }
        )
    return out


def longest_noop_run(acts: Iterable[dict[str, object]]) -> int:
    """同一按键连续无变化的长度（脚本动作与有变化的动作都会打断计数）。"""
    best = 0
    run = 0
    prev_name = ""
    for act in acts:
        unchanged = act["before"] is not None and act["before"] == act["after"]
        name = str(act["name"])
        if unchanged and not act["script"] and name == prev_name:
            run += 1
        elif unchanged and not act["script"]:
            run = 1
        else:
            run = 0
        prev_name = name
        best = max(best, run)
    return best


def red_pc_picks(acts: Iterable[dict[str, object]]) -> list[int]:
    """主菜单 choice/`RED's PC` 上按 a、随后进入 `Accessed my PC.` 的 seq 列表。"""
    hits: list[int] = []
    for act in acts:
        if act["script"] or act["name"] != "a":
            continue
        before = act["before_facts"]
        after = act["after_facts"]
        if not isinstance(before, dict) or not isinstance(after, dict):
            continue
        entered = (
            before.get("overlay") == "choice"
            and before.get("cursor") == "RED's PC"
            and str(after.get("dialog_text", "")).startswith("Accessed my PC.")
        )
        if entered:
            hits.append(int(act["seq"]))
    return hits


def task_bounds(events: Sequence[dict[str, object]]) -> dict[str, dict[str, object]]:
    """每个 task 的目标与收场事件（`task_start` / `task_end` / `task_error`）。"""
    out: dict[str, dict[str, object]] = {}
    for event in events:
        kind = event["kind"]
        if kind not in {"task_start", "task_end", "task_error"}:
            continue
        meta = meta_of(event)
        task_id = str(meta.get("task_id", ""))
        if not task_id:
            continue
        slot = out.setdefault(task_id, {"start": None, "end": None, "error": None})
        slot[kind.split("_")[1]] = decode(event)
    return out


def scan_run(run_dir: Path) -> dict[str, object]:
    """一次运行：逐 task 指标 + 运行级汇总。"""
    trace_dir = run_dir / "trace"
    events = read_events(trace_dir)
    acts = pairs(events)
    bounds = task_bounds(events)
    by_task: dict[str, list[dict[str, object]]] = {}
    for act in acts:
        by_task.setdefault(str(act["task_id"]), []).append(act)

    tasks: list[dict[str, object]] = []
    for task_id, items in by_task.items():
        picks = red_pc_picks(items)
        scripts = [act["seq"] for act in items if act["script"]]
        tasks.append(
            {
                "task_id": task_id,
                "acts": len(items),
                "buttons": sum(1 for act in items if not act["script"]),
                "scripts": scripts,
                "uses_pc_script": any(act["solution"] for act in items),
                "max_noop_run": longest_noop_run(items),
                "red_pc_picks": picks,
                "goal": (bounds.get(task_id, {}).get("start") or {}).get("goal"),
                "termination": (bounds.get(task_id, {}).get("end") or {}).get("termination"),
                "steps_used": (bounds.get(task_id, {}).get("end") or {}).get("steps_used"),
                "error": (bounds.get(task_id, {}).get("error") or {}).get("reason"),
            }
        )
    tasks.sort(key=lambda task: min(act["seq"] for act in by_task[str(task["task_id"])]))

    models = sorted(
        {
            str(decode(event).get("model"))
            for event in events
            if event.get("type") == "model_call" and decode(event).get("model")
        }
    )
    duration = None
    if events:
        start = float(str(events[0]["started_at"]))
        end = float(str(events[-1]["ended_at"]))
        duration = round(end - start, 1)

    def options_seen(label: str) -> list[int]:
        return [
            int(event["seq"])
            for event in events
            if event["kind"] == "sense_frame"
            and label in (facts_of(decode(event)).get("options") or [])
        ]

    snapshots = (
        sorted((run_dir / "config_snapshots").glob("*"))
        if (run_dir / "config_snapshots").is_dir()
        else []
    )
    return {
        "run_dir": run_dir.as_posix(),
        "run_id": run_dir.name,
        "events": len(events),
        "wall_clock_s": duration,
        "models": models,
        "config_snapshots": [p.name for p in snapshots],
        "tasks": tasks,
        "summary": {
            "tasks": len(tasks),
            "acts": len(acts),
            "max_noop_run": max((int(task["max_noop_run"]) for task in tasks), default=0),
            "red_pc_picks": sum(len(task["red_pc_picks"]) for task in tasks),
            "pc_script_tasks": sum(1 for task in tasks if task["uses_pc_script"]),
            "pc_script_ratio": round(
                sum(1 for task in tasks if task["uses_pc_script"]) / len(tasks), 4
            )
            if tasks
            else 0.0,
            "storage_menu_seqs": options_seen("WITHDRAW PKMN"),
            "box_frames": [
                int(event["seq"])
                for event in events
                if event["kind"] == "sense_frame"
                and "BOX  3" in str(facts_of(decode(event)).get("screen", ""))
            ],
            "pidgey_seqs": [
                int(event["seq"])
                for event in events
                if event["kind"] == "sense_frame"
                and "PIDGEY" in str(decode(event).get("screen") or "")
            ],
        },
    }


def eval_outcomes(eval_log: Path) -> list[dict[str, object]]:
    """从 `.eval` 的 e2e_scorer metadata 取每个 time 的机械判定。"""
    from inspect_ai.log import read_eval_log

    log = read_eval_log(str(eval_log))
    out: list[dict[str, object]] = []
    for sample in log.samples or []:
        score = (sample.scores or {}).get("e2e_scorer")
        metadata = getattr(score, "metadata", None) or {}
        for attempt in metadata.get("attempts", []):
            metrics = attempt.get("e2e_metrics") or {}
            out.append(
                {
                    "time_index": attempt.get("time_index"),
                    "run_id": attempt.get("run_id"),
                    "mechanical_outcome": metrics.get("mechanical_outcome"),
                    "run_status": metrics.get("run_status"),
                    "trace_complete": metrics.get("trace_complete"),
                }
            )
    return out


def main(argv: Sequence[str] | None = None) -> int:
    """解析参数、扫描运行目录、写出 JSON 与可读摘要。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs-root", type=Path, required=True)
    parser.add_argument("--eval-log", type=Path)
    parser.add_argument("--label", default="")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)

    runs = [
        scan_run(path)
        for path in sorted((args.runs_root / "runs").glob("*"))
        if (path / "trace").is_dir()
    ]
    payload: dict[str, object] = {
        "label": args.label,
        "runs_root": args.runs_root.as_posix(),
        "runs": runs,
        "outcomes": eval_outcomes(args.eval_log) if args.eval_log else [],
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

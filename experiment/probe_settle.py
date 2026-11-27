"""一次性判稳采集与离线评估探针；不修改生产模块。"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pokemon_agent.world.pyboy_world import PyBoyWorld  # noqa: E402
from pokemon_agent.world.scene import classify_scene  # noqa: E402
from pokemon_agent.world.screen_text import overlay_of  # noqa: E402
from pokemon_agent.world.scripts.console_adapter import WorldConsoleAdapter  # noqa: E402

POLL = 4
WINDOW_FRAMES = 2400
VALIDATION_FRAMES = 600
PRESSES = 12
Q_VALUES = (24, 60, 120, 180, 240, 360, 480)
T_VALUES = (900, 1200, 1800)
SCENE_GROUPS = ("战斗类", "治疗存档", "其余")
BATTLE_SCENES = {"battle", "battle_menu", "battle_switch"}
STATE_ROOT = ROOT / "evals" / "agent_goal_run" / "dataset" / "v20261021_retest5" / "states"
ROM = ROOT / "assets" / "rom"
OLD_REPORT = ROOT / "experiment" / "probe_settle_report2.json"
REPORT = ROOT / "experiment" / "probe_settle_report3.json"
PROGRESS = ROOT / "experiment" / "probe_settle_progress.json"


def scene_value(text: object, memory: object) -> str:
    """用同一份屏幕解码和当前内存分类场合。"""
    scene = classify_scene(text, memory)
    return str(getattr(scene, "value", scene))


def snapshot(console: WorldConsoleAdapter, frame: int) -> dict:
    """单次解码后生成判稳、场合和报告共用的完整采样。"""
    text = console.read()
    place = console.pos()
    overlay = overlay_of(text).value
    overlay_name = {"dialog": "对话", "choice": "菜单", "none": "无"}.get(
        str(overlay), str(overlay)
    )
    return {
        "frame": frame,
        "screen": text.screen,
        "arrow": "▼" in text.screen,
        "position": {"map_id": place.map_id, "x": place.x, "y": place.y},
        "overlay": overlay_name,
        "hp_lines": [line for line in text.screen.splitlines() if "HP:" in line],
        "in_battle": text.in_battle,
        "task_scene": scene_value(text, console.memory),
        "dialog_text": text.dialog_text,
        "options": text.options,
    }


def production_key(sample: dict) -> tuple[str, dict]:
    """生产判据：整屏去掉 ▼ 后的文字与玩家位置。"""
    return sample["screen"].replace("▼", " "), sample["position"]


def changed_snapshot(sample: dict, previous: dict | None) -> bool:
    """判断任一记录字段是否变化，frame 元数据不参与比较。"""
    return previous is None or any(sample[key] != previous[key] for key in sample if key != "frame")


def compress_samples(samples: list[dict]) -> list[dict]:
    """保留每个相对上一个采样点有任一字段变化的完整快照。"""
    output = []
    previous = None
    for sample in samples:
        if changed_snapshot(sample, previous):
            output.append(sample)
        previous = sample
    return output


def observe(console: WorldConsoleAdapter) -> list[dict]:
    """按 4 帧采样到 2400 帧。"""
    samples = []
    for frame in range(POLL, WINDOW_FRAMES + 1, POLL):
        console.tick(POLL)
        samples.append(snapshot(console, frame))
    return samples


def last_production_change(samples: list[dict]) -> int:
    """返回最后一次屏幕/位置变化帧；观察窗内未变化时为 0。"""
    last = 0
    previous = None
    for sample in samples:
        key = production_key(sample)
        if previous is not None and key != previous:
            last = sample["frame"]
        previous = key
    return last


def old_samples_by_frame(old_press: dict) -> dict[int, dict]:
    """把旧报告的变化快照向前填充，恢复 4 帧采样序列。"""
    changes = old_press["samples"]
    if not changes:
        return {}
    output = {}
    cursor = 0
    current = changes[0]
    for frame in range(POLL, VALIDATION_FRAMES + 1, POLL):
        while cursor + 1 < len(changes) and changes[cursor + 1]["frame"] <= frame:
            cursor += 1
            current = changes[cursor]
        output[frame] = current
    return output


def compare_determinism(states: list[dict], old_report: dict) -> dict:
    """逐点核对新旧前 600 帧的要求字段。"""
    old_states = {state["state"]: state for state in old_report["states"]}
    mismatches = []
    equal_presses = 0
    compared = 0
    fields = ("screen", "position", "overlay", "arrow", "hp_lines")
    for state in states:
        prior = old_states[state["state"]]
        old_presses = {press["n"]: press for press in prior["presses"]}
        for press in state["presses"]:
            compared += 1
            old_points = old_samples_by_frame(old_presses[press["n"]])
            new_points = {sample["frame"]: sample for sample in press["samples"]}
            previous_new = press["samples"][0]
            first_mismatch = None
            for frame in range(POLL, VALIDATION_FRAMES + 1, POLL):
                while previous_new["frame"] < frame:
                    later = next(
                        (
                            sample
                            for sample in press["samples"]
                            if sample["frame"] > previous_new["frame"] and sample["frame"] <= frame
                        ),
                        None,
                    )
                    if later is None:
                        break
                    previous_new = later
                current = new_points.get(frame, previous_new)
                old = old_points[frame]
                differences = [field for field in fields if old.get(field) != current.get(field)]
                if differences:
                    first_mismatch = {
                        "frame": frame,
                        "fields": differences,
                        "old": {field: old.get(field) for field in fields},
                        "new": {field: current.get(field) for field in fields},
                    }
                    break
            if first_mismatch is None:
                equal_presses += 1
            else:
                mismatches.append(
                    {
                        "state": state["state"],
                        "press": press["n"],
                        "first_mismatch": first_mismatch,
                    }
                )
    return {
        "compared_presses": compared,
        "identical_presses": equal_presses,
        "mismatched_presses": len(mismatches),
        "mismatches": mismatches,
    }


def sticky_battle(pre_scene: str, samples: list[dict]) -> bool:
    """按键前场合或等待期任一采样为战斗类即粘性标记。"""
    return pre_scene in BATTLE_SCENES or any(
        sample["task_scene"] in BATTLE_SCENES for sample in samples
    )


def classify_group(old_category: str, is_battle: bool) -> str:
    """映射到实验规定的战斗类、治疗存档、其余。"""
    if is_battle:
        return "战斗类"
    if old_category == "治疗":
        return "治疗存档"
    return "其余"


def reconstruct(changes: list[dict], duration: int) -> list[dict]:
    """从变化快照重建完整的 4 帧序列。"""
    if not changes:
        return []
    output = []
    cursor = 0
    current = changes[0]
    for frame in range(POLL, duration + 1, POLL):
        while cursor + 1 < len(changes) and changes[cursor + 1]["frame"] <= frame:
            cursor += 1
            current = changes[cursor]
        output.append({**current, "frame": frame})
    return output


def simulate(samples: list[dict], q_frames: int, total_budget: int, start: str) -> dict:
    """按总真实帧预算与静止时长 Q 离线模拟一个起点。"""
    first_sample_frame = 64 if start == "生产起点" else POLL
    last_change_frame = None
    previous_key = None
    settled_at = None
    for sample in samples:
        frame = sample["frame"]
        if frame < first_sample_frame:
            continue
        if frame > total_budget:
            break
        key = production_key(sample)
        if key != previous_key:
            last_change_frame = frame
            previous_key = key
        if frame - last_change_frame >= q_frames:
            settled_at = frame
            break
    early = False
    if settled_at is not None:
        early = any(
            production_key(sample) != production_key_at(samples, settled_at)
            for sample in samples
            if sample["frame"] > settled_at
        )
    return {"settled": settled_at is not None, "settled_frame": settled_at, "early": early}


def production_key_at(samples: list[dict], frame: int) -> tuple[str, dict]:
    """取得指定帧的生产比较键。"""
    current = samples[0]
    for sample in samples:
        if sample["frame"] > frame:
            break
        current = sample
    return production_key(current)


def rule_table(states: list[dict]) -> list[dict]:
    """离线计算全部 Q、T、起点与场合组的结果。"""
    grouped: dict[str, list[tuple[dict, dict]]] = {name: [] for name in SCENE_GROUPS}
    for state in states:
        for press in state["presses"]:
            group = press["group"]
            full = reconstruct(press["samples"], WINDOW_FRAMES)
            grouped[group].append((press, {"sequence": full}))
    rows = []
    for q_frames in Q_VALUES:
        for total_budget in T_VALUES:
            for start in ("生产起点", "立即采样"):
                for group in SCENE_GROUPS:
                    outcomes = [
                        simulate(data["sequence"], q_frames, total_budget, start)
                        for _, data in grouped[group]
                    ]
                    settled_frames = [
                        outcome["settled_frame"]
                        for outcome in outcomes
                        if outcome["settled_frame"] is not None
                    ]
                    rows.append(
                        {
                            "Q": q_frames,
                            "T": total_budget,
                            "start": start,
                            "group": group,
                            "early": sum(outcome["early"] for outcome in outcomes),
                            "timeout": sum(not outcome["settled"] for outcome in outcomes),
                            "average_wait_frames": round(
                                sum(settled_frames) / len(settled_frames), 2
                            )
                            if settled_frames
                            else None,
                            "max_wait_frames": max(settled_frames) if settled_frames else None,
                            "settled": len(settled_frames),
                            "samples": len(outcomes),
                        }
                    )
    return rows


def old_categories(old_report: dict) -> dict[str, str]:
    """读取旧报告中每个存档的分组标签。"""
    return {state["state"]: state["scene"] for state in old_report["states"]}


def analyse_scenes(states: list[dict], old_report: dict) -> dict:
    """校验战斗粘性分类并汇总每个存档的 TaskScene 分布。"""
    categories = old_categories(old_report)
    mismatches = []
    expected_battle = 0
    actual_battle = 0
    per_state = []
    for state in states:
        state_counts = Counter()
        for press in state["presses"]:
            is_battle = sticky_battle(press["pre_action_scene"], press["samples"])
            press["group"] = classify_group(categories[state["state"]], is_battle)
            actual_category_battle = press["group"] == "战斗类"
            expected_category_battle = categories[state["state"]] == "战斗"
            expected_battle += int(expected_category_battle)
            actual_battle += int(actual_category_battle)
            if actual_category_battle != expected_category_battle:
                mismatches.append(
                    {
                        "state": state["state"],
                        "press": press["n"],
                        "pre_action_scene": press["pre_action_scene"],
                        "task_scene_sequence": list(
                            dict.fromkeys(sample["task_scene"] for sample in press["samples"])
                        ),
                        "reason": "粘性战斗标签与旧报告存档类别不一致",
                    }
                )
            state_counts.update(sample["task_scene"] for sample in press["samples"])
        per_state.append(
            {
                "state": state["state"],
                "old_category": categories[state["state"]],
                "task_scene_counts": dict(sorted(state_counts.items())),
            }
        )
    return {
        "expected_battle_press_count": expected_battle,
        "actual_battle_press_count": actual_battle,
        "mismatches": mismatches,
        "per_state_task_scene_counts": per_state,
    }


def write_report(data: dict) -> None:
    """每个存档完成后写进度，保证长探针中断时仍有已采数据。"""
    REPORT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def run_state(path: pathlib.Path) -> dict:
    """对一个存档执行空转与 12 次按键观察。"""
    world = PyBoyWorld(str(ROM), state_path=str(path), speed=0)
    try:
        world.reset(task_id="probe", goal="", success_criteria="", max_steps=10_000)
        console = WorldConsoleAdapter(world)
        idle = observe(console)
        _ = idle[-1]["task_scene"]
        result = {
            "state": path.stem,
            "idle_changes": sum(
                production_key(left) != production_key(right)
                for left, right in zip(idle, idle[1:], strict=False)
            ),
            "idle_task_scenes": dict(Counter(sample["task_scene"] for sample in idle)),
            "presses": [],
        }
        for number in range(1, PRESSES + 1):
            before = snapshot(console, 0)
            console.press("a")
            samples = observe(console)
            result["presses"].append(
                {
                    "n": number,
                    "pre_action_scene": before["task_scene"],
                    "last_change_frame": last_production_change(samples),
                    "observed_frames": WINDOW_FRAMES,
                    "scene_counts": dict(Counter(sample["task_scene"] for sample in samples)),
                    "samples": compress_samples(samples),
                }
            )
            _ = samples[-1]["task_scene"]
        return result
    finally:
        world._pyboy.stop(False)


def collect_single(path: pathlib.Path, presses: int, frames: int, idle_frames: int = 600) -> dict:
    world = PyBoyWorld(str(ROM), state_path=str(path), speed=0)
    try:
        world.reset(task_id="probe", goal="", success_criteria="", max_steps=10_000)
        console = WorldConsoleAdapter(world)
        for _ in range(idle_frames // POLL):
            console.tick(POLL)
            console.read()
        result = {"state": path.stem, "presses": []}
        for number in range(1, presses + 1):
            before = snapshot(console, 0)
            console.press("a")
            samples = []
            for frame in range(POLL, frames + 1, POLL):
                console.tick(POLL)
                samples.append(snapshot(console, frame))
            result["presses"].append(
                {
                    "n": number,
                    "pre_action_scene": before["task_scene"],
                    "samples": compress_samples(samples),
                }
            )
        return result
    finally:
        world._pyboy.stop(False)


def run_modes() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode",
        choices=("collect", "verify-first", "verify-repeat", "phase-check", "analyse"),
        default="collect",
    )
    parser.add_argument("--round", type=int, default=1)
    args = parser.parse_args()
    paths = sorted(STATE_ROOT.glob("*.state"))
    if args.mode == "verify-first":
        old = json.loads(OLD_REPORT.read_text(encoding="utf-8"))
        old_by_name = {s["state"]: s for s in old["states"]}
        mismatches = []
        for i, path in enumerate(paths, 1):
            print(f"A {i}/{len(paths)} {path.stem}", flush=True)
            new = collect_single(path, 1, VALIDATION_FRAMES, idle_frames=600)["presses"][0][
                "samples"
            ]
            oldp = old_by_name[path.stem]["presses"][0]
            oldseq = old_samples_by_frame(oldp)
            seq = reconstruct(new, VALIDATION_FRAMES)
            for a, b in zip(
                seq, (oldseq[f] for f in range(POLL, VALIDATION_FRAMES + 1, POLL)), strict=False
            ):
                fields = ("position", "overlay", "hp_lines")
                if a["screen"].replace("▼", " ") != b["screen"].replace("▼", " ") or any(
                    a[k] != b[k] for k in fields
                ):
                    mismatches.append({"state": path.stem, "frame": a["frame"], "old": b, "new": a})
                    break
        out = {"equal_states": len(paths) - len(mismatches), "mismatches": mismatches}
        (ROOT / "experiment" / "probe_settle_verify_a.json").write_text(
            json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        print(
            json.dumps(
                {"equal": out["equal_states"], "mismatches": len(mismatches)}, ensure_ascii=False
            )
        )
        return
    if args.mode == "verify-repeat":
        outpath = ROOT / "experiment" / f"probe_settle_repeat_{args.round}.json"
        done = {}
        if outpath.exists():
            done = {
                x["state"]: x for x in json.loads(outpath.read_text(encoding="utf-8"))["states"]
            }
        for i, path in enumerate(paths, 1):
            if path.stem in done:
                continue
            print(f"B{args.round} {i}/{len(paths)} {path.stem}", flush=True)
            done[path.stem] = collect_single(path, 3, WINDOW_FRAMES)
            outpath.write_text(
                json.dumps({"states": list(done.values())}, ensure_ascii=False, indent=1),
                encoding="utf-8",
            )
        return
    if args.mode == "phase-check":
        names = {"knowledge_dialogue_advance", "knowledge_shop_open_buy_menu"}
        for path in paths:
            if path.stem in names:
                result = collect_single(path, 1, VALIDATION_FRAMES, idle_frames=600)
                (ROOT / "experiment" / f"phase_{path.stem}.json").write_text(
                    json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8"
                )
                print("phase", path.stem, flush=True)
        return
    if args.mode == "analyse":
        data = json.loads(REPORT.read_text(encoding="utf-8"))
        old = json.loads(OLD_REPORT.read_text(encoding="utf-8"))
        data["scene_validation"] = analyse_scenes(data["states"], old)
        data["rule_table"] = rule_table(data["states"])
        data["status"] = "complete"
        write_report(data)
        return
    main()


def main() -> None:
    """采集、先验证确定性；只有通过后才计算场景表与规则表。"""
    old_report = json.loads(OLD_REPORT.read_text(encoding="utf-8"))
    report: dict = {
        "status": "collecting",
        "poll_frames": POLL,
        "window_frames": WINDOW_FRAMES,
        "states": [],
    }
    write_report(report)
    paths = sorted(STATE_ROOT.glob("*.state"))
    for index, path in enumerate(paths, start=1):
        print(f"probing {index}/{len(paths)} {path.stem}", flush=True)
        report["states"].append(run_state(path))
        write_report(report)
    determinism = compare_determinism(report["states"], old_report)
    report["determinism"] = determinism
    if determinism["mismatched_presses"]:
        report["status"] = "stopped_determinism_mismatch"
        write_report(report)
        print(json.dumps(determinism, ensure_ascii=False, indent=1))
        print("determinism mismatch; stopped before scene/rule analysis")
        return
    report["scene_validation"] = analyse_scenes(report["states"], old_report)
    if report["scene_validation"]["mismatches"]:
        report["status"] = "stopped_scene_classification_mismatch"
        write_report(report)
        print(json.dumps(report["scene_validation"], ensure_ascii=False, indent=1))
        print("scene classification mismatch; stopped before rule analysis")
        return
    report["rule_table"] = rule_table(report["states"])
    report["status"] = "complete"
    write_report(report)
    print("determinism:", json.dumps(determinism, ensure_ascii=False))
    print(
        "scene validation:",
        report["scene_validation"]["actual_battle_press_count"],
        "/",
        report["scene_validation"]["expected_battle_press_count"],
    )
    print("\nQ | T | start | group | early | timeout | avg | max | settled/samples")
    for row in report["rule_table"]:
        print(
            f"{row['Q']} | {row['T']} | {row['start']} | {row['group']} | "
            f"{row['early']} | {row['timeout']} | {row['average_wait_frames']} | "
            f"{row['max_wait_frames']} | {row['settled']}/{row['samples']}"
        )
    print("report:", REPORT)


if __name__ == "__main__":
    run_modes()

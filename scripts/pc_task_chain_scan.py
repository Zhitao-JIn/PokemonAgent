"""CP1 门禁：`menu_under_dialog` 的命中集合必须**恰好等于** R-A 帧集合。

用法：

    python scripts/pc_task_chain_scan.py \
        --trace-root ../Pokemon_Agent/.tmp/mid_samples_20261105/m12_rerun_fix_fm068 \
        --trace-root ../Pokemon_Agent/.tmp/mid_samples_20261105/m13_retry \
        --states ../Pokemon_Agent/experiment/experiment_states \
        --out .tmp/pc_task_chain_cp1/scan.json

读法沿用 `scripts/cp3_scan.py`：trace 没有 WRAM，按渲染后的屏幕复算同一组结构位
（第 12 行以 `┌` 开头、实心 `▶`、`LOG OFF` + 以 `PC` 结尾的选项、无数量框、非图鉴页）；
存档走真实 `read_screen_text`。**谓词只看 facts 的 `overlay` 与 `options`**——这正是被门禁
检验的那条判据，不从屏幕反推。

两个集合按「来源 + 帧标识」比较：trace 用 `<事件文件绝对路径>#seq=<n>`，存档用文件路径。
"""

from __future__ import annotations

import argparse
import glob
import io
import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(os.environ.get("CP1_REPO_ROOT") or Path(__file__).resolve().parents[1])
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

from cp3_scan import trace_frame  # noqa: E402

from pokemon_agent.world.pyboy_world import PyBoyWorld  # noqa: E402
from pokemon_agent.world.screen_text import overlay_of, read_screen_text  # noqa: E402

ROM = ROOT / "assets" / "rom"


def predicate(facts: dict[str, object]) -> bool:
    """`menu_under_dialog` 的判据：对话盖着菜单（overlay == dialog 且 options 非空）。"""
    options = facts.get("options") or []
    return (facts.get("overlay") or "") == "dialog" and bool(options)


def scan_traces(
    root: str, counters: Counter, hits: dict[str, list[str]], ra: dict[str, list[str]]
) -> None:
    pattern = str(Path(root) / "**" / "trace" / "*.json")
    for path in sorted(glob.iglob(pattern, recursive=True)):
        try:
            event = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if event.get("kind") != "sense_frame":
            continue
        try:
            content = json.loads(event.get("content") or "{}")
        except json.JSONDecodeError:
            continue
        facts = content.get("facts") or {}
        frame = trace_frame(facts, content.get("scene"))
        key = f"{Path(path).resolve()}#seq={event.get('seq')}"
        counters["sense_frame"] += 1
        if predicate(facts):
            counters["predicate"] += 1
            hits[root].append(key)
        if frame["r_a"]:
            counters["r_a"] += 1
            ra[root].append(key)


def scan_states(
    root: str, counters: Counter, hits: dict[str, list[str]], ra: dict[str, list[str]]
) -> None:
    world = PyBoyWorld(str(ROM), state_path=None)
    world.reset()
    try:
        for path in sorted(glob.glob(str(Path(root) / "**" / "*.state"), recursive=True)):
            world._pyboy.load_state(io.BytesIO(Path(path).read_bytes()))  # noqa: SLF001
            world.evolve(2)
            text = read_screen_text(world._pyboy.memory)  # noqa: SLF001
            key = str(Path(path).resolve())
            counters["state"] += 1
            if overlay_of(text).value == "dialog" and text.options:
                counters["state_predicate"] += 1
                hits[root].append(key)
            if text.dialog_over_menu and text.has_cursor:
                counters["state_r_a"] += 1
                ra[root].append(key)
    finally:
        world.stop()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trace-root", action="append", default=[])
    parser.add_argument("--states", action="append", default=[])
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    counters: Counter = Counter()
    hits: dict[str, list[str]] = {root: [] for root in [*args.trace_root, *args.states]}
    ra: dict[str, list[str]] = {root: [] for root in [*args.trace_root, *args.states]}
    for root in args.trace_root:
        scan_traces(root, counters, hits, ra)
    for root in args.states:
        scan_states(root, counters, hits, ra)

    report = {
        "counters": dict(counters),
        "corpora": [
            {
                "root": root,
                "predicate": len(hits[root]),
                "r_a": len(ra[root]),
                "predicate_only": sorted(set(hits[root]) - set(ra[root])),
                "r_a_only": sorted(set(ra[root]) - set(hits[root])),
            }
            for root in hits
        ],
        "predicate": sorted(hit for values in hits.values() for hit in values),
        "r_a": sorted(hit for values in ra.values() for hit in values),
    }
    report["equal"] = report["predicate"] == report["r_a"]

    text = json.dumps(report, ensure_ascii=False, indent=1)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print(text)

    print(f"predicate={len(report['predicate'])} r_a={len(report['r_a'])} equal={report['equal']}")
    for corpus in report["corpora"]:
        print(
            f"  {corpus['root']}: predicate={corpus['predicate']} r_a={corpus['r_a']} "
            f"predicate_only={len(corpus['predicate_only'])} r_a_only={len(corpus['r_a_only'])}"
        )
        for key in corpus["predicate_only"]:
            print(f"    predicate_only {key}")
        for key in corpus["r_a_only"]:
            print(f"    r_a_only {key}")


if __name__ == "__main__":
    main()

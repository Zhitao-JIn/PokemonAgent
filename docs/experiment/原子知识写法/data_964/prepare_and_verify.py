"""Prepare control and treatment arm inputs in .tmp/964 and run offline R checks."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from evals.dataset.io import read_models
from evals.memory_store_recall.knowledge_recall import (
    LibraryManifest,
    read_blacklist,
    read_library,
    validate_literals,
    validate_references,
)
from evals.memory_store_recall.knowledge_sweep import KnowledgeQuery
from evals.paths import REPO_ROOT
from pokemon_agent.knowledge.atom_format import read_atom, render_atom

PRECHECK_QUERY_IDS: tuple[str, ...] = (
    "v20261123_knowledge/kf_wild_grass/1",
    "v20261123_knowledge/kf_battle_menu/1",
    "v20261123_knowledge/kf_shop_buy_menu/1",
    "v20261123_knowledge/kf_pc_menu/1",
    "v20261123_knowledge/kf_dialogue_choice/1",
    "v20261101_mid_frozen_v2/mid_walk_to_pallet/run",
    "v20261102_short_frozen_v4/script_naming_enter_name/extra/player-keyboard-lower",
    "v20261123_knowledge/kf_item_bag/1",
)
BANNED_METAWORDS: tuple[str, ...] = ("怎么", "技巧", "说明", "注意", "如何")
FAMILY_PREFIXES: tuple[str, ...] = ("shop_", "party_menu_", "pc_", "battle_")
NONCONTIGUOUS_REASONS: dict[str, str] = {
    "14f6b066e1af4f30a08811a643d75ac6": (
        "词段组合与缩写：野生+战斗+出场提示；带野生对手名(<-名字)+即+确认遭遇"
    ),
    "156c977b07474cbb8522b76abab20f31": "边界拼接：两行两列+选(<-选择/向左向右选)+RUN 或 PKMN",
    "22e4f200f87140a0a0bb6d25817261a7": (
        "词段组合+同义浓缩：对手血条+与+逃跑提示(<-逃跑失败提示)；"
        "读(<-读完)+结算文字；判定结果概括标题「战斗结果怎么看」与正文「决定下一步」"
    ),
    "38eb5ece657148e19a8fb92bdce07dff": "连词衔接：成交+后+核对钱数",
    "39eb9303079e48cfb611461375079d5a": "跨词衔接：隔一格+面向他按 A(<-面向他按一次 A)",
    "851e575bde874f39ba1bfb5247a0858f": (
        "词段组合与衔接：人物+对话框(<-对话+文字框/弹框)；读完+末页+框关闭+即+结束"
    ),
    "91c2ee6d605841e688e4662df910592e": (
        "原文缩略：正文第 1 句「选择已经生效」缩写为「选择已生效」（05 文档第 66 行已显式登记）"
    ),
    "929b42457712471da71bb8be157936ed": "边界拼接：两只队员+位置互换",
    "975b211879254c41b3b17cf57d62e3b3": "连词衔接：捕捉成功提示+或+球数量变化",
    "a28e7c47a369468badd1fffd526bed02": (
        "词段组合：地上(<-地上的)+道具图标；面向它+按 A+后+图标消失"
    ),
    "ab83b50b3a2b4bda9c8e6ed0ab7f14e9": "连词衔接：门格+与+出口格",
    "b4e68608cece42e3b2746712ea4b3651": (
        "词段重排：路牌(显示地名)+与+对话(出现人名、地名或去向)；读出+地名人名并记下去向"
    ),
    "d6a983980ce0450db9468a22704dde8b": "词段拼接：背包+回血道具；USE 后+选+HP 低于上限的队员",
    "dbf19ba560724d2e892bcfab9f3b7078": "并列顿号衔接：寄存、道具、评价、LOG OFF 均逐词出自正文",
    "e208ed0ad8ce4301836aee27c347e074": "边界拼接：同图(<-同图目标)+移动",
    "e81cf4a76f6d40a6897fdfff334e7a0f": (
        "词段组合：草丛+连续(<-连在一起/连续踏过)+草格；来回走几格+再看画面"
    ),
    "ecfdbe4026d14abaac938022f259a208": "并列顿号衔接：TYPE1、ID、OT 均逐词出自正文",
    "f10a7bed36784749927d40a6c9c4bf56": "词段拼接与逗号：中心+护士；选 HEAL，+核对 HP 回到上限",
    "fa6541eb0add4896bb81fe7de6ba9003": "顿号衔接：A 写进横线、START 提交 均出自正文",
    "fbd62c6a37cc5d7c819798f0f1597156": "连词与边界衔接：常青市+与+1 号道路；越过边界+地图编号变化",
}


def sha256_bytes(data: bytes) -> str:
    """Return lowercase hexadecimal SHA-256 digest of bytes."""
    return hashlib.sha256(data).hexdigest()


def file_fingerprint(path: Path) -> dict[str, object]:
    """Return repo-relative path, byte size, and SHA-256 digest."""
    raw = path.read_bytes()
    return {
        "path": path.relative_to(REPO_ROOT).as_posix(),
        "bytes": len(raw),
        "sha256": sha256_bytes(raw),
    }


def parse_review_titles(doc_path: Path) -> dict[str, str]:
    """Parse the 25 confirmed draft titles from 05_内容审视材料_964.md."""
    titles: dict[str, str] = {}
    pattern = re.compile(
        r"^\|\s*`([0-9a-f]{8})`\s*\|\s*`([0-9a-f]{32})`\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|$"
    )
    for line in doc_path.read_text(encoding="utf-8").splitlines():
        match = pattern.match(line)
        if match:
            short, uuid, _old_title, new_title = match.groups()
            assert uuid.startswith(short), f"UUID prefix mismatch: {short} vs {uuid}"
            titles[uuid] = new_title
    assert len(titles) == 25, f"expected 25 draft titles, got {len(titles)}"
    return titles


def rewrite_first_line(markdown_bytes: bytes, new_title: str) -> bytes:
    """Replace only the first line heading while leaving suffix bytes untouched."""
    heading, separator, suffix = markdown_bytes.partition(b"\n")
    assert separator == b"\n" and heading.startswith(b"## "), "invalid atom first line"
    return f"## {new_title}\n".encode() + suffix


def write_arm_library(
    source_dir: Path, control_dir: Path, treatment_dir: Path, new_titles: dict[str, str]
) -> None:
    """Populate control and treatment atom libraries with 50 paired files each."""
    control_dir.mkdir(parents=True, exist_ok=True)
    treatment_dir.mkdir(parents=True, exist_ok=True)
    for md_path in sorted(source_dir.glob("*.md")):
        meta_path = md_path.with_suffix(".meta.json")
        md_bytes = md_path.read_bytes()
        meta_bytes = meta_path.read_bytes()
        uuid = md_path.stem
        assert uuid in new_titles, f"missing draft title for {uuid}"
        new_md_bytes = rewrite_first_line(md_bytes, new_titles[uuid])
        (control_dir / md_path.name).write_bytes(md_bytes)
        (control_dir / meta_path.name).write_bytes(meta_bytes)
        (treatment_dir / md_path.name).write_bytes(new_md_bytes)
        (treatment_dir / meta_path.name).write_bytes(meta_bytes)


def build_arm_datasets(
    arm_dir: Path,
    library_dir: Path,
    formal_dir: Path,
    precheck_src_dir: Path,
) -> dict[str, dict[str, object]]:
    """Create formal (150) and precheck (8) dataset folders with recalculated manifest."""
    atoms = read_library(library_dir)
    source_manifest = json.loads((formal_dir / "manifest.json").read_text(encoding="utf-8"))
    snapshot = {uuid: atoms[uuid].sha256 for uuid in sorted(atoms)}
    manifest_payload = {
        "library_snapshot": snapshot,
        "built_at": source_manifest["built_at"],
        "head": source_manifest["head"],
    }
    manifest_bytes = (json.dumps(manifest_payload, indent=2) + "\n").encode("utf-8")

    formal_queries_bytes = (formal_dir / "queries.jsonl").read_bytes()
    blacklist_bytes = (formal_dir / "blacklist.json").read_bytes()

    all_946_lines = (precheck_src_dir / "queries.jsonl").read_text(encoding="utf-8").splitlines()
    by_id = {json.loads(line)["query_id"]: line for line in all_946_lines}
    precheck_lines = [by_id[qid] for qid in PRECHECK_QUERY_IDS]
    precheck_queries_bytes = ("\n".join(precheck_lines) + "\n").encode("utf-8")

    formal_out = arm_dir / "dataset"
    precheck_out = arm_dir / "precheck_dataset"
    pairs = ((formal_out, formal_queries_bytes), (precheck_out, precheck_queries_bytes))
    for out_dir, q_bytes in pairs:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "manifest.json").write_bytes(manifest_bytes)
        (out_dir / "queries.jsonl").write_bytes(q_bytes)
        (out_dir / "blacklist.json").write_bytes(blacklist_bytes)
        manifests = read_models(out_dir / "manifest.json", LibraryManifest, json_lines=False)
        assert len(manifests) == 1 and manifests[0].library_snapshot == snapshot
        queries = read_models(out_dir / "queries.jsonl", KnowledgeQuery)
        blacklist = read_blacklist(out_dir / "blacklist.json")
        validate_references(queries, atoms, blacklist)
        validate_literals(queries, atoms)

    compact_snapshot = json.dumps(
        snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    dataset_files = ("manifest.json", "queries.jsonl", "blacklist.json")
    return {
        "snapshot": snapshot,
        "compact_snapshot_sha256": sha256_bytes(compact_snapshot.encode("utf-8")),
        "formal": {name: file_fingerprint(formal_out / name) for name in dataset_files},
        "precheck": {name: file_fingerprint(precheck_out / name) for name in dataset_files},
    }


def missing_bigrams(segment: str, corpus: str) -> list[str]:
    """Return 2-character windows in segment (ignoring spaces) absent from corpus."""
    misses: list[str] = []
    for index in range(len(segment) - 1):
        pair = segment[index : index + 2]
        if " " in pair:
            continue
        if pair not in corpus and pair not in misses:
            misses.append(pair)
    return misses


def verify_arms_and_rules(
    control_lib: Path, treatment_lib: Path, doc05_path: Path
) -> tuple[list[dict[str, object]], list[dict[str, object]], dict[str, object]]:
    """Verify two-arm diffs and full R1-R8 compliance."""
    ctrl_files = sorted(control_lib.iterdir())
    treat_files = sorted(treatment_lib.iterdir())
    assert [p.name for p in ctrl_files] == [p.name for p in treat_files]
    assert len(ctrl_files) == 50

    tree_rows: list[dict[str, object]] = []
    for c_path, t_path in zip(ctrl_files, treat_files, strict=True):
        c_raw, t_raw = c_path.read_bytes(), t_path.read_bytes()
        if c_path.name.endswith(".meta.json"):
            assert c_raw == t_raw, f"sidecar diff in {c_path.name}"
        else:
            c_head, c_sep, c_suf = c_raw.partition(b"\n")
            t_head, t_sep, t_suf = t_raw.partition(b"\n")
            assert c_sep == t_sep == b"\n" and c_suf == t_suf, f"body diff in {c_path.name}"
            assert c_head != t_head, f"expected title rewrite in {c_path.name}"
        tree_rows.append(
            {
                "file": c_path.name,
                "control_bytes": len(c_raw),
                "control_sha256": sha256_bytes(c_raw),
                "treatment_bytes": len(t_raw),
                "treatment_sha256": sha256_bytes(t_raw),
                "byte_equal": c_raw == t_raw,
            }
        )

    doc05_titles = parse_review_titles(doc05_path)
    r_rows: list[dict[str, object]] = []
    family_scenes: dict[str, list[str]] = {}
    new_titles: list[str] = []
    old_lens: list[int] = []
    new_lens: list[int] = []
    retained = 0

    for md_path in sorted(control_lib.glob("*.md")):
        c_files = read_atom(md_path)
        t_files = read_atom(treatment_lib / md_path.name)
        c_atom, t_atom = c_files.atom, t_files.atom
        assert t_atom.title == doc05_titles[c_atom.uuid]
        rendered_md, rendered_meta = render_atom(t_atom)
        assert rendered_md == (treatment_lib / md_path.name).read_bytes()
        assert rendered_meta == (treatment_lib / f"{c_atom.uuid}.meta.json").read_bytes()
        assert t_atom.title.count("｜") == 1 and not t_atom.title.startswith("## ")
        scene_seg, action_seg = t_atom.title.split("｜")
        assert scene_seg not in ("选项", "页面", "东西")
        assert not any(w in action_seg for w in BANNED_METAWORDS)
        assert 8 <= len(t_atom.title) <= 24

        corpus = f"{c_atom.title}\n" + "\n".join(c_atom.evidence) + f"\n{c_atom.body}"
        miss_scene = missing_bigrams(scene_seg, corpus)
        miss_act = missing_bigrams(action_seg, corpus)
        misses = miss_scene + [m for m in miss_act if m not in miss_scene]
        reason = NONCONTIGUOUS_REASONS.get(c_atom.uuid, "")
        assert not misses or reason, f"missing manual reason for {c_atom.uuid}: {misses}"

        if c_atom.title == t_atom.title:
            retained += 1
        old_lens.append(len(c_atom.title))
        new_lens.append(len(t_atom.title))
        new_titles.append(t_atom.title)
        for prefix in FAMILY_PREFIXES:
            if c_atom.topic.startswith(prefix):
                family_scenes.setdefault(prefix, []).append(scene_seg)

        r_rows.append(
            {
                "uuid": c_atom.uuid,
                "topic": c_atom.topic,
                "verified": c_atom.verified,
                "old_title": c_atom.title,
                "new_title": t_atom.title,
                "old_len": len(c_atom.title),
                "new_len": len(t_atom.title),
                "len_diff": len(t_atom.title) - len(c_atom.title),
                "retained_same": c_atom.title == t_atom.title,
                "unhit_2grams": misses,
                "r1_manual_judgment": reason if misses else "全部字符 2-gram 连续命中",
            }
        )

    assert len(set(new_titles)) == 25
    assert retained <= 5
    for prefix, scenes in family_scenes.items():
        assert len(scenes) == len(set(scenes)), f"duplicate scene in {prefix}: {scenes}"

    summary = {
        "atom_count": len(r_rows),
        "retained_count": retained,
        "unique_new_title_count": len(set(new_titles)),
        "old_mean_unicode_len": round(sum(old_lens) / len(old_lens), 4),
        "new_mean_unicode_len": round(sum(new_lens) / len(new_lens), 4),
        "mean_len_diff": round((sum(new_lens) - sum(old_lens)) / len(old_lens), 4),
        "new_min_len": min(new_lens),
        "new_max_len": max(new_lens),
        "family_scene_uniqueness": {k: len(set(v)) == len(v) for k, v in family_scenes.items()},
    }
    return tree_rows, r_rows, summary


def main() -> None:
    """Build .tmp/964 arms, compute manifests, and write verification_report.json."""
    tmp964 = REPO_ROOT / ".tmp" / "964"
    source_lib = REPO_ROOT / "memory" / "knowledge_memory"
    formal_src = (
        REPO_ROOT
        / ".worktrees"
        / "knowledge-writing-experiment-964"
        / "evals"
        / "memory_store_recall"
        / "dataset"
        / "v20261128_964_knowledge"
    )
    precheck_src = REPO_ROOT / "evals" / "memory_store_recall" / "dataset" / "v20261127_knowledge"
    doc05_path = REPO_ROOT / "docs" / "experiment" / "原子知识写法" / "05_内容审视材料_964.md"

    new_titles = parse_review_titles(doc05_path)
    control_lib = tmp964 / "control" / "library"
    treatment_lib = tmp964 / "treatment" / "library"
    write_arm_library(source_lib, control_lib, treatment_lib, new_titles)

    control_ds = build_arm_datasets(tmp964 / "control", control_lib, formal_src, precheck_src)
    treatment_ds = build_arm_datasets(tmp964 / "treatment", treatment_lib, formal_src, precheck_src)
    tree_rows, r_rows, r_summary = verify_arms_and_rules(control_lib, treatment_lib, doc05_path)

    m946_manifest = json.loads((precheck_src / "manifest.json").read_text(encoding="utf-8"))
    m946 = m946_manifest["library_snapshot"]
    vs_946: list[dict[str, object]] = []
    for uuid in sorted(m946):
        c_hash = control_ds["snapshot"][uuid]
        t_hash = treatment_ds["snapshot"][uuid]
        vs_946.append(
            {
                "uuid": uuid,
                "manifest_946": m946[uuid],
                "control_manifest": c_hash,
                "treatment_manifest": t_hash,
                "control_matches_946": c_hash == m946[uuid],
                "treatment_matches_946": t_hash == m946[uuid],
            }
        )
    ctrl_mismatches = [r["uuid"] for r in vs_946 if not r["control_matches_946"]]
    assert ctrl_mismatches == [
        "975b211879254c41b3b17cf57d62e3b3",
        "b4e68608cece42e3b2746712ea4b3651",
    ], ctrl_mismatches
    assert all(not r["treatment_matches_946"] for r in vs_946)

    report = {
        "readonly_sources": {
            "doc_05": file_fingerprint(doc05_path),
            "formal_150": {
                name: file_fingerprint(formal_src / name)
                for name in ("README.md", "manifest.json", "queries.jsonl", "blacklist.json")
            },
            "base_946": {
                name: file_fingerprint(precheck_src / name)
                for name in ("README.md", "manifest.json", "queries.jsonl", "blacklist.json")
            },
        },
        "arm_datasets": {"control": control_ds, "treatment": treatment_ds},
        "library_tree_and_hashes": tree_rows,
        "r_verification_summary": r_summary,
        "r_verification_table": r_rows,
        "manifest_vs_946_comparison": {
            "control_match_count": sum(1 for r in vs_946 if r["control_matches_946"]),
            "control_mismatch_uuids": ctrl_mismatches,
            "treatment_match_count": sum(1 for r in vs_946 if r["treatment_matches_946"]),
            "rows": vs_946,
        },
    }
    report_path = tmp964 / "verification_report.json"
    payload_text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    report_path.write_text(payload_text, encoding="utf-8")
    print("CP2_C_PREPARE_AND_VERIFY_OK=True")


if __name__ == "__main__":
    main()

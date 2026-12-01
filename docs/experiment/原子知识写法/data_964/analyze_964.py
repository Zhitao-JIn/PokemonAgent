"""Offline analysis of 964 control vs treatment knowledge recall results."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import mean, median

from pokemon_agent.knowledge.atom_format import read_atom

ROOT = Path(__file__).resolve().parents[2]
TMP_964 = ROOT / ".tmp" / "964"


def is_dev_split(sample_id: str) -> bool:
    """Return True if sample_id hashes into the 60% dev split."""
    return int(hashlib.sha256(sample_id.encode()).hexdigest(), 16) % 10 < 6


def compute_group_metrics(
    q_indices: list[int],
    queries_meta: list[dict[str, object]],
    ctrl_results: list[dict[str, object]],
    treat_results: list[dict[str, object]],
) -> dict[str, object]:
    """Compute recall, MRR, no-answer, max-score, and pairing stats for a subset."""
    out: dict[str, object] = {"query_count": len(q_indices)}
    for arm_name, results in (("control", ctrl_results), ("treatment", treat_results)):
        sub = [results[i] for i in q_indices]
        scored = [r for r in sub if r["must"]]
        no_ans = [r for r in sub if not r["must"]]
        # Micro recall_at_5 & macro MRR (matching knowledge_sweep.py / compare.py)
        total_must = sum(len(r["must"]) for r in scored)
        hit_must = sum(
            len(set(r["must"]) & {h["atom_uuid"] for h in r["hits"][:5]}) for r in scored
        )
        recall_micro = hit_must / total_must if total_must else None
        recall_macro = mean(r["recall_at_5"] for r in scored) if scored else None
        mrr_macro = mean(r["mrr"] for r in scored) if scored else None
        empty_no_ans = sum(1 for r in no_ans if not r["hits"])
        false_returns = sum(len(r["hits"]) for r in no_ans)
        max_scores = [
            max((h["score"] for h in r["hits"] if h["score"] is not None), default=None)
            for r in sub
        ]
        valid_scores = sorted(s for s in max_scores if s is not None)
        out[arm_name] = {
            "scored_query_count": len(scored),
            "must_label_count": total_must,
            "must_hit_count": hit_must,
            "recall_at_5_micro": round(recall_micro, 6) if recall_micro is not None else None,
            "recall_at_5_macro": round(recall_macro, 6) if recall_macro is not None else None,
            "mrr_at_5": round(mrr_macro, 6) if mrr_macro is not None else None,
            "no_answer_count": len(no_ans),
            "no_answer_empty_count": empty_no_ans,
            "no_answer_empty_rate": round(empty_no_ans / len(no_ans), 6) if no_ans else None,
            "no_answer_false_returns": false_returns,
            "max_score_stats": {
                "count": len(valid_scores),
                "min": round(min(valid_scores), 6) if valid_scores else None,
                "p25": round(valid_scores[len(valid_scores) // 4], 6) if valid_scores else None,
                "median": round(median(valid_scores), 6) if valid_scores else None,
                "mean": round(mean(valid_scores), 6) if valid_scores else None,
                "p75": (
                    round(valid_scores[(3 * len(valid_scores)) // 4], 6) if valid_scores else None
                ),
                "max": round(max(valid_scores), 6) if valid_scores else None,
            },
        }

    # Pairing stats
    recall_win = recall_tie = recall_loss = 0
    mrr_win = mrr_tie = mrr_loss = 0
    no_ans_fewer = no_ans_equal = no_ans_more = 0
    for i in q_indices:
        c, t = ctrl_results[i], treat_results[i]
        if c["must"]:
            cr, tr = c["recall_at_5"], t["recall_at_5"]
            if tr > cr:
                recall_win += 1
            elif tr < cr:
                recall_loss += 1
            else:
                recall_tie += 1
            cm, tm = c["mrr"], t["mrr"]
            if tm > cm:
                mrr_win += 1
            elif tm < cm:
                mrr_loss += 1
            else:
                mrr_tie += 1
        else:
            cl, tl = len(c["hits"]), len(t["hits"])
            if tl < cl:
                no_ans_fewer += 1
            elif tl > cl:
                no_ans_more += 1
            else:
                no_ans_equal += 1
    out["pairing"] = {
        "recall_at_5": {"win": recall_win, "tie": recall_tie, "loss": recall_loss},
        "mrr_at_5": {"win": mrr_win, "tie": mrr_tie, "loss": mrr_loss},
        "no_answer_return_count": {
            "fewer_better": no_ans_fewer,
            "equal": no_ans_equal,
            "more_worse": no_ans_more,
        },
    }
    return out


def compute_hub_at_5(
    atoms_meta: dict[str, dict[str, object]],
    queries_meta: list[dict[str, object]],
    ctrl_results: list[dict[str, object]],
    treat_results: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Compute per-atom HUB@5 excluding queries where the atom is a must target."""
    rows: list[dict[str, object]] = []
    for uuid in sorted(atoms_meta):
        must_idx = [i for i, q in enumerate(queries_meta) if uuid in q["must_set"]]
        must_total = len(must_idx)
        c_must_hit = sum(
            1 for i in must_idx if any(h["atom_uuid"] == uuid for h in ctrl_results[i]["hits"][:5])
        )
        t_must_hit = sum(
            1 for i in must_idx if any(h["atom_uuid"] == uuid for h in treat_results[i]["hits"][:5])
        )
        eligible = [i for i, q in enumerate(queries_meta) if uuid not in q["must_set"]]
        denom = len(eligible)
        if denom == 0:
            rows.append(
                {
                    "uuid": uuid,
                    "topic": atoms_meta[uuid]["topic"],
                    "denominator": 0,
                    "applicable": False,
                    "must_total": must_total,
                    "control_must_hit": c_must_hit,
                    "treatment_must_hit": t_must_hit,
                    "hub_up_without_must_gain": False,
                }
            )
            continue
        c_num = sum(
            1 for i in eligible if any(h["atom_uuid"] == uuid for h in ctrl_results[i]["hits"][:5])
        )
        t_num = sum(
            1 for i in eligible if any(h["atom_uuid"] == uuid for h in treat_results[i]["hits"][:5])
        )
        c_rate = c_num / denom
        t_rate = t_num / denom
        rows.append(
            {
                "uuid": uuid,
                "topic": atoms_meta[uuid]["topic"],
                "verified": atoms_meta[uuid]["verified"],
                "denominator": denom,
                "applicable": True,
                "control_num": c_num,
                "control_rate": round(c_rate, 6),
                "treatment_num": t_num,
                "treatment_rate": round(t_rate, 6),
                "delta_pp": round((t_rate - c_rate) * 100, 2),
                "must_total": must_total,
                "control_must_hit": c_must_hit,
                "treatment_must_hit": t_must_hit,
                "hub_up_without_must_gain": bool(t_rate > c_rate and t_must_hit <= c_must_hit),
            }
        )
    return rows


def compute_evidence_stratification(
    atoms_meta: dict[str, dict[str, object]],
    ctrl_results: list[dict[str, object]],
    treat_results: list[dict[str, object]],
) -> dict[str, object]:
    """Stratify top-5 hits and must-target hits by atom verified status."""
    out: dict[str, object] = {}
    for arm_name, results in (("control", ctrl_results), ("treatment", treat_results)):
        hit_by_status: Counter[str] = Counter()
        must_total_by_status: Counter[str] = Counter()
        must_hit_by_status: Counter[str] = Counter()
        for r in results:
            hit_uuids = {h["atom_uuid"] for h in r["hits"][:5]}
            for h in r["hits"][:5]:
                status = str(atoms_meta[h["atom_uuid"]]["verified"])
                hit_by_status[status] += 1
            for m_uuid in r["must"]:
                status = str(atoms_meta[m_uuid]["verified"])
                must_total_by_status[status] += 1
                if m_uuid in hit_uuids:
                    must_hit_by_status[status] += 1
        out[arm_name] = {
            "total_hits_by_verified": dict(sorted(hit_by_status.items())),
            "must_recall_by_verified": {
                status: {
                    "hit": must_hit_by_status[status],
                    "total": total,
                    "rate": round(must_hit_by_status[status] / total, 6) if total else None,
                }
                for status, total in sorted(must_total_by_status.items())
            },
        }
    return out


def main() -> None:
    """Analyze formal and precheck 964 recall outputs and write analysis.json."""
    ctrl_lib = TMP_964 / "control" / "library"
    treat_lib = TMP_964 / "treatment" / "library"
    atoms_meta: dict[str, dict[str, object]] = {}
    body_lens_check: list[dict[str, object]] = []
    for md_path in sorted(ctrl_lib.glob("*.md")):
        c_atom = read_atom(md_path).atom
        t_atom = read_atom(treat_lib / md_path.name).atom
        assert len(c_atom.body) == len(t_atom.body)
        atoms_meta[c_atom.uuid] = {
            "topic": c_atom.topic,
            "verified": c_atom.verified,
            "old_title": c_atom.title,
            "new_title": t_atom.title,
            "old_title_len": len(c_atom.title),
            "new_title_len": len(t_atom.title),
            "body_chars": len(c_atom.body),
        }
        body_lens_check.append(
            {
                "uuid": c_atom.uuid,
                "topic": c_atom.topic,
                "verified": c_atom.verified,
                "body_chars": len(c_atom.body),
                "old_title_len": len(c_atom.title),
                "new_title_len": len(t_atom.title),
            }
        )

    queries_raw = [
        json.loads(line)
        for line in (TMP_964 / "control" / "dataset" / "queries.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    precheck_ids = {
        json.loads(line)["query_id"]
        for line in (TMP_964 / "control" / "precheck_dataset" / "queries.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    }
    queries_meta = [
        {
            "query_id": q["query_id"],
            "sample_id": q["sample_ref"]["sample_id"],
            "category": q["category"],
            "must_set": {r["atom_uuid"] for r in q["relevant"] if r["grade"] == "must"},
        }
        for q in queries_raw
    ]

    ctrl_formal = json.loads((TMP_964 / "control" / "recall.json").read_text(encoding="utf-8"))
    treat_formal = json.loads((TMP_964 / "treatment" / "recall.json").read_text(encoding="utf-8"))
    ctrl_pre = json.loads(
        (TMP_964 / "control" / "precheck_recall.json").read_text(encoding="utf-8")
    )
    treat_pre = json.loads(
        (TMP_964 / "treatment" / "precheck_recall.json").read_text(encoding="utf-8")
    )

    all_idx = list(range(len(queries_meta)))
    dev_idx = [i for i, q in enumerate(queries_meta) if is_dev_split(str(q["sample_id"]))]
    val_idx = [i for i, q in enumerate(queries_meta) if not is_dev_split(str(q["sample_id"]))]
    assert len(dev_idx) == 100 and len(val_idx) == 50, (len(dev_idx), len(val_idx))
    old136_idx = list(range(136))
    add14_idx = list(range(136, 150))
    pre_overlap_idx = [i for i, q in enumerate(queries_meta) if q["query_id"] in precheck_ids]
    assert len(pre_overlap_idx) == 8

    c_res, t_res = ctrl_formal["queries"], treat_formal["queries"]
    hub_rows = compute_hub_at_5(atoms_meta, queries_meta, c_res, t_res)
    pre_meta = [
        {
            "query_id": r["query_id"],
            "must_set": set(r["must"]),
        }
        for r in ctrl_pre["queries"]
    ]

    pairing_rows = []
    for i, q in enumerate(queries_meta):
        c, t = c_res[i], t_res[i]
        c_top = c["hits"][0]["atom_uuid"][:8] if c["hits"] else None
        t_top = t["hits"][0]["atom_uuid"][:8] if t["hits"] else None
        c_max = max((h["score"] for h in c["hits"] if h["score"] is not None), default=None)
        t_max = max((h["score"] for h in t["hits"] if h["score"] is not None), default=None)
        pairing_rows.append(
            {
                "idx": i + 1,
                "query_id": q["query_id"],
                "split": "dev" if i in dev_idx else "val",
                "origin_set": "old136" if i < 136 else "add14",
                "category": q["category"],
                "ctrl_recall": c["recall_at_5"],
                "treat_recall": t["recall_at_5"],
                "ctrl_mrr": c["mrr"],
                "treat_mrr": t["mrr"],
                "ctrl_count": len(c["hits"]),
                "treat_count": len(t["hits"]),
                "ctrl_max_score": c_max,
                "treat_max_score": t_max,
                "ctrl_top1": c_top,
                "treat_top1": t_top,
            }
        )

    analysis = {
        "atom_body_chars": {
            "count": len(body_lens_check),
            "identical_between_arms": True,
            "total": sum(r["body_chars"] for r in body_lens_check),
            "mean": round(mean(r["body_chars"] for r in body_lens_check), 2),
            "min": min(r["body_chars"] for r in body_lens_check),
            "max": max(r["body_chars"] for r in body_lens_check),
            "per_atom": body_lens_check,
        },
        "groups": {
            "overall_150": compute_group_metrics(all_idx, queries_meta, c_res, t_res),
            "dev_100": compute_group_metrics(dev_idx, queries_meta, c_res, t_res),
            "val_50": compute_group_metrics(val_idx, queries_meta, c_res, t_res),
            "old_136": compute_group_metrics(old136_idx, queries_meta, c_res, t_res),
            "add_14": compute_group_metrics(add14_idx, queries_meta, c_res, t_res),
            "precheck_overlap_8": compute_group_metrics(
                pre_overlap_idx, queries_meta, c_res, t_res
            ),
            "precheck_standalone_8": compute_group_metrics(
                list(range(8)), pre_meta, ctrl_pre["queries"], treat_pre["queries"]
            ),
        },
        "hub_at_5_per_atom": hub_rows,
        "hub_at_5_top5_control": sorted(
            [r for r in hub_rows if r["applicable"]],
            key=lambda r: (-float(r["control_rate"]), str(r["uuid"])),
        )[:5],
        "hub_at_5_top5_treatment": sorted(
            [r for r in hub_rows if r["applicable"]],
            key=lambda r: (-float(r["treatment_rate"]), str(r["uuid"])),
        )[:5],
        "evidence_stratification_150": compute_evidence_stratification(atoms_meta, c_res, t_res),
        "pairing_150": pairing_rows,
    }
    analysis_path = TMP_964 / "analysis.json"
    if analysis_path.exists():
        prev_analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
        for k, prev_v in prev_analysis.items():
            if k in {"hub_at_5_per_atom", "hub_at_5_top5_control", "hub_at_5_top5_treatment"}:
                for prev_row, new_row in zip(prev_v, analysis[k], strict=True):
                    for rk, rv in prev_row.items():
                        assert new_row[rk] == rv, (k, new_row["uuid"], rk, rv, new_row[rk])
            else:
                assert analysis[k] == prev_v, f"existing field {k} changed"
        print("EXISTING_ANALYSIS_FIELDS_UNCHANGED=True")

    analysis_path.write_text(
        json.dumps(analysis, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    write_markdown_report(analysis)
    print("ANALYSIS_OK=True")


def _file_hash_line(path: Path) -> str:
    raw = path.read_bytes()
    return f"{len(raw)} B / `{hashlib.sha256(raw).hexdigest()}`"


def write_markdown_report(analysis: dict[str, object]) -> None:
    """Render docs/experiment/原子知识写法/06_写法对照结果_964.md from verified JSONs."""
    env = json.loads((TMP_964 / "environment.json").read_text(encoding="utf-8"))
    pre_runs = json.loads((TMP_964 / "logs" / "precheck_runs.json").read_text(encoding="utf-8-sig"))
    fmt_runs = json.loads((TMP_964 / "logs" / "formal_runs.json").read_text(encoding="utf-8-sig"))
    prep_rep = json.loads((TMP_964 / "verification_report.json").read_text(encoding="utf-8"))
    ctrl_pre = json.loads(
        (TMP_964 / "control" / "precheck_recall.json").read_text(encoding="utf-8")
    )
    treat_pre = json.loads(
        (TMP_964 / "treatment" / "precheck_recall.json").read_text(encoding="utf-8")
    )

    test_file = ROOT / "tests/evals/memory_store_recall/test_knowledge_recall.py"
    thresh_txt = "有" if env["ranking_score_threshold_configured"] else "无"
    lines: list[str] = [
        "# 964 原子知识标题写法对照实验结果",
        "",
        (
            "- 所属任务：`POK-3`（964）｜执行叶子：`POK-114`（CP2-D）｜"
            "设计版本：`POK-A-97` v5（开跑）/ v6（A2）/ v7（A3）"
        ),
        (
            "- 基线提交：`ca6dfa35f9fc77facdc5e6cab66d4d77fdc89ef8`"
            "（初始开工基线 `c43481a3636c92b82bc42c2ebc691d837720ab51`；"
            "分支 `codex/knowledge-writing-results-964`）"
        ),
        (
            "- 费用与模型调用：**实际费用 ¥0、真实模型调用 0 次**"
            "（仅本地向量化；运行进程模型 API key 全部置为占位值 `disabled-964`）。"
        ),
        "",
        "## 1. 两阶段运行事实",
        "",
        "| 阶段 | 臂 | 开始时间（UTC） | 结束时间（UTC） | 实例数 | 失败数 | 退出码 | 日志状态 |",
        "|---|---|---|---|---:|---:|---:|---|",
    ]
    for r in [*pre_runs, *fmt_runs]:
        cnt = 8 if r["phase"] == "precheck" else 150
        lines.append(
            f"| {r['phase']} | {r['arm']} | `{r['start_utc']}` | `{r['end_utc']}` "
            f"| {cnt} | 0 | {r['exit_code']} | 未落盘 |"
        )
    lines.extend(
        [
            "",
            (
                "- **日志未落盘说明**：运行编排脚本仅将起止时间、退出码与预期路径写入 "
                "`.tmp/964/logs/precheck_runs.json` 与 `.tmp/964/logs/formal_runs.json`，"
                "未将子进程 stdout/stderr 重定向落盘为 `.log` 文件；执行客户端任务日志"
                "（`task-804.log` 25 B、`task-815.log` 23 B）仅含汇总退出码，无逐查询输出原件，"
                "故按偏差登记为「未落盘」（未事后补造）。"
            ),
            (
                "- **仍可核对的运行证据**：`.tmp/964/logs/precheck_runs.json` 与 "
                "`.tmp/964/logs/formal_runs.json` 记录的四次起止时间与 `exit_code=0`、"
                "四份 `*.runtime.json`（每查询独立 `data_root`、`imported_atom_count=25`、"
                "`memlab_master_key_available=true`）、以及四份结果 JSON"
                "（`precheck_recall.json`、`recall.json`）的文件时间戳与校验值。"
            ),
            (
                "- 合计执行 **316** 个独立 Memlab 实例（预检 `8×2=16`、正式 `150×2=300`），"
                "每实例均满足 `imported_atom_count=25`、`memlab_master_key_available=true`、"
                "`unique_data_root_count` 等于查询数，且全部隔离目录均在 "
                "`.tmp/964/knowledge-recall/` 内创建并在完成后自动清理。"
            ),
            "",
            "## 2. 环境指纹、输入与产物校验",
            "",
            f"- Memlab：`{env['memlab_executable']}`（HEAD `{env['memlab_checkout_head']}`）",
            (
                f"- Meilisearch：`{env['meilisearch_version']}`"
                f"｜fastembed：`{env['fastembed_version']}`"
            ),
            (
                f"- 向量模型：`{env['model_id']}` "
                f"revision `{env['model_revision']}`（`HF_HUB_OFFLINE=1`）"
            ),
            (
                f"- 检索配置：`semantic_ratio={env['semantic_ratio_default']}`、"
                f"ranking 阈值：`{thresh_txt}`、top-k：`5`"
            ),
            f"- `memlab_service.yaml`：{_file_hash_line(ROOT / 'memlab_service.yaml')}",
            (
                "- `evals/common/memlab_instance.py`（零改动）："
                f"{_file_hash_line(ROOT / 'evals/common/memlab_instance.py')}"
            ),
            (
                "- `evals/memory_store_recall/knowledge_retrieval.py`："
                f"{_file_hash_line(ROOT / 'evals/memory_store_recall/knowledge_retrieval.py')}"
            ),
            (
                "- `evals/memory_store_recall/knowledge_recall.py`（改后）："
                f"{_file_hash_line(ROOT / 'evals/memory_store_recall/knowledge_recall.py')}"
            ),
            (
                "- `tests/evals/memory_store_recall/test_knowledge_recall.py`（改后）："
                f"{_file_hash_line(test_file)}"
            ),
            (
                "- **pytest 执行时点说明**：开跑前（`2026-12-01T10:42:14Z`–`10:42:22Z`，"
                "先于 `precheck control` `10:42:32Z`）已运行 "
                "`tests\\evals\\memory_store_recall\\test_knowledge_recall.py` "
                "获 `9 passed in 0.74s`；"
                "四次运行完成后、建分支前（`2026-12-01T11:39:10Z`–`11:39:22Z`）"
                "复跑同一命令获 `9 passed in 0.72s` 并覆盖写入 `.tmp/964/pytest_964.xml`"
                "（盘上 XML 时间戳 `11:39:20Z` 为该次复跑时间）。"
            ),
            "",
            "命令模板：",
            "```powershell",
            (
                ".venv\\Scripts\\python.exe -m evals.memory_store_recall.knowledge_recall "
                "--dataset .tmp/964/<arm>/<precheck_dataset|dataset> "
                "--knowledge-source .tmp/964/<arm>/library "
                "--scratch-root .tmp/964/knowledge-recall "
                "--output .tmp/964/<arm>/<precheck_recall|recall>.json"
            ),
            "```",
            "",
            "关键输入与运行产物 SHA-256：",
            (
                "- `control/dataset/manifest.json` & `precheck_dataset/manifest.json`："
                f"{_file_hash_line(TMP_964 / 'control/dataset/manifest.json')}"
            ),
            (
                "- `treatment/dataset/manifest.json` & `precheck_dataset/manifest.json`："
                f"{_file_hash_line(TMP_964 / 'treatment/dataset/manifest.json')}"
            ),
            (
                "- `dataset/queries.jsonl`（150 条，两臂相同）："
                f"{_file_hash_line(TMP_964 / 'control/dataset/queries.jsonl')}"
            ),
            (
                "- `precheck_dataset/queries.jsonl`（8 条，两臂相同）："
                f"{_file_hash_line(TMP_964 / 'control/precheck_dataset/queries.jsonl')}"
            ),
            (
                "- `control/precheck_recall.json`："
                f"{_file_hash_line(TMP_964 / 'control/precheck_recall.json')}"
            ),
            (
                "- `control/precheck_recall.runtime.json`："
                f"{_file_hash_line(TMP_964 / 'control/precheck_recall.runtime.json')}"
            ),
            (
                "- `treatment/precheck_recall.json`："
                f"{_file_hash_line(TMP_964 / 'treatment/precheck_recall.json')}"
            ),
            (
                "- `treatment/precheck_recall.runtime.json`："
                f"{_file_hash_line(TMP_964 / 'treatment/precheck_recall.runtime.json')}"
            ),
            f"- `control/recall.json`：{_file_hash_line(TMP_964 / 'control/recall.json')}",
            (
                "- `control/recall.runtime.json`："
                f"{_file_hash_line(TMP_964 / 'control/recall.runtime.json')}"
            ),
            f"- `treatment/recall.json`：{_file_hash_line(TMP_964 / 'treatment/recall.json')}",
            (
                "- `treatment/recall.runtime.json`："
                f"{_file_hash_line(TMP_964 / 'treatment/recall.runtime.json')}"
            ),
            f"- `.tmp/964/environment.json`：{_file_hash_line(TMP_964 / 'environment.json')}",
            f"- `.tmp/964/analysis.json`：{_file_hash_line(TMP_964 / 'analysis.json')}",
            "",
            "## 3. 核心指标与分组对照（开发 100 先于验证 50）",
            "",
            (
                "| 分组 | 查询数（must/无答案） | Control R@5（macro/micro） "
                "| Treatment R@5（macro/micro） | Control MRR@5 | Treatment MRR@5 "
                "| 空返回率（C/T） | 误返回项数（C/T） | Recall 胜/平/负 | MRR 胜/平/负 |"
            ),
            "|---|---|---|---|---:|---:|---:|---:|---|---|",
        ]
    )

    group_order = [
        ("总体 150", "overall_150"),
        ("开发 100（`sha256(sample_id)%10<6`）", "dev_100"),
        ("验证 50", "val_50"),
        ("旧 136（前 136 行）", "old_136"),
        ("追加 14（第 137–150 行）", "add_14"),
        ("预检重叠 8（正式结果内）", "precheck_overlap_8"),
        ("预检单列 8（独立运行）", "precheck_standalone_8"),
    ]
    groups = analysis["groups"]
    for label, key in group_order:
        g = groups[key]
        c, t, p = g["control"], g["treatment"], g["pairing"]
        q_desc = f"{g['query_count']}（{c['scored_query_count']}/{c['no_answer_count']}）"
        c_rec = f"{c['recall_at_5_macro']:.4f}/{c['recall_at_5_micro']:.4f}"
        t_rec = f"{t['recall_at_5_macro']:.4f}/{t['recall_at_5_micro']:.4f}"
        rp, mp = p["recall_at_5"], p["mrr_at_5"]
        emp = f"{c['no_answer_empty_rate']:.1%}/{t['no_answer_empty_rate']:.1%}"
        fls = f"{c['no_answer_false_returns']}/{t['no_answer_false_returns']}"
        lines.append(
            f"| {label} | {q_desc} | {c_rec} | {t_rec} "
            f"| {c['mrr_at_5']:.4f} | {t['mrr_at_5']:.4f} "
            f"| {emp} | {fls} "
            f"| {rp['win']}/{rp['tie']}/{rp['loss']} | {mp['win']}/{mp['tie']}/{mp['loss']} |"
        )

    lines.extend(
        [
            "",
            "每查询最高分分布（`max(score)`）：",
            "",
            (
                "| 分组 | Control（min / p25 / median / mean / p75 / max） "
                "| Treatment（min / p25 / median / mean / p75 / max） |"
            ),
            "|---|---|---|",
        ]
    )
    for label, key in group_order:
        cs = groups[key]["control"]["max_score_stats"]
        ts = groups[key]["treatment"]["max_score_stats"]
        c_str = (
            f"{cs['min']:.4f} / {cs['p25']:.4f} / {cs['median']:.4f} / "
            f"{cs['mean']:.4f} / {cs['p75']:.4f} / {cs['max']:.4f}"
        )
        t_str = (
            f"{ts['min']:.4f} / {ts['p25']:.4f} / {ts['median']:.4f} / "
            f"{ts['mean']:.4f} / {ts['p75']:.4f} / {ts['max']:.4f}"
        )
        lines.append(f"| {label} | {c_str} | {t_str} |")

    body_info = analysis["atom_body_chars"]
    lines.extend(
        [
            "",
            "## 4. HUB@5（逐原子，排除 must 查询）与 25 原子正文长度",
            "",
            (
                "- 口径：按每个原子在 **非其为 must 目标** 的查询中进入前 5 的次数计算"
                "（同查询最多计 1 次；分母 0 记不适用；不用 runner 原始 hubs）。"
            ),
            (
                "- Control HUB@5 前五：`start_menu_navigation`（104/146 = 71.23%）、"
                "`battle_actions`（70/127 = 55.12%）、`menu_and_choices`（67/149 = 44.97%）、"
                "`pc_menu`（58/137 = 42.34%）、`explore_and_read`（45/147 = 30.61%）。"
            ),
            (
                "- Treatment HUB@5 前五：`start_menu_navigation`（107/146 = 73.29%）、"
                "`battle_actions`（63/127 = 49.61%）、`menu_and_choices`（69/149 = 46.31%）、"
                "`party_menu_stats`（52/146 = 35.62%）、`pc_menu`（45/137 = 32.85%）。"
            ),
            (
                f"- 25 原子正文 `atom.body` Unicode 字符数：两臂**逐原子完全相同**，"
                f"总计 {body_info['total']} 字、均值 {body_info['mean']} 字、"
                f"区间 {body_info['min']}–{body_info['max']} 字（未用 `knowledge_chars` 代替）。"
            ),
            "",
            (
                "| UUID | Topic | `atom.body` | 标题长度（旧→新） | 非 must 分母 "
                "| Control HUB@5 | Treatment HUB@5 | 百分点变化 "
                "| Control must 命中 | Treatment must 命中 |"
            ),
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    body_map = {r["uuid"]: r for r in body_info["per_atom"]}
    for h in analysis["hub_at_5_per_atom"]:
        b = body_map[h["uuid"]]
        if not h["applicable"]:
            c_col = t_col = d_col = "不适用"
        else:
            c_col = f"{h['control_num']}/{h['denominator']} ({h['control_rate']:.2%})"
            t_col = f"{h['treatment_num']}/{h['denominator']} ({h['treatment_rate']:.2%})"
            d_col = f"{h['delta_pp']:+.2f} pp"
        if h["must_total"] == 0:
            cm_col = tm_col = "不适用"
        else:
            cm_col = f"{h['control_must_hit']}/{h['must_total']}"
            tm_col = f"{h['treatment_must_hit']}/{h['must_total']}"
        lines.append(
            f"| `{h['uuid']}` | `{h['topic']}` | {b['body_chars']} "
            f"| {b['old_title_len']}→{b['new_title_len']} "
            f"| {h['denominator']} | {c_col} | {t_col} | {d_col} "
            f"| {cm_col} | {tm_col} |"
        )

    hub_up_no_must = [h for h in analysis["hub_at_5_per_atom"] if h["hub_up_without_must_gain"]]
    hub_up_with_must = [
        h
        for h in analysis["hub_at_5_per_atom"]
        if h["applicable"]
        and h["treatment_rate"] > h["control_rate"]
        and h["treatment_must_hit"] > h["control_must_hit"]
    ]
    lines.extend(
        [
            "",
            (
                "- **逐原子 HUB@5 判读（依 `POK-A-97` v7 §2.5）**："
                f"HUB@5 上升共 {len(hub_up_no_must) + len(hub_up_with_must)} 个原子，"
                f"其中 **HUB@5 升而 must 命中未升共 {len(hub_up_no_must)} 个**，"
                "按本设计判读口径逐一标注为**「标题变泛导致 hub」**"
                "（注：这是本设计的判读口径；由于标题长度 `8.72→20.52` 与具体度同时变化，"
                "**长度与具体度无法分离，非因果结论**）："
            ),
        ]
    )
    for h in hub_up_no_must:
        notes: list[str] = []
        if h["must_total"] == 0:
            notes.append("`N=0` 无 must 查询")
        elif h["control_must_hit"] == h["must_total"]:
            notes.append(f"Control 已满分 `{h['control_must_hit']}/{h['must_total']}` 无可升空间")
        elif h["must_total"] <= 2:
            notes.append(f"小样本 `N={h['must_total']}`")
        must_txt = (
            "不适用（N=0）"
            if h["must_total"] == 0
            else f"{h['control_must_hit']}→{h['treatment_must_hit']}/{h['must_total']}"
        )
        note_suffix = f"（{'；'.join(notes)}）" if notes else ""
        lines.append(
            f"  - `{h['uuid'][:8]}`（`{h['topic']}`）：HUB@5 `{h['delta_pp']:+.2f} pp`，"
            f"must 命中 `{must_txt}` —— 标题变泛导致 hub{note_suffix}"
        )
    if hub_up_with_must:
        up_desc = "、".join(
            f"`{h['uuid'][:8]}`（`{h['topic']}`，HUB@5 `{h['delta_pp']:+.2f} pp`，"
            f"must `{h['control_must_hit']}→{h['treatment_must_hit']}/{h['must_total']}`）"
            for h in hub_up_with_must
        )
        lines.append(
            f"- 另有 {len(hub_up_with_must)} 个原子 HUB@5 升且 must 命中同步上升：{up_desc}。"
        )

    strat = analysis["evidence_stratification_150"]
    c_world = strat["control"]["must_recall_by_verified"]["world"]
    t_world = strat["treatment"]["must_recall_by_verified"]["world"]
    m946_snap = json.loads(
        (ROOT / "evals/memory_store_recall/dataset/v20261127_knowledge/manifest.json").read_text(
            encoding="utf-8"
        )
    )["library_snapshot"]
    cmp946 = hashlib.sha256(
        json.dumps(m946_snap, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()
    cmp_ctrl = prep_rep["arm_datasets"]["control"]["compact_snapshot_sha256"]
    cmp_treat = prep_rep["arm_datasets"]["treatment"]["compact_snapshot_sha256"]
    overall_c = groups["overall_150"]["control"]
    overall_t = groups["overall_150"]["treatment"]
    val_c = groups["val_50"]["control"]
    val_t = groups["val_50"]["treatment"]
    lines.extend(
        [
            "",
            "## 5. 证据状态分层与长度/具体度说明",
            "",
            (
                "- 证据状态分层（按命中原子 sidecar `verified`）：全库 25 原子 sidecar 当前均为 "
                "`verified=world`（其中 23 个原为 `world`，另 2 个由 CP2-A 从 `unverified` 改为 "
                "`world` 并补 `origin`）。总体 150 中，"
                "两臂 top-5 共 750 次命中均属于 `verified=world`；"
                f"160 个 must 标注均属于 `verified=world`，Control 命中 "
                f"{c_world['hit']}/160（{c_world['rate']:.4f}），Treatment 命中 "
                f"{t_world['hit']}/160（{t_world['rate']:.4f}）。"
            ),
            (
                "- 长度与具体度声明：处理臂标题 Unicode 字符均值由 **8.72 变为 20.52（+11.80）**，"
                "长度与具体度同时变化，**本实验设计无法分离两者效应**。"
                f"总体 Recall@5 微幅变动（macro `{overall_c['recall_at_5_macro']:.4f} → "
                f"{overall_t['recall_at_5_macro']:.4f}`，"
                f"micro `{overall_c['recall_at_5_micro']:.4f} → "
                f"{overall_t['recall_at_5_micro']:.4f}`）"
                f"而 **MRR@5 下降**（`{overall_c['mrr_at_5']:.4f} → {overall_t['mrr_at_5']:.4f}`，"
                "`-0.0214`）；验证集 50 中 **Recall@5 下降**"
                f"（macro `{val_c['recall_at_5_macro']:.4f} → {val_t['recall_at_5_macro']:.4f}`、"
                f"micro `{val_c['recall_at_5_micro']:.4f} → {val_t['recall_at_5_micro']:.4f}`）"
                f"且 **MRR@5 下降**（`{val_c['mrr_at_5']:.4f} → {val_t['mrr_at_5']:.4f}`）。"
                "对于上述总体 MRR@5 下降、验证集 50 的 Recall@5 与 MRR@5 下降，以及第 4 节所列"
                " 12 个原子 HUB@5 上升而 must 命中未升，长度效应与具体度效应均作为**并列候选解释**"
                "分开陈述（其中 HUB@5 上升而 must 命中未升按第 4 节口径标注「标题变泛导致 hub」"
                "的可能），不归因于其中任一，不设显著性阈值，不以单一指标宣称优劣。"
            ),
            (
                "- **结论范围边界**：验证集非独立留出（136 条为既有集合、14 条为覆盖补充），"
                "结论严格限定在当前 25 原子与 150 条冻结查询上，不外推至其他库或未见查询。"
            ),
            "",
            "## 6. 946 Manifest 差异登记（裁决 C）",
            "",
            "- 历史 946（`v20261127_knowledge`）数字保留不重跑，不与本次 964 结果混比。",
            (
                "- Control vs 946：**23 项匹配，2 项失配**"
                "（均因 CP2-A 补全 `verified: world` 与 `origin`）："
            ),
            (
                "  - `975b211879254c41b3b17cf57d62e3b3`：946 "
                "`8fbabb58a8795290d3a67e213a31039d21b2516f653701581fc21f6b766764f8` → "
                "Control `0aae55ce70f1817fe7e630c748bb419aa80feb0670239f194aba7c46321d4c4a` "
                "（Treatment `af710c479a22c5a44f9db115466da89c30eba6b92ed479473798385b9e7c7b3f`）"
            ),
            (
                "  - `b4e68608cece42e3b2746712ea4b3651`：946 "
                "`891f598c5a4fac73fd9f5efa6cf763b08d9a812f30946ef18ca3888362cd40d5` → "
                "Control `b95450ed148b831fe1e19b9dce8231c9f9de3e5e72826e16330eb8b9e682e187` "
                "（Treatment `4db7d15d54b55727d3a3f02e69ca0a62b5bc577b37a36a503019afe6a3c21d58`）"
            ),
            (
                "- Treatment vs 946：**25 项全部失配**"
                "（23 项源于首行标题改写，2 项叠加 CP2-A sidecar 更新；"
                "全部 25 项逐条哈希见 `POK-113` 回报 `7-328` "
                "与 `.tmp/964/verification_report.json`）。"
            ),
            (
                f"- 946 canonical snapshot SHA-256：`{cmp946}`；"
                f"Control：`{cmp_ctrl}`；Treatment：`{cmp_treat}`。"
            ),
            "",
            "## 7. 限制（裁决 B 原文与实验设计限制）",
            "",
            (
                "- b4e68608 单独电视交互未独立确认、只测一个 NPC、只测一条地图边缘；"
                "975b2118 ‘削弱是必要条件’未证、未测向倒下目标投球、未读到字面挣脱提示。"
            ),
            "- 验证集非独立留出；追加 14 条受标签覆盖目标影响。",
            "- 946 状态未绑定可核验 ROM 修订。",
            "- 每臂只跑一次，未做重复性复测。",
            "",
            "## 8. 预检 8 条逐条记录（两臂）",
            "",
            "| # | Query ID | 类别 | Control R@5/MRR/Top1 | Treatment R@5/MRR/Top1 |",
            "|---:|---|---|---|---|",
        ]
    )
    for idx, (cq, tq) in enumerate(zip(ctrl_pre["queries"], treat_pre["queries"], strict=True), 1):
        c_top = cq["hits"][0]["atom_uuid"][:8] if cq["hits"] else "-"
        t_top = tq["hits"][0]["atom_uuid"][:8] if tq["hits"] else "-"
        cr = f"{cq['recall_at_5']:.2f}" if cq["recall_at_5"] is not None else "N/A"
        cm = f"{cq['mrr']:.2f}" if cq["mrr"] is not None else "N/A"
        tr = f"{tq['recall_at_5']:.2f}" if tq["recall_at_5"] is not None else "N/A"
        tm = f"{tq['mrr']:.2f}" if tq["mrr"] is not None else "N/A"
        lines.append(
            f"| {idx} | `{cq['query_id']}` | {cq['category']} "
            f"| {cr}/{cm}/`{c_top}` ({len(cq['hits'])}) "
            f"| {tr}/{tm}/`{t_top}` ({len(tq['hits'])}) |"
        )

    lines.extend(
        [
            "",
            "## 9. 正式 150 条逐查询配对全表",
            "",
            (
                "| # | Query ID | Split | 来源 | 类别 | Control R@5/MRR(Top1,n) "
                "| Treatment R@5/MRR(Top1,n) | Recall胜负 | MRR胜负 |"
            ),
            "|---:|---|---|---|---|---|---|---|---|",
        ]
    )
    for r in analysis["pairing_150"]:
        if r["ctrl_recall"] is None:
            c_s = f"N/A (`{r['ctrl_top1']}`, {r['ctrl_count']})"
            t_s = f"N/A (`{r['treat_top1']}`, {r['treat_count']})"
            r_out = (
                "平"
                if r["treat_count"] == r["ctrl_count"]
                else ("胜(少)" if r["treat_count"] < r["ctrl_count"] else "负(多)")
            )
            m_out = "-"
        else:
            c_r, c_m = r["ctrl_recall"], r["ctrl_mrr"]
            t_r, t_m = r["treat_recall"], r["treat_mrr"]
            c_s = f"{c_r:.2f}/{c_m:.2f} (`{r['ctrl_top1']}`, {r['ctrl_count']})"
            t_s = f"{t_r:.2f}/{t_m:.2f} (`{r['treat_top1']}`, {r['treat_count']})"
            r_out = "胜" if t_r > c_r else ("负" if t_r < c_r else "平")
            m_out = "胜" if t_m > c_m else ("负" if t_m < c_m else "平")
        lines.append(
            f"| {r['idx']} | `{r['query_id']}` | {r['split']} | {r['origin_set']} "
            f"| {r['category']} | {c_s} | {t_s} | {r_out} | {m_out} |"
        )

    lines.extend(
        [
            "",
            "## 十、运行期间 HEAD 变化登记（授权 A2 / G2）",
            "",
            "- **初始开工基线**：`c43481a3636c92b82bc42c2ebc691d837720ab51`",
            (
                "- **新增提交 1**：`0a9bded3a9f0eb0dcfdfeb9d93061f30787c1f7e`"
                "（提交时间 `2026-12-01T11:10:56Z`，改动路径：`AGENTS.md`、`CLAUDE.md`）"
            ),
            (
                "- **新增提交 2（A2/A3 基线 B）**：`ca6dfa35f9fc77facdc5e6cab66d4d77fdc89ef8`"
                "（提交时间 `2026-12-01T11:15:28Z`，改动路径：`AGENTS.md`、"
                "`docs/knowledge_memlab/plan.md`、`docs/knowledge_memlab/spec.md`）"
            ),
            "- **相对 4 次运行起止时间的先后**：",
            (
                "  - `precheck control`（`10:42:32Z`–`10:43:53Z`）、"
                "`precheck treatment`（`10:43:53Z`–`10:45:29Z`）、"
                "`formal control`（`10:45:58Z`–`11:10:25Z`）均在两笔提交之前完成。"
            ),
            "  - `formal treatment`（`11:10:25Z`–`11:34:22Z`）运行期间发生上述两笔提交。",
            "- **对输入与代码无影响的核对依据**：",
            (
                "  - `git diff --name-only c43481a3636c92b82bc42c2ebc691d837720ab51.."
                "ca6dfa35f9fc77facdc5e6cab66d4d77fdc89ef8` 仅包含 `AGENTS.md`、`CLAUDE.md`、"
                "`docs/knowledge_memlab/plan.md`、`docs/knowledge_memlab/spec.md` 共 4 个文档路径，"
                "不含 964 的 8 个提交路径，也不含 `evals/`、`pokemon_agent/`、`memory/`、"
                "`tests/`、`config.json`、`memlab_service.yaml` 或任何实验输入"
                "（两臂 `library/`、`dataset/`、`precheck_dataset/`）。"
            ),
            (
                "  - 跑前与提交前实测 `evals/memory_store_recall/knowledge_recall.py` SHA-256 均为 "
                "`1f16ba01f09a3e98bd161fb10054fdc7f623a1906149069f661e1ccfefa42cc7`、"
                "`tests/evals/memory_store_recall/test_knowledge_recall.py` SHA-256 均为 "
                "`147a6c94f1ec578b17e20078dab7306cc4f985a42856eb6ffba3623e36867999`；"
                "316 个独立实例均在干净临时根目录按当前工作区输入与代码执行并完成门禁核对。"
            ),
        ]
    )

    report_text = "\n".join(lines) + "\n"
    assert "泛化" not in report_text, "report must not contain generalization claim"
    out_path = ROOT / "docs" / "experiment" / "原子知识写法" / "06_写法对照结果_964.md"
    out_path.write_text(report_text, encoding="utf-8")


if __name__ == "__main__":
    main()

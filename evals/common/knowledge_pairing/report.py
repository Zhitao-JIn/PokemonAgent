"""brain_calls 盘点门扫描与 PC0b-knowledge Markdown 报告生成。"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from evals.dataset.brain_calls.loader import DATASET_DIR as BRAIN_CALLS_DIR
from evals.dataset.brain_calls.loader import load_inputs, load_references
from evals.paths import REPO_ROOT

from .models import InventoryRow, PairingReport, StratifiedSummary

CapabilityInventory = Literal["choose", "plan", "decompose", "judge", "summary"]
CAPABILITIES: tuple[CapabilityInventory, ...] = (
    "choose",
    "plan",
    "decompose",
    "judge",
    "summary",
)


def _has_non_empty_knowledge(request: object) -> bool:
    """判断冻结请求信封中 knowledge 字段是否非空。"""
    value = getattr(request, "knowledge", None)
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return any(bool(item.strip()) for item in value if isinstance(item, str))
    return bool(value)


def _scan_capability_dir(root: Path, version: str, capability: CapabilityInventory) -> InventoryRow:
    """扫描单个版本与能力目录；缺文件标缺失，完整文件用 loader 校验指纹。"""
    cap_dir = root / version / capability
    manifest_present = (cap_dir / "manifest.json").exists()
    inputs_present = (cap_dir / "inputs.jsonl").exists()
    references_present = (cap_dir / "references.jsonl").exists()
    if not (manifest_present and inputs_present and references_present):
        files = sorted(item.name for item in cap_dir.iterdir()) if cap_dir.exists() else []
        return InventoryRow(
            dataset_version=version,
            capability=capability,
            manifest_present=manifest_present,
            inputs_present=inputs_present,
            references_present=references_present,
            loadable_cases=0,
            non_empty_knowledge_cases=None,
            status="缺失",
            note=f"缺 manifest/inputs/references；现存文件={files}",
        )

    if root == BRAIN_CALLS_DIR:
        inputs = load_inputs(capability, version)
        references = load_references(capability, version)
        loadable = min(len(inputs), len(references))
        non_empty: int | None = sum(_has_non_empty_knowledge(item.request) for item in inputs)
    else:
        loadable = len((cap_dir / "inputs.jsonl").read_text("utf-8").splitlines())
        non_empty = None
    return InventoryRow(
        dataset_version=version,
        capability=capability,
        manifest_present=True,
        inputs_present=True,
        references_present=True,
        loadable_cases=loadable,
        non_empty_knowledge_cases=non_empty,
        status="可加载",
        note="",
    )


def scan_brain_calls_inventory(brain_calls_dir: Path | None = None) -> list[InventoryRow]:
    """只读扫描 brain_calls 各版本下各能力的数据存在性、可加载数量与 knowledge 非空数。"""
    root = brain_calls_dir or BRAIN_CALLS_DIR
    if not root.exists():
        return []
    versions = sorted(
        item.name
        for item in root.iterdir()
        if item.is_dir() and item.name != "__pycache__" and not item.name.startswith(".")
    )
    return [
        _scan_capability_dir(root, version, capability)
        for version in versions
        for capability in CAPABILITIES
    ]


def _format_inventory_lines(inventory: list[InventoryRow]) -> list[str]:
    """渲染盘点门表格行。"""
    lines = [
        "## 1. 盘点门（`evals/dataset/brain_calls/`）",
        "",
        "| 版本 | 能力 | manifest | inputs | references "
        "| 可加载 case 数 | `knowledge` 非空数 | 状态 | 备注 |",
        "|---|---|---|---|---|---:|---|---|---|",
    ]
    for row in inventory:
        non_empty_text = (
            str(row.non_empty_knowledge_cases)
            if row.non_empty_knowledge_cases is not None
            else "缺失"
        )
        loadable_text = str(row.loadable_cases) if row.loadable_cases is not None else "缺失"
        lines.append(
            f"| `{row.dataset_version}` | `{row.capability}` | "
            f"{'有' if row.manifest_present else '缺失'} | "
            f"{'有' if row.inputs_present else '缺失'} | "
            f"{'有' if row.references_present else '缺失'} | "
            f"{loadable_text} | {non_empty_text} | {row.status} | {row.note} |"
        )
    return lines


def _format_summary_section(summary: StratifiedSummary) -> list[str]:
    """将单个 StratifiedSummary 格式化为 Markdown 表格行。"""
    lines = [
        f"### {summary.stratum}",
        (
            f"- 样本统计：total={summary.total_cases}，paired={summary.paired_cases}，"
            f"empty_b={summary.empty_b_cases}，unpaired_fault={summary.unpaired_fault_cases}，"
            f"unpaired_missing={summary.unpaired_missing_cases}，"
            f"unscorable={summary.unscorable_cases}"
        ),
        "",
        "| 指标 | 配对分母 | A_none 均值 | B_atoms 均值 | up | same | down | 排除计数 |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for row in summary.metrics:
        a_text = f"{row.a_mean:.4f}" if row.a_mean is not None else "N/A"
        b_text = f"{row.b_mean:.4f}" if row.b_mean is not None else "N/A"
        lines.append(
            f"| `{row.metric}` | {row.paired_n} | {a_text} | {b_text} | "
            f"{row.up} | {row.same} | {row.down} | `{row.excluded_counts}` |"
        )
    lines.append("")
    return lines


def _format_failures_and_deltas(report: PairingReport) -> list[str]:
    """渲染失败计数表、逐 case 差值表与排除明细。"""
    fc = report.failure_counts
    lines = [
        "## 5. 失败与降级计数",
        "",
        "| 类别 | 计数 |",
        "|---|---:|",
        f"| `pairing_missing` | {fc.pairing_missing} |",
        f"| `pc0a_empty` | {fc.pc0a_empty} |",
        f"| `pc0a_fault` | {fc.pc0a_fault} |",
        f"| `render_or_hash_mismatch` | {fc.render_or_hash_mismatch} |",
        f"| `llm_parse_or_request_failure` | {fc.llm_parse_or_request_failure} |",
        f"| `illegal_action` | {fc.illegal_action} |",
        f"| `grader_absent_or_uncertain` | {fc.grader_absent_or_uncertain} |",
        f"| `version_or_fingerprint_mismatch` | {fc.version_or_fingerprint_mismatch} |",
        "",
        "## 6. 逐 Case 配对差值（B_atoms − A_none）",
        "",
        "| case_id | metric | A_none | B_atoms | delta | verdict |",
        "|---|---|---:|---:|---:|---|",
    ]
    for item in report.deltas:
        lines.append(
            f"| `{item.case_id}` | `{item.metric}` | {item.a:.4f} | {item.b:.4f} | "
            f"{item.delta:+.4f} | `{item.verdict}` |"
        )
    if report.excluded_cases:
        lines.extend(["", "## 7. 排除明细（未进入配对分母）", ""])
        lines.extend(f"- `{case_id}`：`{reason}`" for case_id, reason in report.excluded_cases)
    lines.append("")
    return lines


def render_markdown_report(report: PairingReport) -> str:
    """将 PairingReport 渲染为可落盘的 PC0b-knowledge Markdown 报告。"""
    mode_label = "synthetic Fake 离线验证" if report.synthetic else "冻结数据评测"
    lines: list[str] = [
        f"# {report.experiment_name}｜{report.capability} 节点效用配对测评报告（{mode_label}）",
        "",
        *_format_inventory_lines(report.inventory),
        "",
        "## 2. 未覆盖及原因",
        "",
        *(
            [f"- {reason}" for reason in report.uncovered_reasons]
            if report.uncovered_reasons
            else ["- 无"]
        ),
        "",
        "## 3. 零外部调用计数证据",
        "",
        "- `external_call_count`（真实 provider / 网络 / Memlab / 模拟器）："
        f"`{report.external_call_count}`",
        f"- `fake_call_count`（离线 Fake 调用次数）：`{report.fake_call_count}`",
        "",
        "## 4. 总览与分层汇总（不合成总分）",
        "",
        *_format_summary_section(report.overall),
    ]
    for stratum in report.strata:
        lines.extend(_format_summary_section(stratum))
    lines.extend(_format_failures_and_deltas(report))
    return "\n".join(lines)


def write_markdown_report(report: PairingReport, output_path: Path | None = None) -> Path:
    """将渲染后的报告写入目标 Markdown 路径并保证父目录存在。"""
    target = output_path or (REPO_ROOT / "docs/experiment/knowledge_recall/971-pc0b.md")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_markdown_report(report), encoding="utf-8")
    return target

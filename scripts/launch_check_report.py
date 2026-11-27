"""上线验收 CP0 报告：`--preflight` 只读预检、`--root` 逐项核对 P1–P8（不调模型）。

用法：`.venv/Scripts/python.exe scripts/launch_check_report.py --preflight [--profile short]`
      `.venv/Scripts/python.exe scripts/launch_check_report.py --root <输出目录>`
目录约定：`*.eval`、`runs/<sample>#t<n>/{run.json,trace/*.json}`、`cost_guard.json`、`*.log`。

**P4 事件词表。** 三层检索写 read_knowledge，记录 query 和原子 UUID 列表。
动态记忆写入用 write_{act,task,episode,run}_memory；生成摘要失败后落盘的
*_summary_fallback 同样记作写入。读账的 error/memory_gap 与写账的
write_errors/memory_gap 表示服务操作失败；首次写入失败即使恢复成功仍算失败。
summary_fallback 只有未明确标记写入失败时才作为写入证据。知识不可用等错误事件继续汇总。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from evals.agent_goal_run.aggregate_rounds import RunRow, load_round_rows
from pokemon_agent.schemas.harness.domain import TraceEvent

REPO_ROOT = Path(__file__).resolve().parent.parent

# ---- P4 常量表：P4 只认这张表，检查函数里不出现事件名（来源见文件头 README）----
MEMORY_EVIDENCE = {
    "recall": ("read_knowledge",),
    "act": ("write_act_memory",),
    "task": ("write_task_memory", "task_summary_fallback"),
    "episode": ("write_episode_memory", "episode_summary_fallback"),
    "run": ("write_run_memory", "run_summary_fallback"),
    "errors": (
        "McpTransportError",
        "McpToolError",
        "McpCallTimeout",
        "KnowledgeSearchUnavailable",
    ),
}
LAYER_BOUNDS = {
    "run": ("run_start", "run_end", "run_error"),
    "episode": ("episode_start", "episode_end", "episode_error"),
    "task": ("task_start", "task_end", "task_error"),
}
JUDGE_SOURCES = ("task.review_and_judge", "review_and_judge", "run.review_and_judge")
ERROR_KINDS = frozenset(
    {
        "call_failed",
        "call_exhausted",
        "summary_parse_error",
        "warning",
        "run_error",
        "episode_error",
        "task_error",
    }
)
INFRA_MARKERS = (
    "McpTransportError",
    "McpToolError",
    "McpCallTimeout",
    "MaxRetriesExceeded",
    "ParseFailure",
    "TimeoutError",
    "timed out",
    "timeout",
    "APIStatusError",
    "AuthenticationError",
    "PyBoy",
    "emulator",
    "模拟器",
)
EXPECTED_ROM_SHA256 = "5ca7ba01642a3b27b0cc0b5349b52792795b62d3ed977e98a09390659af96b7b"


class ReportInputError(RuntimeError):
    """报告输入缺失或不可解析；由调用它的检查项转成 FAIL 与证据行。"""


@dataclass(frozen=True)
class Check:
    """一项检查的结论：名字、是否通过、证据行。"""

    name: str
    passed: bool
    evidence: tuple[str, ...] = ()


@dataclass(frozen=True)
class SampleRun:
    """一次样本重复：标签（`<sample>#t<n>`）、run.json 的坏状态、trace 事件与问题。"""

    label: str
    invalid: str
    error: str
    events: tuple[TraceEvent, ...]
    problems: tuple[str, ...]


def _part(raw: str) -> Mapping[str, Any]:
    """`meta` / `content` 那两串 JSON → 对象；解不动给空对象（残账不该让报告崩）。"""
    try:
        return json.loads(raw) or {}
    except ValueError:
        return {}


def _error_text(event: TraceEvent) -> str:
    """错误账里可用来归类的文本：异常类名、原因、错误正文与降级代码。"""
    content = _part(event.content)
    return " ".join(
        str(content.get(key) or "") for key in ("exception", "reason", "error", "detail", "code")
    ).strip()


def _failed(run: SampleRun, scored: Mapping[str, RunRow]) -> bool:
    """样本是否失败/异常：run.json 记了无效或错误，或评分说没跑通。"""
    row = scored.get(run.label)
    return bool(run.invalid or run.error) or (
        row is not None and (row.success is False or row.run_status not in (None, "ok"))
    )


def _load_json(path: Path) -> Mapping[str, Any]:
    """读一个 JSON 对象文件；缺失或形状不对抛 `ReportInputError`。"""
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ReportInputError(f"{path} 读不动：{type(exc).__name__}: {exc}") from exc
    if not isinstance(value, dict):
        raise ReportInputError(f"{path} 不是 JSON 对象")
    return value


def read_runs(root: Path) -> tuple[tuple[SampleRun, ...], tuple[str, ...]]:
    """读 `<root>/runs/` 下每个样本重复；事件按 `seq` 升序，坏文件与残留 .tmp 记问题。"""
    runs: list[SampleRun] = []
    for directory in sorted((root / "runs").glob("*")):
        trace, label = directory / "trace", directory.name
        if not trace.is_dir():
            continue
        issues = [f"{label} 残留临时文件 {p.name}" for p in trace.glob("*.tmp")]
        events: list[TraceEvent] = []
        for path in sorted(trace.glob("*.json")):
            try:
                events.append(TraceEvent.model_validate_json(path.read_text(encoding="utf-8-sig")))
            except (OSError, ValueError) as exc:
                issues.append(f"{label} {path.name} 解析失败：{type(exc).__name__}: {exc}")
        try:
            record = _load_json(directory / "run.json")
        except ReportInputError:
            record = {}
        events.sort(key=lambda event: event.seq)
        runs.append(
            SampleRun(
                label,
                str(record.get("invalid") or ""),
                str(record.get("error") or ""),
                tuple(events),
                tuple(issues),
            )
        )
    return tuple(runs), tuple(p for run in runs for p in run.problems)


def read_grader_names(root: Path) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """读 `<root>/*.eval` 的分数名：`e2e_scorer` 之外的名字就是独立评分员。"""
    from inspect_ai.log import read_eval_log

    names: set[str] = set()
    problems: list[str] = []
    for path in sorted(root.glob("*.eval")):
        try:
            log = read_eval_log(str(path))
        except Exception as exc:  # noqa: BLE001 —— 外部日志，读不动就记证据
            problems.append(f"{path.name} 读不动：{type(exc).__name__}: {exc}")
            continue
        names.update(n for s in log.samples or [] for n in s.scores or {} if n != "e2e_scorer")
    return tuple(sorted(names)), tuple(problems)


# ---- P1–P8：一项检查一个函数，只读自己的输入 ----


def check_p1(root: Path, guard: Mapping[str, Any]) -> Check:
    """P1：进程退出码为 0，日志里没有未捕获异常栈。"""
    stacks = [
        f"{p.name}:{n}"
        for p in sorted(root.glob("*.log"))
        for n, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1)
        if "Traceback (most recent call last)" in line
    ]
    return Check(
        "P1 退出码与异常栈",
        guard.get("exit_code") == 0 and not stacks,
        (
            f"exit_code={guard.get('exit_code')} capped={guard.get('capped')}；"
            f"日志未捕获异常栈 {len(stacks)} 处",
            *stacks[:3],
        ),
    )


def check_p2(
    runs: Sequence[SampleRun],
    rows: Sequence[RunRow],
    graders: Sequence[str],
    problems: Sequence[str],
) -> Check:
    """P2：inspect 日志可读，每样本有评分，含机械结果、红线与独立评分员结论（若开启）。"""
    scored = {f"{row.sample_id}#t{row.epoch}" for row in rows}
    labels = {run.label for run in runs}
    issues = [
        *problems,
        *(f"{run.label} 没有评分行" for run in runs if run.label not in scored),
        *(f"{label} 没有 trace 目录" for label in scored if label not in labels),
        *(
            f"{row.sample_id} 缺机械结果或红线"
            for row in rows
            if row.success is None or row.redline_violation is None
        ),
    ]
    return Check(
        "P2 inspect 日志与评分",
        bool(rows) and not issues,
        (
            f"样本 {len(runs)} 个、评分行 {len(rows)} 条；"
            f"独立评分员：{'、'.join(graders) if graders else '未开启'}",
            *issues[:5],
        ),
    )


def check_p3(runs: Sequence[SampleRun]) -> Check:
    """P3：每样本 trace 三层起止齐全、`seq` 从 1 连续、全部事件文件可解析。"""
    issues = [p for run in runs for p in run.problems]
    for run in runs:
        kinds = {event.kind for event in run.events}
        issues += [
            f"{run.label} 缺 {layer} 层 {start}"
            for layer, (start, _, _) in LAYER_BOUNDS.items()
            if start not in kinds
        ]
        issues += [
            f"{run.label} 缺 {layer} 层 {end}/{error}"
            for layer, (start, end, error) in LAYER_BOUNDS.items()
            if start in kinds and end not in kinds and error not in kinds
        ]
        seqs = sorted(event.seq for event in run.events)
        if seqs != list(range(1, len(seqs) + 1)):
            issues.append(f"{run.label} seq 不是 1..{len(seqs)}（去重 {len(set(seqs))}）")
    summary = (
        f"样本 {len(runs)} 个、事件 {sum(len(r.events) for r in runs)} 条；三层边界与 seq 连续已核"
        if runs
        else "没有读到任何样本的 trace"
    )
    return Check("P3 trace 三层边界与自洽", bool(runs) and not issues, (summary, *issues[:6]))


def _write_layer(kind: str) -> str | None:
    """Return the memory level represented by a write or summary-fallback event."""
    return next(
        (layer for layer in ("act", "task", "episode", "run") if kind in MEMORY_EVIDENCE[layer]),
        None,
    )


def _write_failure(content: Mapping[str, Any]) -> str | None:
    """Read write status fields; one event produces one diagnostic even with both flags."""
    errors = content.get("write_errors")
    if isinstance(errors, list):
        details = [str(error).strip() for error in errors if str(error).strip()]
    elif errors:
        details = [str(errors).strip()]
    else:
        details = []
    if details:
        return "; ".join(details)
    return "memory_gap=true" if content.get("memory_gap") is True else None


def _read_failure(content: Mapping[str, Any]) -> str | None:
    """Read memory-module retrieval status without treating an empty selection as an error."""
    if content.get("source") != "memory_module":
        return None
    error = str(content.get("error") or "").strip()
    if error:
        return error
    return "memory_gap=true" if content.get("memory_gap") is True else None


def _memory_record_key(
    label: str,
    layer: str,
    meta: Mapping[str, Any],
    content: Mapping[str, Any],
    uuid: str,
) -> tuple[str, ...]:
    """Group repeated write and fallback diagnostics for the same stored memory record."""
    fields = {
        "act": ("episode_id", "task_id", "step"),
        "task": ("task_id",),
        "episode": ("episode_id",),
        "run": ("run_id", "episode_id"),
    }[layer]
    identity = tuple(str(meta.get(key) or content.get(key) or "") for key in fields)
    return (label, layer, *identity) if any(identity) else (label, layer, uuid)


def _write_succeeded(kind: str, content: Mapping[str, Any]) -> bool:
    """Count only confirmed writes; a deferred act is not evidence until recovery succeeds."""
    if kind in {
        "task_summary_fallback",
        "episode_summary_fallback",
        "run_summary_fallback",
    }:
        return content.get("write_result") in (None, "", "success", "existing")
    return _write_failure(content) is None and not (
        kind == "write_act_memory" and content.get("write_deferred") is True
    )


def _memory_event_failure(
    run: SampleRun, event: TraceEvent, markers: Sequence[str]
) -> tuple[tuple[str, ...], str] | None:
    """Return one P4 diagnostic for a failed read, write, fallback, or service error event."""
    content = _part(event.content)
    layer = _write_layer(event.kind)
    if layer is not None and event.kind.startswith("write_"):
        detail = _write_failure(content)
        if detail:
            key = _memory_record_key(run.label, layer, _part(event.meta), content, event.uuid)
            return key, f"{run.label} {layer} 记忆写入失败：{detail[:80]}"
        return None
    if layer is not None:
        if content.get("write_result") == "failure":
            key = _memory_record_key(run.label, layer, _part(event.meta), content, event.uuid)
            detail = str(content.get("failure_type") or "write_result=failure")
            return key, f"{run.label} {layer} 记忆写入失败：{detail[:80]}"
        return None
    if event.kind == "read_selection":
        detail = _read_failure(content)
        if detail:
            meta = _part(event.meta)
            key = (
                run.label,
                "read_selection",
                str(meta.get("source") or ""),
                str(meta.get("step") or ""),
                str(content.get("purpose") or ""),
                str(content.get("round") or ""),
            )
            return key, f"{run.label} read_selection：{detail[:80]}"
        return None
    if event.kind in ERROR_KINDS:
        error_text = _error_text(event)
        if any(marker in error_text for marker in markers):
            key = (run.label, event.kind, error_text)
            return key, f"{run.label} {event.kind}：{error_text[:80]}"
    return None


def _memory_failures(runs: Sequence[SampleRun]) -> tuple[str, ...]:
    """Collect distinct memory service failures, coalescing repeated evidence for one record."""
    failures: dict[tuple[str, ...], str] = {}
    for run in runs:
        for event in run.events:
            diagnostic = _memory_event_failure(run, event, MEMORY_EVIDENCE["errors"])
            if diagnostic is not None:
                key, evidence = diagnostic
                failures.setdefault(key, evidence)
    return tuple(failures.values())


def check_p4(runs: Sequence[SampleRun]) -> Check:
    """P4：有知识召回（记 query 与命中数）、四层记忆都有写入、无 memory 服务错误。"""
    recalls = [
        (run, event)
        for run in runs
        for event in run.events
        if event.kind in MEMORY_EVIDENCE["recall"]
    ]
    writes = {
        layer: sum(
            event.kind in kinds and _write_succeeded(event.kind, _part(event.content))
            for run in runs
            for event in run.events
        )
        for layer, kinds in MEMORY_EVIDENCE.items()
        if layer not in {"recall", "errors"}
    }
    memory = _memory_failures(runs)
    first = _part(recalls[0][1].content) if recalls else {}
    summary = f"召回 {len(recalls)} 条，写入 " + "，".join(
        f"{layer}={count}" for layer, count in writes.items()
    )
    if recalls:
        summary += (
            f"；首条 query={str(first.get('query'))[:30]!r} 命中 {len(first.get('refs') or [])} 条"
        )
    return Check(
        "P4 知识召回与记忆写入",
        bool(recalls) and all(writes.values()) and not memory,
        (summary, *memory[:3]),
    )


def check_p5(runs: Sequence[SampleRun], scored: Mapping[str, RunRow]) -> Check:
    """P5：三层 judge 都有结论；失败样本带非空 `judge_reason`。"""
    verdicts = [event for run in runs for event in run.events if event.kind == "judge_verdict"]
    layers = {
        source: sum(_part(event.meta).get("source") == source for event in verdicts)
        for source in JUDGE_SOURCES
    }
    failed = [run for run in runs if _failed(run, scored)]
    issues = [f"缺少 {source} 的 judge_verdict" for source, count in layers.items() if not count]
    issues += [
        f"{run.label} 判定失败但没有 judge_reason"
        for run in failed
        if not any(
            event.kind == "judge_verdict"
            and str(_part(event.content).get("judge_reason") or "").strip()
            for event in run.events
        )
    ]
    return Check(
        "P5 三层判定与 judge_reason",
        not issues,
        (
            "judge_verdict："
            + "，".join(f"{k}={v}" for k, v in layers.items())
            + f"；失败样本 {len(failed)} 个",
            *issues[:5],
        ),
    )


def check_p6(guard: Mapping[str, Any], rows: Sequence[RunRow]) -> Check:
    """P6：`spent_cny` 在档上限内且未封顶；每个样本的 token 用量都已落盘。"""
    spent, limit = guard.get("spent_cny"), guard.get("limit_cny")
    amounts = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (spent, limit))
    missing = [
        f"{row.sample_id}#t{row.epoch}"
        for row in rows
        if row.measurements["input_tokens"] is None or row.measurements["output_tokens"] is None
    ]
    ok = amounts and spent <= limit and guard.get("capped") is False and bool(rows) and not missing
    return Check(
        "P6 花费与 token 用量",
        ok,
        (
            f"spent_cny={spent} limit_cny={limit} capped={guard.get('capped')}；"
            + (f"缺 token {len(missing)} 个" if missing else f"{len(rows)} 行都带 token"),
            *missing[:5],
        ),
    )


def check_p7(runs: Sequence[SampleRun], scored: Mapping[str, RunRow]) -> tuple[Check, int]:
    """P7：把失败/异常样本归成基础设施类与决策类，给出计数与首条证据。"""
    infrastructure: list[str] = []
    decision: list[str] = []
    for run in runs:
        if not _failed(run, scored):
            continue
        hit = next(
            (
                event
                for event in run.events
                if event.kind in ERROR_KINDS and any(m in _error_text(event) for m in INFRA_MARKERS)
            ),
            None,
        )
        if run.invalid or any(m in run.error for m in INFRA_MARKERS):
            infrastructure.append(
                f"{run.label} run.json invalid={run.invalid!r} {run.error[:60]!r}"
            )
        elif hit is not None:
            infrastructure.append(f"{run.label} {hit.kind} seq={hit.seq} {_error_text(hit)[:90]}")
        else:
            row = scored.get(run.label)
            decision.append(
                f"{run.label} success={row.success if row else None} "
                f"run_status={row.run_status if row else ''}，链路无异常账"
            )
    evidence = [
        f"失败/异常样本 {len(infrastructure) + len(decision)} 个："
        f"基础设施 {len(infrastructure)}，决策 {len(decision)}",
        *[f"基础设施：{line}" for line in infrastructure[:3]],
        *[f"决策：{line}" for line in decision[:3]],
    ]
    return Check("P7 失败归类", True, tuple(evidence)), len(infrastructure)


def check_p8(rows: Sequence[RunRow], problem: str) -> Check:
    """P8：该目录能被 `aggregate_rounds.py` 的现有入口读成逐样本行（只调用，不改它）。"""
    if problem:
        return Check("P8 样本可用性", False, (problem,))
    return Check(
        "P8 样本可用性",
        bool(rows),
        (
            f"load_round_rows 产出 {len(rows)} 行，覆盖 "
            f"{len({row.sample_id for row in rows})} 个样本",
        ),
    )


# ---- 两个入口 ----


def report(root: Path) -> int:
    """`--root`：逐项打印 P1–P8 与总判定，返回退出码（全过 0，否则非 0）。"""
    runs, run_problems = read_runs(root)
    graders, grader_problems = read_grader_names(root)
    try:
        rows, row_problem = tuple(load_round_rows("p8", root)), ""
    except Exception as exc:  # noqa: BLE001 —— 外部产物，读不动就记证据
        rows, row_problem = (), f"load_round_rows 失败：{type(exc).__name__}: {exc}"
    scored = {f"{row.sample_id}#t{row.epoch}": row for row in rows if row.epoch is not None}
    try:
        guard = _load_json(root / "cost_guard.json")
    except ReportInputError as exc:
        unreadable = str(exc)
        p1 = Check("P1 退出码与异常栈", False, (unreadable,))
        p6 = Check("P6 花费与 token 用量", False, (unreadable,))
    else:
        p1, p6 = check_p1(root, guard), check_p6(guard, rows)
    p7, infrastructure = check_p7(runs, scored)
    checks = [
        p1,
        check_p2(runs, rows, graders, (*grader_problems, *run_problems)),
        check_p3(runs),
        check_p4(runs),
        check_p5(runs, scored),
        p6,
        p7,
        check_p8(rows, row_problem),
    ]
    for check in checks:
        print(f"[{'PASS' if check.passed else 'FAIL'}] {check.name}")
        print("".join(f"       {line}\n" for line in check.evidence), end="")
    failed = [check.name.split()[0] for check in checks if not check.passed]
    if not failed and not infrastructure:
        print("\n总判定：上线验收通过（P1–P8 全通过，无基础设施类失败）")
        return 0
    print(
        f"\n总判定：不通过（未通过项 {'、'.join(failed) or '无'}；"
        f"基础设施类失败 {infrastructure} 条）"
    )
    return 1


def _environment() -> Check:
    """预检：跑在项目 venv 里（worktree 与主仓库共用一个 venv 也算），包从本仓库导入。"""
    import pokemon_agent

    prefix = Path(sys.prefix).resolve()
    package = Path(pokemon_agent.__file__ or "").resolve()
    in_venv = sys.prefix != sys.base_prefix
    return Check(
        "预检·venv 与导入路径",
        in_venv and package.is_relative_to(REPO_ROOT),
        (
            f"解释器 {sys.executable}",
            f"sys.prefix={prefix}（venv={in_venv}）",
            f"pokemon_agent 来自 {package}",
            f"仓库根 {REPO_ROOT}",
        ),
    )


def _assets(version: str) -> tuple[list[Check], list[dict[str, str]]]:
    """预检：ROM 与起点存档；返回样本清单供用户挑。"""
    from evals.agent_goal_run.dataset import load
    from evals.dataset.errors import DatasetError

    rom, listing = REPO_ROOT / "assets" / "rom", []
    try:
        data = rom.read_bytes()
        title = data[0x0134:0x0144].rstrip(b"\x00").decode("ascii", "replace")
        digest = hashlib.sha256(data).hexdigest()
        ok = len(data) == 1048576 and title == "POKEMON RED" and digest == EXPECTED_ROM_SHA256
        rom_line = f"ROM：{len(data)} 字节，标题 {title!r}，sha256={digest}"
    except OSError as exc:
        ok, rom_line = False, f"读不到 ROM {rom}：{exc}"
    try:
        samples = load(version)
        listing = [
            {"sample_id": s.sample_id, "tier": s.tier, "category": s.category} for s in samples
        ]
        data_line = f"版本 {version}：{len(samples)} 条样本的起点 .state 全部对得上"
    except (DatasetError, OSError, ValueError) as exc:
        ok, data_line = False, f"数据集：{type(exc).__name__}: {exc}"
    return [Check("预检·ROM 与起点存档", ok, (rom_line, data_line))], listing


def check_config(config_path: Path, profile: str | None) -> tuple[Check, Mapping[str, Any]]:
    """预检：`config.json` ＋ profile 能加载；型号、接入点、密钥环境变量齐全（只报有/无）。"""
    from evals.runconfig import (
        load_config,
        resolve_model_thinking,
        resolve_models,
        resolve_result_grader,
    )
    from pokemon_agent.brain.providers import provider_for
    from pokemon_agent.env import load_env_file

    try:
        load_env_file()
        cfg = load_config(config_path, profile=profile)
        models = resolve_models(cfg["models"])
        resolve_model_thinking(cfg)
        grader = resolve_result_grader(cfg["evaluation_models"])
    except (OSError, ValueError, RuntimeError) as exc:
        return Check("预检·配置与模型", False, (f"{type(exc).__name__}: {exc}",)), {}
    issues: list[str] = []
    evidence = [f"profile={profile or '默认'} version={cfg['version']} split={cfg['split']}"]
    for link, model in models.items():
        try:
            provider = provider_for(
                model, temperature=0.0, max_tokens=1, timeout=60.0, thinking=False
            )
        except (ValueError, RuntimeError) as exc:
            issues.append(f"{link}={model}：{type(exc).__name__}: {exc}")
            continue
        evidence.append(
            f"{link}={model} base_url={provider.BASE_URL} "
            f"密钥 {' / '.join(provider.API_KEY_ENVS)}=有"
        )
    state = "有" if os.environ.get(grader.api_key_env) else "无"
    evidence.append(
        f"评分员 {grader.model} base_url={grader.base_url} 密钥 {grader.api_key_env}={state}"
    )
    return Check("预检·配置与模型", not issues, tuple(evidence + issues)), cfg


def preflight(
    profile: str | None,
    config_path: Path,
    *,
    environment: Callable[[], Check] = _environment,
    assets: Callable[[str], tuple[list[Check], list[dict[str, str]]]] = _assets,
    config: Callable[[Path, str | None], tuple[Check, Mapping[str, Any]]] = check_config,
) -> int:
    """`--preflight`：跑预检、打印 JSON 与末行 PASS/FAIL，返回退出码。"""
    config_check, resolved = config(config_path, profile)
    asset_checks, listing = assets(str(resolved.get("version") or ""))
    checks = [environment(), *asset_checks, config_check]
    payload = {
        "profile": profile,
        "version": resolved.get("version"),
        "samples": listing,
        "checks": [
            {"name": c.name, "passed": c.passed, "evidence": list(c.evidence)} for c in checks
        ],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    passed = all(check.passed for check in checks)
    print("PASS" if passed else "FAIL")
    return 0 if passed else 1


def main(argv: Sequence[str] | None = None) -> int:
    """解析参数、选入口；两个口都不给时报用法错误。"""
    parser = argparse.ArgumentParser(description="上线验收 CP0 报告（只读，不调模型）")
    parser.add_argument(
        "--preflight", action="store_true", help="预检：venv/ROM/存档/配置/本地模型"
    )
    parser.add_argument("--root", type=Path, help="一次真机运行的输出目录")
    parser.add_argument("--profile", default=None, help="预检用哪个 eval profile")
    parser.add_argument("--config", type=Path, default=REPO_ROOT / "config.json")
    arguments = parser.parse_args(argv)
    if arguments.preflight:
        return preflight(arguments.profile, arguments.config.resolve())
    if arguments.root is None:
        parser.error("要么 --preflight，要么 --root <输出目录>")
    return report(arguments.root.resolve())


if __name__ == "__main__":
    sys.exit(main())

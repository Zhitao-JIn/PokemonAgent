"""Measure real memlab MCP calls and retain the corresponding service ledgers."""

from __future__ import annotations

import argparse
import json
import math
import os
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from decimal import Decimal
from functools import cache, partial
from importlib import import_module
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory, mkdtemp
from time import perf_counter
from unittest.mock import patch

import yaml

from evals.paths import REPO_ROOT
from pokemon_agent.mcpclient import (
    McpCallTimeout,
    McpClient,
    McpToolError,
    MemlabMcpTool,
    mcp_endpoint,
)
from pokemon_agent.mcpclient.memlab_tool import MemoryEvent, RetrieveResult

ROOT = REPO_ROOT / ".pytest_tmp_memadapter"
EXECUTABLE = Path(r"D:\Users\GummiGu\PycharmProjects\memlab\.venv\Scripts\memlab.exe")
MODEL = "claude-haiku-5-5"
LIMIT = Decimal("5")
EXCHANGE = Decimal("7.2")
REQUEST_RESERVE_USD = Decimal("0.25")
SCOPE = "campaign/c/run/r/episode/e/task/t"


class StopLiveRun(BaseException):
    """Stop before another paid request can exceed the authorized scope."""


def llm_rows(root: Path) -> list[dict]:
    return [
        json.loads(line)
        for ledger in root.rglob("llm.jsonl")
        if ledger.parent.name == "ledger"
        for line in ledger.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def spend(rows: list[dict]) -> Decimal:
    return sum((Decimal(str(row["usage"]["cost_usd"])) for row in rows), Decimal(0))


def redact(text: str) -> str:
    for name in ("ANTHROPIC_API_KEY", "MEMLAB_TOKEN"):
        if token := os.getenv(name):
            text = text.replace(token, "[redacted]")
    return text


class LiveMemlab(MemlabMcpTool):
    """Apply the cumulative spending gate to the only operation that requests a model."""

    def agent_retrieve(self, task: str, instructions: str = "") -> RetrieveResult:
        prior_errors = failures_at_start()
        rows = llm_rows(ROOT / "930-live")
        check_model_ledger(rows, prior_errors)
        if (spend(rows) + REQUEST_RESERVE_USD) * EXCHANGE > LIMIT:
            raise StopLiveRun("The next retrieval could exceed the authorized cumulative spend")
        try:
            return super().agent_retrieve(task, instructions)
        finally:
            check_model_ledger(llm_rows(ROOT / "930-live"), prior_errors)


def _auth_failures(rows: list[dict]) -> list[dict]:
    indicators = (
        "401",
        "403",
        "authentication",
        "permissiondenied",
        "invalid api-key",
        "unauthorized",
        "forbidden",
    )
    return [
        row
        for row in rows
        if any(word in (row.get("error") or "").casefold() for word in indicators)
    ]


@cache
def failures_at_start() -> int:
    """Retain prior rejected requests for spending and isolate new authentication failures."""
    return len(_auth_failures(llm_rows(ROOT / "930-live")))


def check_model_ledger(rows: list[dict], prior_errors: int) -> None:
    if spend(rows) * EXCHANGE >= LIMIT or any(row["model"] != MODEL for row in rows):
        raise StopLiveRun("Unexpected model or spending limit reached")
    rejected = _auth_failures(rows)
    if len(rejected) > prior_errors:
        raise StopLiveRun(redact(json.dumps(rejected[-1], ensure_ascii=False)))


@contextmanager
def live_remote(directory: Path) -> Iterator[tuple[LiveMemlab, Path]]:
    """Start the configured service and preserve its temp files and logs for review."""
    directory.mkdir(parents=True, exist_ok=True)
    config = yaml.safe_load((REPO_ROOT / "memlab_service.yaml").read_text(encoding="utf-8"))
    config["llm"].update(model=MODEL, spend_limit_usd=0.5)
    base = directory / "base.yaml"
    with base.open("x", encoding="utf-8") as stream:
        yaml.safe_dump(config, stream, allow_unicode=True)
    instance_module = import_module("evals.common.memlab_instance")
    retained_directory = partial(TemporaryDirectory, delete=False)
    with (
        patch.object(instance_module, "TemporaryDirectory", retained_directory),
        ExitStack() as stack,
    ):
        for attempt in range(2):
            try:
                instance = stack.enter_context(
                    instance_module.memlab_instance(base, directory, command=(str(EXECUTABLE),))
                )
                break
            except TimeoutError:
                if attempt:
                    raise
        client = McpClient(
            mcp_endpoint(instance.url),
            180,
            headers={"Authorization": f"Bearer {instance.token}"},
        )
        client.start()
        stack.callback(client.stop)
        yield LiveMemlab(client), instance.data_root


def event(seq: int) -> MemoryEvent:
    return MemoryEvent(
        id=f"bench:{seq}",
        scope=SCOPE,
        seq=seq,
        kind="act",
        text="移动到下一个路标",
        payload={"step": seq},
        occurred_at="2026-11-25T00:00:00Z",
    )


def distribution(samples: list[float]) -> dict:
    ordered = sorted(samples)
    return {
        "samples_ms": samples,
        "median_ms": median(samples),
        "p95_ms": ordered[math.ceil(len(samples) * 0.95) - 1],
        "max_ms": ordered[-1],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-retrieval", action="store_true", help="Measure startup and ingestion only."
    )
    options = parser.parse_args()
    if not options.skip_retrieval and (
        os.getenv("MEMLAB_LIVE") != "1" or not os.getenv("ANTHROPIC_API_KEY")
    ):
        raise SystemExit("Set MEMLAB_LIVE=1 and supply ANTHROPIC_API_KEY in the environment")

    live_root = ROOT / "930-live"
    live_root.mkdir(parents=True, exist_ok=True)
    output = ROOT / "930_bench.json"
    if output.exists():
        report = json.loads(output.read_text(encoding="utf-8"))
        if options.skip_retrieval or "retrieval_measurement" in report:
            raise SystemExit("930_bench.json already contains the requested measurements")
    else:
        bench_root = Path(mkdtemp(prefix="bench-", dir=live_root))
        report = measure_local(bench_root)
    if not options.skip_retrieval:
        retrieval_root = Path(mkdtemp(prefix="bench-query-", dir=live_root))
        samples = measure_retrieval(retrieval_root)
        successful = [sample["milliseconds"] for sample in samples if sample["status"] == "ok"]
        report["retrieval_measurement"] = {
            "memlab_head": "5cea9b3",
            "samples": samples,
            "statistics": distribution(successful) if successful else None,
            "timeouts": sum(sample["status"] == "timeout" for sample in samples),
        }
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def measure_local(bench_root: Path) -> dict:
    startup = []
    for sample in range(10):
        start = perf_counter()
        with live_remote(bench_root / f"startup-{sample}") as (_remote, _data):
            startup.append((perf_counter() - start) * 1000)
    ingest = []
    with live_remote(bench_root / "ingest") as (remote, _data):
        for seq in range(200):
            item = event(seq)
            start = perf_counter()
            result = remote.events_ingest([item])
            ingest.append((perf_counter() - start) * 1000)
            assert result.stored == 1 and not result.rejected
    return {
        "ingest": distribution(ingest),
        "startup": distribution(startup),
        "retrieval": [],
        "retrieval_status": "skipped",
    }


def measure_retrieval(bench_root: Path) -> list[dict]:
    retrieval = []
    with live_remote(bench_root / "retrieval") as (remote, data):
        remote.units_note(SCOPE, "宝可梦中心里的护士", "# 护士\n先进入宝可梦中心，再和护士交谈。\n")
        for query in range(5):
            before = llm_rows(data)
            start = perf_counter()
            result = None
            error = ""
            try:
                result = remote.agent_retrieve("在哪能恢复队伍？", "请查阅中心护士的单元总结。")
                error = result.error or ""
            except (McpCallTimeout, McpToolError) as exc:
                if not isinstance(exc, McpCallTimeout) and not _is_timeout(str(exc)):
                    raise
                error = str(exc)
            elapsed = (perf_counter() - start) * 1000
            rows = llm_rows(data)[len(before) :]
            status = "timeout" if _is_timeout(error) else "error" if error else "ok"
            sample = {
                "query": query + 1,
                "milliseconds": elapsed,
                "cost_usd": str(spend(rows)),
                "model_replies": len(rows),
                "notes": len(result.notes) if result is not None else 0,
                "status": status,
                "error": redact(error),
            }
            with (bench_root / "retrieval_samples.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(sample, ensure_ascii=False) + "\n")
            retrieval.append(sample)
    return retrieval


def _is_timeout(error: str) -> bool:
    normalized = error.casefold()
    return "timeout" in normalized or "timed out" in normalized


if __name__ == "__main__":
    main()

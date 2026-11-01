"""从 Python 启动短期端到端评测；K（来自 config.json 的 epochs）同时控制重复次数和并行样本上限。"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from inspect_ai import eval as inspect_eval

from evals.agent_short_goal_run.task import agent_short_goal_run
from evals.runconfig import load_config

K = int(load_config()["epochs"])


def _arguments(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse per-run dataset, prompt, and output overrides while keeping K script-controlled."""
    config = load_config()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, help="Unique root for this eval log and traces")
    parser.add_argument("--version", default=str(config["version"]))
    parser.add_argument("--split", default=str(config["split"]) if config["split"] else None)
    parser.add_argument("--samples", nargs="*", default=config.get("samples") or None)
    parser.add_argument("--timeout", type=int, default=int(config["timeout"]))
    parser.add_argument("--trace-backend", default=str(config.get("trace_backend", "local")))
    parser.add_argument("--prompt-registry", default=config.get("prompt_registry"))
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    """Run each selected sample K times, with at most K concurrent samples."""
    if K < 1:
        raise ValueError(f"K must be at least 1, received {K}")
    arguments = _arguments(argv)
    output = Path(arguments.output).resolve()
    task_args = {
        "version": arguments.version,
        "split": arguments.split,
        "samples": arguments.samples,
        "timeout": arguments.timeout,
        "log_dir": str(output),
        "trace_backend": arguments.trace_backend,
        "transcript": False,
        "prompt_registry": arguments.prompt_registry,
        "k": K,
    }
    inspect_eval(
        agent_short_goal_run,
        task_args=task_args,
        epochs=K,
        max_samples=K,
        max_connections=K,
        log_dir=str(output),
        display="none",
        continue_on_fail=True,
    )


if __name__ == "__main__":
    main()

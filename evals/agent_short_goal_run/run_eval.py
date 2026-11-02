"""启动一个 epoch 的短期评测；每个 task 内的 times 由 solver 并行调度。"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from inspect_ai import eval as inspect_eval

from evals.agent_short_goal_run.dataset import load as load_samples
from evals.agent_short_goal_run.scorer import RULES
from evals.agent_short_goal_run.task import _select, agent_short_goal_run
from evals.runconfig import load_config

CONFIG = load_config()
TIMES = int(CONFIG["times"])
EPOCHS = int(CONFIG["epochs"])


def _arguments(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse per-run dataset, prompt, and output overrides while keeping K script-controlled."""
    config = load_config()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, help="Unique root for this eval log and traces")
    parser.add_argument("--version", default=str(config["version"]))
    parser.add_argument("--split", default=str(config["split"]) if config["split"] else None)
    parser.add_argument("--samples", nargs="*", default=config.get("samples") or None)
    parser.add_argument("--timeout", type=int, default=int(config["timeout"]))
    parser.add_argument("--epoch", type=int, required=True)
    parser.add_argument("--trace-backend", default=str(config.get("trace_backend", "local")))
    parser.add_argument("--prompt-registry", default=config.get("prompt_registry"))
    parser.add_argument(
        "--times-parallelism",
        type=int,
        default=int(config.get("times_parallelism", config["times"])),
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    """Run the selected task set once; each task solver runs its configured times."""
    if TIMES < 1:
        raise ValueError(f"times must be at least 1, received {TIMES}")
    arguments = _arguments(argv)
    if not 1 <= arguments.times_parallelism <= TIMES:
        raise ValueError("times-parallelism must be between 1 and times")
    if not 1 <= arguments.epoch <= EPOCHS:
        raise ValueError("epoch must be between 1 and configured epochs")
    output = Path(arguments.output).resolve()
    selected_samples = _select(
        load_samples(arguments.version, rule_ids=set(RULES)),
        arguments.split,
        arguments.samples,
    )
    selected_ids = [sample.sample_id for sample in selected_samples]
    task_args = {
        "version": arguments.version,
        "split": arguments.split,
        "samples": selected_ids,
        "timeout": arguments.timeout,
        "log_dir": str(output),
        "trace_backend": arguments.trace_backend,
        "transcript": False,
        "prompt_registry": arguments.prompt_registry,
        "times": TIMES,
        "times_parallelism": arguments.times_parallelism,
        "baseline_epoch": arguments.epoch,
    }
    inspect_eval(
        agent_short_goal_run,
        task_args=task_args,
        epochs=1,
        max_samples=1,
        max_connections=arguments.times_parallelism,
        log_dir=str(output),
        display="none",
        continue_on_fail=True,
    )


if __name__ == "__main__":
    main()

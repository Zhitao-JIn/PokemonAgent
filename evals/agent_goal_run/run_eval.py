"""启动一个 epoch 的目标评测（预算与模型由 --profile 选择，数据集由 --version 决定）。

每个 task 内的 times 由 solver 调度，同一 task 的多次运行共用一个 scorer 结算。
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from inspect_ai import eval as inspect_eval

from evals.agent_goal_run.dataset import load as load_samples
from evals.agent_goal_run.scorer import RULES
from evals.agent_goal_run.task import _select, agent_goal_run
from evals.common.shared_memory import bind_shared_memory, shared_memory_service
from evals.runconfig import CONFIG_PATH, load_config
from pokemon_agent.env import load_env_file


def _arguments(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """解析本次的数据集、提示词与输出覆盖；`times` 缺省读 config，可对冒烟覆写。"""
    bootstrap = argparse.ArgumentParser(add_help=False)
    bootstrap.add_argument("--config", default=str(CONFIG_PATH))
    bootstrap.add_argument("--profile", default=None)
    bootstrap_arguments, _ = bootstrap.parse_known_args(argv)
    config = load_config(bootstrap_arguments.config, profile=bootstrap_arguments.profile)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=bootstrap_arguments.config)
    parser.add_argument("--profile", default=bootstrap_arguments.profile)
    parser.add_argument("--output", required=True, help="Unique root for this eval log and traces")
    parser.add_argument("--version", default=str(config["version"]))
    parser.add_argument("--split", default=str(config["split"]) if config["split"] else None)
    parser.add_argument("--samples", nargs="*", default=config.get("samples") or None)
    parser.add_argument("--timeout", type=int, default=int(config["budget"]["wall_clock_s"]))
    parser.add_argument("--epoch", type=int, required=True)
    parser.add_argument("--trace-backend", default=str(config.get("trace_backend", "local")))
    parser.add_argument("--prompt-registry", default=config.get("prompt_registry"))
    parser.add_argument(
        "--times",
        type=int,
        default=None,
        help="本次运行的重复次数；缺省读 config.times（冒烟可传 1）",
    )
    parser.add_argument("--times-parallelism", type=int, default=None)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    """Run the selected task set once; each task solver runs its configured times."""
    arguments = _arguments(argv)
    config_path = str(Path(arguments.config).resolve())
    config = load_config(config_path, profile=arguments.profile)
    configured_times = int(config["times"])
    configured_epochs = int(config["epochs"])
    if configured_times < 1:
        raise ValueError(f"times must be at least 1, received {configured_times}")
    times = arguments.times if arguments.times is not None else configured_times
    times_parallelism = (
        arguments.times_parallelism
        if arguments.times_parallelism is not None
        else int(config.get("times_parallelism", times))
    )
    if times < 1:
        raise ValueError(f"times must be at least 1, received {times}")
    if not 1 <= times_parallelism <= times:
        raise ValueError("times-parallelism must be between 1 and times")
    if not 1 <= arguments.epoch <= configured_epochs:
        raise ValueError("epoch must be between 1 and configured epochs")
    output = Path(arguments.output).resolve()
    selected_samples = _select(
        load_samples(arguments.version, rule_ids=set(RULES)),
        arguments.split,
        arguments.samples,
    )
    selected_ids = [sample.sample_id for sample in selected_samples]
    task_args = {
        "config_path": config_path,
        "profile": arguments.profile,
        "version": arguments.version,
        "split": arguments.split,
        "samples": selected_ids,
        "timeout": arguments.timeout,
        "log_dir": str(output),
        "trace_backend": arguments.trace_backend,
        "transcript": False,
        "prompt_registry": arguments.prompt_registry,
        "times": times,
        "times_parallelism": times_parallelism,
        "baseline_epoch": arguments.epoch,
    }
    load_env_file()
    with (
        shared_memory_service() as (memory_url, memory_secret),
        bind_shared_memory(memory_url, memory_secret),
    ):
        inspect_eval(
            agent_goal_run,
            task_args=task_args,
            epochs=1,
            max_samples=1,
            max_connections=times_parallelism,
            log_dir=str(output),
            display="none",
            continue_on_fail=True,
        )


if __name__ == "__main__":
    main()

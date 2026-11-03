"""不调用模型地执行真实中期 oracle，并以正式机械规则离线评分。"""

import argparse
import json
from pathlib import Path

from evals.agent_goal_run.dataset.schemas import EvalSample
from evals.agent_goal_run.scorer.rules.mid_composition import evaluate
from evals.agent_goal_run.scorer.stream import RunStream
from pokemon_agent.direct.trace.content import EpisodeStartContent, RunEndContent, RunStartContent

from .composition import execute
from .composition_console import CompositionConsole
from .runner import world_session


def verify(directory: Path, output: Path, numbers: list[int]) -> list[dict[str, object]]:
    """执行选定样本并保存物理观察和独立评分；异常透传。"""
    output.mkdir(parents=True, exist_ok=False)
    samples = [
        EvalSample.model_validate_json(line)
        for line in (directory / "samples.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    results: list[dict[str, object]] = []
    for number, sample in enumerate(samples, start=1):
        if numbers and number not in numbers:
            continue
        print(f"oracle M{number:02d} {sample.sample_id}", flush=True)
        results.append(_verify_one(directory, output, number, sample))
        (output / "report.json").write_text(
            json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return results


def _verify_one(
    directory: Path, output: Path, number: int, sample: EvalSample
) -> dict[str, object]:
    """从冻结存档完成一次真实参考执行，不以自报结果替代机械评分。"""
    with world_session(directory / sample.start.source_state) as source:
        console = CompositionConsole(source.world)
        console.record(
            "run_start",
            RunStartContent(goals=[sample.goal], success_criteria=[sample.success_criteria]),
        )
        console.record(
            "episode_start",
            EpisodeStartContent(
                episode_goal_id=sample.sample_id,
                goal=sample.goal,
                success_criteria=sample.success_criteria,
                max_steps=12,
            ),
        )
        console.sense()
        try:
            execute(console, number)
        finally:
            _save_events(output / f"M{number:02d}.jsonl", console)
        console.record(
            "run_end",
            RunEndContent(
                total=1,
                succeeded=1,
                termination="goal_done",
                judge_reason="oracle 执行结束；成败由机械规则独立核对",
            ),
        )
        verdict = evaluate(RunStream(console.events), sample, number)
        _save_events(output / f"M{number:02d}.jsonl", console)
        print(verdict.outcome, verdict.reason, flush=True)
        return {
            "number": number,
            "sample_id": sample.sample_id,
            "verdict": verdict.model_dump(mode="json"),
            "calls": len(console.script_calls),
        }


def _save_events(path: Path, console: CompositionConsole) -> None:
    """保存类型化 oracle 原始记录，包含所有实际观察。"""
    path.write_text(
        "\n".join(event.model_dump_json(serialize_as_any=True) for event in console.events) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    """指定冻结目录、独立输出目录与可选样本编号。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--numbers", type=int, nargs="*", default=[])
    arguments = parser.parse_args()
    results = verify(arguments.dataset, arguments.output, arguments.numbers)
    if any(result["verdict"]["outcome"] != "pass" for result in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

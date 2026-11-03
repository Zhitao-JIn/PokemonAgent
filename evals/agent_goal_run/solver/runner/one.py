"""跑一条样本（在独立子进程里，工作目录 = 仓库根）：加载原始 `.state` → 跑完一个 run。

只落盘、不判定。工作目录 `runs/<sample_id>#t<n>/` 下放本条样本独立的
`trace/`、`memory/`、`checkpoints/`，最后写 `run.json`（`run_id`、`invalid`、`error`）
与 `run_result.json`（`RunResult`，V8）。
起点校验不通过记 `invalid`，run 自己出错只记 `error`——它是被测系统的问题，由红线 R1 判。

**三档的组装（spec D9/D10）**：`long` 与现状一致（空目标表 + run goal，规划自由）；
`mid` 把样本的目标表传进去并在样本级配置里打开 `eval_freeze_run_plan`；`short` 只给一条目标、
把它的 task 表经 `eval_frozen_subgoals` 传进去，两个冻结开关都打开。目标 / task 的 `task_id`
按样本 id 编号（`<sample_id>-g<n>` / `<sample_id>-g<n>-t<m>`），run goal 仍显式传入。

评测 solver 会为每条样本启动独立 world 与 memory 服务，并复制仓库 knowledge；若设置了
`MCP_WORLD_SERVER_URL` 或 `MCP_MEMORY_SERVER_URL`，对应服务会复用已有地址（调试用）。
该样本结束后服务随之关闭。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from evals.agent_goal_run.dataset.build.preconditions import (
    PREFLIGHT_CHECK_IDS,
    validate_start,
)
from evals.agent_goal_run.dataset.loader import DATASET_DIR
from evals.agent_goal_run.dataset.schemas import EvalSample
from evals.agent_goal_run.solver.runner.failure import exception_leaves
from evals.common.overlay import sample_overlay, write_overlay
from evals.dataset.errors import DatasetError
from evals.paths import REPO_ROOT
from pokemon_agent.brain import Goal
from pokemon_agent.build import build_real
from pokemon_agent.env import load_env_file
from pokemon_agent.schemas.harness import (
    FromHarnessToGameToolPerceiveTaskResp,
)

RUN_RECORD = "run.json"
RUN_RESULT = "run_result.json"


def loop_overrides(sample: EvalSample) -> dict[str, bool]:
    """档位 → 样本级 `loop` 覆盖：冻结哪一层规划。`long` 不覆盖任何东西（与现状一致）。"""
    if sample.tier == "long":
        return {}
    if sample.tier == "mid":
        return {"eval_freeze_run_plan": True, "eval_freeze_episode_plan": False}
    return {"eval_freeze_run_plan": True, "eval_freeze_episode_plan": True}


def run_arguments(sample: EvalSample) -> tuple[list[Goal], dict[str, list[Goal]] | None]:
    """档位 → `harness.run` 的目标表与冻结子目标表（键 = 目标条目的 `goal_id`）。

    `long` 与现状一致：空目标表、不传冻结子目标表（None）。`mid` 只给目标表；
    `short` 还给每条目标带着自己的 task 表。身份按 D10 编：目标 `<sample_id>-g<n>`，
    它下面第 m 个 task 是 `<sample_id>-g<n>-t<m>`（都从 1 起）。
    """
    if sample.tier == "long":
        return [], None
    goals = [
        Goal(
            goal_id=f"{sample.sample_id}-g{index}",
            goal=item.goal,
            success_criteria=item.success_criteria,
            max_steps=item.max_steps,
        )
        for index, item in enumerate(sample.goals, start=1)
    ]
    eval_frozen_subgoals = {
        goal.goal_id: [
            Goal(
                goal_id=f"{goal.goal_id}-t{offset}",
                goal=task.goal,
                success_criteria=task.success_criteria,
                max_steps=task.max_steps,
            )
            for offset, task in enumerate(item.tasks, start=1)
        ]
        for goal, item in zip(goals, sample.goals, strict=True)
        if item.tasks
    }
    return goals, eval_frozen_subgoals or None


def run_one(
    sample: EvalSample,
    work: Path,
    *,
    run_config_path: str,
    time_index: int = 1,
    effective_budget: dict[str, int] | None = None,
) -> None:
    """跑一条样本并写 `run.json`。前置条件：当前工作目录是仓库根。
    `time_index` 从 1 起；调用方为每次 time 提供独立工作目录。
    `run_config_path` 是预算、型号及 trace 后端覆盖层，与样本覆盖层一起交给装配点。
    """
    assert Path.cwd().resolve() == REPO_ROOT.resolve(), "run_one 要从仓库根起跑"
    assert time_index >= 1, "time_index 从 1 起"
    load_env_file(REPO_ROOT / ".env")
    work.mkdir(parents=True, exist_ok=True)

    run_id = run_id_for(sample.sample_id, time_index)
    overlay = sample_overlay(run_id=run_id, work=work)
    if effective_budget is not None:
        overlay["budget"] = {
            key: effective_budget[key]
            for key in ("max_total_actions", "wall_clock_s", "max_episodes")
        }
    overrides = loop_overrides(sample)
    if overrides:
        overlay["loop"] = overrides
    sample_config, _digest = write_overlay(work / "config-main.json", overlay)
    game = None
    stage = "build"
    try:
        harness, game = build_real(config=[run_config_path, sample_config])
        stage = "start_state"
        state_path = DATASET_DIR / sample.dataset_version / sample.start.source_state
        game.use_start_state(state_path)
        if sample.check_id in PREFLIGHT_CHECK_IDS or sample.mechanical_contract is not None:
            stage = "preflight_reset"
            game.reset()
            stage = "preflight_perceive"
            perceived = game.perceive_task()
            stage = "start_validation"
            if not _valid_start(sample, perceived, work, run_id, effective_budget):
                return
        stage = "harness_run"
        # 目标表与冻结子目标表由档位决定（`run_arguments`）：long 仍是空表 + None，
        # 执行目标全部由 run planner 建；mid / short 用样本给的表（id 按样本编）。
        goals, eval_frozen_subgoals = run_arguments(sample)
        result = harness.run(
            run_id,
            goals,
            run_goal=Goal(goal=sample.goal, success_criteria=sample.success_criteria),
            sample_id=sample.sample_id,
            eval_frozen_subgoals=eval_frozen_subgoals,
        )
        stage = "write_result"
        (work / RUN_RESULT).write_text(result.model_dump_json(indent=2), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001 —— 运行错误保留给红线 R1
        leaves = json.dumps(
            [leaf.model_dump() for leaf in exception_leaves(exc)], ensure_ascii=False
        )
        _record(
            work,
            run_id,
            error=f"stage={stage}; {type(exc).__name__}: {exc}; leaves={leaves}",
            budget=effective_budget,
        )
        return
    finally:
        if game is not None:
            game.release_lease()
    _record(work, run_id, budget=effective_budget)


def _valid_start(
    sample: EvalSample,
    perceived: FromHarnessToGameToolPerceiveTaskResp,
    work: Path,
    run_id: str,
    budget: dict[str, int],
) -> bool:
    """原样执行起点判据；数据不合格只记 invalid，不进入正式 run。"""
    try:
        validate_start(sample, perceived.ram, perceived.observation)
    except DatasetError as exc:
        _record(
            work,
            run_id,
            invalid=f"{sample.sample_id}（{sample.check_id}）：{exc}",
            budget=budget,
        )
        return False
    return True


def run_id_for(sample_id: str, time_index: int = 1) -> str:
    """为每个 task 内的 time 生成独立 run ID。"""
    assert time_index >= 1, "time_index 从 1 起"
    return f"eval-{sample_id}#t{time_index}"


def _record(
    work: Path,
    run_id: str,
    *,
    invalid: str = "",
    error: str = "",
    budget: dict[str, int] | None = None,
) -> None:
    """写本条样本的批跑小结。trace 执行线固定为 main。"""
    payload = {"run_id": run_id, "invalid": invalid, "error": error}
    if budget is not None:
        payload["effective_budget"] = budget
    (work / RUN_RECORD).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    if invalid or error:
        print(f"{run_id}: {invalid or error}", file=sys.stderr)


__all__ = ["loop_overrides", "run_arguments", "run_id_for", "run_one"]

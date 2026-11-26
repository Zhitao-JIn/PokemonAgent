"""评测样本预算推导与审计字段的合成用法。"""

import asyncio
import json
from contextlib import contextmanager

from _harness_fixtures.memlab import stub_eval_memlab
from inspect_ai.solver import TaskState

from evals.agent_goal_run.dataset.loader import load
from evals.agent_goal_run.solver.record import RunOneRecord
from evals.agent_goal_run.solver.runner.one import _record
from evals.agent_goal_run.solver.solver import run_one_solver
from evals.agent_goal_run.task import agent_goal_run
from evals.common.budget import derive_sample_budget, sample_timeout
from evals.common.overlay import eval_overlay, sample_overlay, write_overlay
from evals.runconfig import load_config
from pokemon_agent.settings import load_config as load_app_config


def _samples():
    short = load("v20261028_short_frozen")[0]
    mid = next(
        sample for sample in load("v20261028_mid") if sample.sample_id == "mid_heal_buy_return"
    )
    long = load("v20261028_long")[0]
    return short, mid, long


def test_budget_uses_configured_time_and_preserves_long_action_limit():
    short, mid, long = _samples()
    config = {
        "budget": {"max_total_actions": 60, "wall_clock_s": 600, "max_episodes": 3},
    }

    assert derive_sample_budget(short, config) == {
        "max_total_actions": 60,
        "wall_clock_s": 600,
        "timeout": 600,
        "max_episodes": 3,
    }
    assert derive_sample_budget(mid, config) == {
        "max_total_actions": 60,
        "wall_clock_s": 600,
        "timeout": 600,
        "max_episodes": 3,
    }
    assert derive_sample_budget(long, config) == {
        "max_total_actions": 720,
        "wall_clock_s": 600,
        "timeout": 600,
        "max_episodes": 3,
    }


def test_tier_configs_include_base_time():
    for sample, tier, expected in zip(
        _samples(), ("short", "mid", "long"), (360, 1680, 17520), strict=True
    ):
        config = load_config(profile=tier)
        budget = derive_sample_budget(sample, config)
        assert budget["wall_clock_s"] == expected
        assert budget["timeout"] == expected


def test_sample_overlay_budget_passes_strict_app_config_validation(tmp_path):
    short, mid, long = _samples()
    config = load_config()
    base = eval_overlay(config)

    for sample in (mid, long):
        overlay = {
            **base,
            **sample_overlay(
                run_id="budget-test",
                work=tmp_path / sample.sample_id,
                sample=sample,
                config=config,
            ),
        }
        path, _ = write_overlay(tmp_path / f"{sample.sample_id}.json", overlay)
        app = load_app_config(path).config
        assert (
            app.budget.max_total_actions
            == derive_sample_budget(sample, config)["max_total_actions"]
        )
        assert "effective_budget" not in overlay

    short_budget = sample_overlay(
        run_id="short-test",
        work=tmp_path / "short",
        sample=short,
        config=config,
    )["budget"]
    mid_budget = sample_overlay(
        run_id="mid-test",
        work=tmp_path / "mid",
        sample=mid,
        config=config,
    )["budget"]
    assert short_budget == mid_budget


def test_run_record_contains_effective_budget(tmp_path):
    budget = {"max_total_actions": 250, "wall_clock_s": 10120, "timeout": 10420, "max_episodes": 3}

    _record(tmp_path, "eval-sample", budget=budget)

    record = RunOneRecord.model_validate_json((tmp_path / "run.json").read_text("utf-8"))
    payload = json.loads((tmp_path / "run.json").read_text("utf-8"))
    assert payload["effective_budget"] == budget
    assert record.run_id == "eval-sample"


def test_sample_timeout_is_derived_for_each_tier():
    short, mid, long = _samples()
    config = {
        "budget": {"max_total_actions": 60, "wall_clock_s": 600, "max_episodes": 3},
    }

    assert sample_timeout(short, config) == 600
    assert sample_timeout(mid, config) == 600
    assert sample_timeout(long, config) == 600


def test_solver_uses_sample_timeout_for_worker_process(tmp_path, monkeypatch):
    _, mid, _ = _samples()
    captured = []

    @contextmanager
    def fake_services(**_options):
        yield {}

    @contextmanager
    def fake_memory(_options):
        yield {"memory_space": "test-space"}

    monkeypatch.setenv("POKEMON_EVAL_SHARED_MEMORY_URL", "http://memory.fake")
    monkeypatch.setenv("POKEMON_EVAL_CONTROL_SECRET", "test-secret")
    monkeypatch.setattr("evals.agent_goal_run.solver.solver.load_samples", lambda _version: [mid])
    stub_eval_memlab(monkeypatch)
    monkeypatch.setattr("evals.agent_goal_run.solver.run_process.eval_services", fake_services)
    monkeypatch.setattr("evals.agent_goal_run.solver.run_process.eval_memory_space", fake_memory)
    monkeypatch.setattr(
        "evals.agent_goal_run.solver.run_process.subprocess.run",
        lambda *args, **kwargs: captured.append(kwargs["timeout"]),
    )
    state = TaskState(
        model="none",
        sample_id=mid.sample_id,
        epoch=1,
        input="run",
        messages=[],
        metadata={"sample_id": mid.sample_id},
    )
    config = {
        "budget": {"max_total_actions": 60, "wall_clock_s": 600, "max_episodes": 3},
    }
    solve = run_one_solver(
        report_dir=str(tmp_path),
        run_config_path=str(tmp_path / "run_config.json"),
        models={},
        timeout=600,
        version="v20261028_mid",
        transcript=False,
        budget_config=config,
    )
    (tmp_path / "run_config.json").write_text("{}", encoding="utf-8")

    asyncio.run(solve(state, None))

    assert captured == [600]


def test_baseline_context_records_sample_budgets(tmp_path, monkeypatch):
    monkeypatch.setattr("evals.agent_goal_run.task.load_env_file", lambda: None)

    agent_goal_run(
        version="v20261028_mid",
        samples=["mid_heal_buy_return"],
        log_dir=str(tmp_path),
        grader_model=None,
        transcript=False,
    )

    context = json.loads((tmp_path / "baseline_context.json").read_text(encoding="utf-8"))
    assert context["sample_budgets"]["mid_heal_buy_return"] == {
        "max_total_actions": 1728,
        "wall_clock_s": 360,
        "timeout": 360,
        "max_episodes": 12,
    }

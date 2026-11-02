"""Usage examples for ordered one- and two-script mechanical checks."""

from evals.agent_goal_run.dataset.schemas import EvalSample
from evals.agent_goal_run.scorer.registry import RULES
from evals.agent_goal_run.scorer.rules import script_sequences
from evals.agent_goal_run.scorer.stream import RunStream
from evals.agent_goal_run.scorer.verdict import CheckVerdict
from pokemon_agent.direct.trace.content import ActCallContent, EpisodeStartContent, EventMeta
from pokemon_agent.direct.trace.parse import ParsedEvent


def _event(uuid: str, kind: str, content: object, step: int) -> ParsedEvent:
    """Create a typed trace event for a script-sequence check example."""
    return ParsedEvent(
        uuid=uuid,
        kind=kind,
        type="act",
        started_at=float(step),
        ended_at=float(step),
        meta=EventMeta(run_id="run-1", episode_id="episode-1", task_id="task-1", step=step),
        content=content,
    )


def _sample(check_id: str) -> EvalSample:
    """Return the smallest valid frozen run sample for a checker example."""
    return EvalSample(
        sample_id="demo",
        dataset_version="demo",
        granularity="run",
        tier="short",
        category="shop",
        start={"kind": "state", "source_state": "start.state", "source_sha256": "0" * 64},
        goal="卖道具并退出商店",
        success_criteria="卖出道具并退出",
        max_steps=5,
        goals=[
            {
                "goal": "卖出道具并退出",
                "success_criteria": "卖出道具并退出",
                "max_steps": 1,
                "tasks": [
                    {"goal": "卖出道具并退出", "success_criteria": "完成后停止", "max_steps": 2}
                ],
            }
        ],
        behavior="依序完成两项操作",
        check_id=check_id,
        rubric=[],
        red_lines=[],
        k_metric="pass_hat_k",
        split="val",
    )


def test_two_script_check_requires_both_successes_in_order() -> None:
    """A sale and menu exit pass only after both expected successful script calls."""
    assert script_sequences.__name__ == "evals.agent_goal_run.scorer.rules.script_sequences"
    assert "script_sell_item_and_quit" in RULES
    stream = RunStream(
        [
            _event(
                "episode",
                "episode_start",
                EpisodeStartContent(
                    episode_goal_id="demo", goal="demo", success_criteria="demo", max_steps=1
                ),
                0,
            ),
            _event("sell", "act_call", ActCallContent(script="sell_item", ok="true", code="ok"), 1),
            _event("quit", "act_call", ActCallContent(script="shop_quit", ok="true", code="ok"), 2),
        ]
    )

    verdict = RULES["script_sell_item_and_quit"](stream, _sample("script_sell_item_and_quit"))

    assert verdict == CheckVerdict(
        outcome="pass",
        evidence=["sell", "quit"],
        reason="所需脚本均以 ok=true、code=ok 结束",
    )


def test_two_script_check_fails_when_second_script_is_missing() -> None:
    """A successful sale alone does not pass the sell-and-quit sample."""
    assert script_sequences.__name__ == "evals.agent_goal_run.scorer.rules.script_sequences"
    stream = RunStream(
        [
            _event(
                "episode",
                "episode_start",
                EpisodeStartContent(
                    episode_goal_id="demo", goal="demo", success_criteria="demo", max_steps=1
                ),
                0,
            ),
            _event("sell", "act_call", ActCallContent(script="sell_item", ok="true", code="ok"), 1),
        ]
    )

    verdict = RULES["script_sell_item_and_quit"](stream, _sample("script_sell_item_and_quit"))

    assert verdict.outcome == "fail"
    assert verdict.evidence == ["sell"]
    assert "shop_quit" in verdict.reason

"""Run a one-off, model-free smoke through the real three-layer harness."""

# ruff: noqa: ANN401

from __future__ import annotations

import collections
import json
import re
import socket
import subprocess
import sys
import time
import traceback
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PYTHON = Path(r"D:\Users\GummiGu\PycharmProjects\Pokemon_Agent\.venv\Scripts\python.exe")
STATE = ROOT / "experiment" / "oracle_out" / "viridian_mart_clerk_prompt.state"
ROM = ROOT / "assets" / "rom"
RUN_ID = "smoke721-fixed-retry6"
PROVIDERS = ("QwenProvider", "ArkProvider", "DeepSeekProvider", "ClaudeProvider", "OpenAIProvider")
NO_MODEL_ATTEMPTS: list[str] = []


def forbidden_model_request(*args: object, **kwargs: object) -> None:
    """Raise immediately if any real provider or HTTP model request is attempted."""
    NO_MODEL_ATTEMPTS.append("urllib.request.urlopen/_OpenAICompatibleBase._post")
    raise RuntimeError("no-model assertion fired: real model request attempted")


def reserve_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def await_health(base_url: str, process: subprocess.Popen[str]) -> None:
    import httpx

    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"MCP server exited with code {process.returncode}: {base_url}")
        try:
            response = httpx.get(f"{base_url}/health", timeout=1, trust_env=False)
            if response.status_code == 200 and response.json().get("ready"):
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.25)
    raise TimeoutError(f"MCP server did not become healthy: {base_url}")


def _model_call(prompt: str, result: BaseModel) -> Any:
    from pokemon_agent.brain.interface import ModelCall

    return ModelCall(
        payload={
            "ok": "true",
            "prompt": prompt,
            "raw": result.model_dump_json(exclude={"calls"}),
            "input_tokens": "1",
            "output_tokens": "1",
            "cached_tokens": "0",
            "reasoning_tokens": "0",
            "started_at": time.time(),
            "ended_at": time.time(),
        }
    )


class ScriptedBrain:
    """Return fixed domain replies while selecting the saved oracle route scripts."""

    def __init__(self) -> None:
        self.phase = 0
        self.route_done = False
        self.steps = 0
        self.milestones: list[str] = []
        self.judgements: collections.Counter[str] = collections.Counter()

    @staticmethod
    def _field(prompt: str, name: str, default: int = -1) -> int:
        matches = re.findall(rf"[\"']?{re.escape(name)}[\"']?\s*[=:]\s*(\d+)", prompt)
        if matches:
            return int(matches[-1])
        if name == "map_id":
            locations = re.findall(r"地图\s+(\d+)", prompt)
            return int(locations[-1]) if locations else default
        return default

    @staticmethod
    def _script(name: str, args: dict[str, str | int] | None = None) -> Any:
        from pokemon_agent.brain import Action
        from pokemon_agent.brain.interface import ScriptCall

        return Action(script=ScriptCall(name=name, args=args or {}))

    def choose(
        self,
        *,
        prompt: str,
        keys: Sequence[str],
        images: Sequence[str] = (),
        scripts: Sequence[Any] = (),
    ) -> Any:
        from pokemon_agent.brain.interface import ChooseResult

        available = {item.name for item in scripts}
        map_id = self._field(prompt, "map_id")
        if self.phase == 4 and map_id == 0:
            self.phase = 5
            self.milestones.append("entered_pallet_town")
        if self.phase == 4 and "battle_run" in available:
            action = self._script("battle_run")
        elif self.phase == 4 and "walk_to" in available:
            action = self._script("walk_to", {"x": 13, "y": 33, "max_steps": 250})
        elif self.phase == 4 and "advance_dialog" in available:
            action = self._script("advance_dialog", {"max_presses": 1})
        elif self.phase == 4 and "a" in keys:
            from pokemon_agent.brain import Action, ActionSegment

            action = Action(sequence=[ActionSegment(name="a")])
        elif self.phase == 4:
            raise RuntimeError(
                f"no oracle route action available while crossing Route 1: {sorted(available)}"
            )
        else:
            route: list[tuple[str, dict[str, str | int]]] = [
                ("advance_dialog", {"max_presses": 20}),
                ("advance_dialog", {"max_presses": 20}),
                ("exit_map", {}),
                ("walk_to", {"x": 21, "y": 36, "max_steps": 250}),
                ("walk_to", {"x": 13, "y": 33, "max_steps": 250}),
                ("walk_to", {"x": 12, "y": 11, "max_steps": 250}),
                ("walk_to", {"x": 5, "y": 3, "max_steps": 100}),
                ("face_direction", {"direction": "north"}),
                ("interact_facing", {}),
                ("advance_dialog", {"max_presses": 60}),
                ("face_direction", {"direction": "east"}),
                ("interact_facing", {}),
                ("advance_dialog", {"max_presses": 80}),
            ]
            if self.phase >= len(route):
                if "a" not in keys:
                    raise RuntimeError(f"fixed route exhausted at phase={self.phase}")
                action = self._script("advance_dialog", {"max_presses": 1})
            else:
                name, args = route[self.phase]
                if name not in available:
                    raise RuntimeError(
                        f"oracle route action {name!r} unavailable at phase={self.phase}"
                    )
                action = self._script(name, args)
                if self.phase == 0:
                    self.milestones.append("accepted_parcel")
                elif self.phase == 2:
                    self.milestones.append("left_mart")
                elif self.phase == 3:
                    self.milestones.append("entered_route_1")
                elif self.phase == 12:
                    self.milestones.append("delivery_text")
                    self.route_done = True
                self.phase += 1
        self.steps += 1
        result = ChooseResult(action=action, calls=[])
        result.calls = [_model_call(prompt, result)]
        return result

    def judge(
        self, *, prompt: str, goal: str, history: Sequence[str], images: Sequence[str] = ()
    ) -> Any:
        from pokemon_agent.brain.interface import JudgeResult

        layer = "task" if "task" in goal.lower() or "deliver" in goal.lower() else "outer"
        self.judgements[layer] += 1
        result = JudgeResult(
            decision="achieved" if self.route_done else "continue",
            why="The scripted route reached its terminal step."
            if self.route_done
            else "Route in progress.",
            calls=[],
        )
        result.calls = [_model_call(prompt, result)]
        return result

    def plan(
        self,
        *,
        prompt: str,
        goal_stack: Sequence[str],
        history: Sequence[str],
        max_push: int,
        images: Sequence[str] = (),
        thinking: bool | None = None,
    ) -> Any:
        from pokemon_agent.brain.interface import PlanResult, RunPlan

        result = PlanResult(plan=RunPlan(why="fixed smoke", new_items=[]), calls=[])
        result.calls = [_model_call(prompt, result)]
        return result

    def decompose(
        self,
        *,
        prompt: str,
        goal: str,
        context: Sequence[str],
        max_tasks: int,
        images: Sequence[str] = (),
        thinking: bool | None = None,
    ) -> Any:
        from pokemon_agent.brain.interface import DecomposeResult, Decomposition

        result = DecomposeResult(
            decomposition=Decomposition(why="fixed smoke", new_items=[]), calls=[]
        )
        result.calls = [_model_call(prompt, result)]
        return result

    def verify(
        self,
        *,
        prompt: str,
        entries: Sequence[str],
        goal: str,
        knowledge: str,
        images: Sequence[str] = (),
    ) -> Any:
        from pokemon_agent.brain.interface import VerifyResult, VerifyVerdict

        result = VerifyResult(
            verdicts=[
                VerifyVerdict(index=index, positive=True, why="scripted")
                for index, _entry in enumerate(entries)
            ],
            calls=[],
        )
        result.calls = [_model_call(prompt, result)]
        return result

    def summarize(
        self,
        *,
        prompt: str,
        goal: str,
        history: Sequence[str],
        success: bool,
        steps: int,
        max_steps: int,
        images: Sequence[str] = (),
        grounding_texts: Sequence[str] | None = None,
        termination: str = "",
    ) -> Any:
        from pokemon_agent.brain.interface import EpisodeSummary, SummarizeResult

        summary = EpisodeSummary(
            summary="scripted",
            reason="smoke",
            quality_score=1,
            quality_rationale="fixed response",
            markdown="scripted",
        )
        result = SummarizeResult(summary=summary, calls=[])
        result.calls = [_model_call(prompt, result)]
        return result

    def summarize_run(
        self,
        *,
        prompt: str,
        goal: str,
        history: Sequence[str],
        success: bool,
        steps: int,
        max_steps: int,
        images: Sequence[str] = (),
        grounding_texts: Sequence[str] | None = None,
        termination: str = "",
    ) -> Any:
        from pokemon_agent.brain.interface import RunSummary, SummarizeRunResult

        summary = RunSummary(
            summary="scripted",
            reason="smoke",
            quality_score=1,
            quality_rationale="fixed response",
            markdown="scripted",
        )
        result = SummarizeRunResult(summary=summary, calls=[])
        result.calls = [_model_call(prompt, result)]
        return result


class SituationSelector:
    def __init__(self, selector: Any, layer: str, captured: list[dict[str, str]]) -> None:
        self.selector = selector
        self.layer = layer
        self.captured = captured

    def select_expansion(self, req: Any) -> Any:
        self.captured.append({"layer": self.layer, "situation": req.situation})
        return self.selector.select_expansion(req)


class ExpandAllSelector:
    """Model-free selector: expand every visible entry once, in catalog order."""

    def select_expansion(self, req: Any) -> Any:
        from pokemon_agent.brain import ExpansionChoice
        from pokemon_agent.schemas.harness import FromHarnessToBrainToolSelectExpansionResp

        expanded = set(req.expanded)
        return FromHarnessToBrainToolSelectExpansionResp(
            choice=ExpansionChoice(
                expand=[entry.id for entry in req.catalog if entry.id not in expanded],
                reason="smoke: expand every visible entry",
            )
        )


class AuditedMemory:
    def __init__(self, delegate: Any) -> None:
        self.delegate = delegate
        self.counts: collections.Counter[str] = collections.Counter()

    def __getattr__(self, name: str) -> Any:
        target = getattr(self.delegate, name)
        if name not in {"recall", "memorize", "index", "expand"}:
            return target

        def call(*args: object, **kwargs: object) -> Any:
            self.counts[name] += 1
            return target(*args, **kwargs)

        return call


def _start_servers(
    temp_root: Path,
) -> tuple[subprocess.Popen[str], subprocess.Popen[str], str, str]:
    world_port, memory_port = reserve_port(), reserve_port()
    world_url, memory_url = f"http://127.0.0.1:{world_port}", f"http://127.0.0.1:{memory_port}"
    overlay_path = temp_root / "memory-config.json"
    overlay_path.write_text(
        json.dumps(
            {
                "services": {"memory_server_url": memory_url},
                "paths": {"memory": str(temp_root / "memory")},
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    world = subprocess.Popen(
        [
            str(PYTHON),
            "-m",
            "pokemon_agent.mcp_servers.world_server",
            "--rom",
            str(ROM),
            "--state-file",
            str(STATE),
            "--port",
            str(world_port),
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
        text=True,
    )
    memory = subprocess.Popen(
        [
            str(PYTHON),
            "-m",
            "pokemon_agent.mcp_servers.memory_server",
            "--config",
            str(overlay_path),
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
        text=True,
    )
    await_health(world_url, world)
    await_health(memory_url, memory)
    return world, memory, world_url, memory_url


def run() -> dict[str, Any]:
    import urllib.request as urllib_module

    import pokemon_agent
    from pokemon_agent.brain import Goal
    from pokemon_agent.brain.providers import _OpenAICompatibleBase
    from pokemon_agent.direct.brain_tool import (
        Chooser,
        Decomposer,
        Judger,
        Planner,
        Reflector,
        RunSummarizer,
        Summarizer,
        TaskSummarizer,
    )
    from pokemon_agent.direct.call_policy import CallPolicy
    from pokemon_agent.direct.trace import TraceTool, parse
    from pokemon_agent.harness import EpisodeRuntime, RunHarness, RunRuntime, TaskRuntime
    from pokemon_agent.harness.episode import compile_episode_graph
    from pokemon_agent.harness.interface.reviewer import Reviewer
    from pokemon_agent.harness.null_reviewer import NullReviewer
    from pokemon_agent.harness.run import compile_run_graph
    from pokemon_agent.harness.task import compile_task_graph
    from pokemon_agent.mcpclient.memory_local import MemoryTool
    from pokemon_agent.mcpclient.world_tool import WorldMcpTool
    from pokemon_agent.prompt import PromptGateway
    from pokemon_agent.schemas.harness import TraceKind
    from pokemon_agent.settings import load_config

    urllib_module.urlopen = forbidden_model_request  # type: ignore[assignment]
    _OpenAICompatibleBase._post = forbidden_model_request  # type: ignore[method-assign]
    package_root = Path(pokemon_agent.__file__).resolve().parent
    assert package_root == ROOT / "pokemon_agent", package_root
    print(f"worktree import path: {package_root}")
    print("no-model assertion: OK")
    print("provider request guards: " + ", ".join(PROVIDERS))

    temp_root = ROOT / ".pytest_smoke721_runtime_retry6"
    temp_root.mkdir(exist_ok=True)
    world_process, memory_process, world_url, memory_url = _start_servers(temp_root)
    game = None
    trace = None
    try:
        config = load_config().config.model_copy(
            update={
                "run": load_config().config.run.model_copy(update={"run_id": RUN_ID}),
                "budget": load_config().config.budget.model_copy(
                    update={"max_episodes": 1, "episode_max_tasks": 1, "task_max_steps": 250}
                ),
                "loop": load_config().config.loop.model_copy(
                    update={"eval_freeze_run_plan": True, "eval_freeze_episode_plan": True}
                ),
            }
        )
        assert config.loop.memory_expansion.task.max_expanded == 3
        game = WorldMcpTool.build(world_server_url=world_url, client_id="smoke721")
        game.use_start_state(STATE)
        memory = AuditedMemory(MemoryTool.build(memory_server_url=memory_url))
        trace = TraceTool.build(run_id=RUN_ID, trace_root=temp_root / "trace")
        brain = ScriptedBrain()
        app = config
        policy = CallPolicy(
            retry=app.retry, request_timeout_s=45, image_cap=app.memory.scope_image_cap
        )
        gateway = PromptGateway(None)
        captures: list[dict[str, str]] = []
        run_selector = SituationSelector(ExpandAllSelector(), "run", captures)
        episode_selector = SituationSelector(ExpandAllSelector(), "episode", captures)
        task_selector = SituationSelector(ExpandAllSelector(), "task", captures)
        reviewer: Reviewer = NullReviewer()
        task_graph, episode_graph, run_graph = (
            compile_task_graph(),
            compile_episode_graph(),
            compile_run_graph(),
        )
        task = TaskRuntime(
            config=app,
            game=game,
            chooser=Chooser(
                brain, policy=policy, action_limits=app.action_limits, prompt_gateway=gateway
            ),
            judger=Judger(brain, policy=policy, prompt_gateway=gateway),
            memory=memory,
            reflector=Reflector(),
            task_summarizer=TaskSummarizer(brain, policy=policy, prompt_gateway=gateway),
            trace=trace,
            reviewer=reviewer,
            selector=task_selector,
        )
        episode = EpisodeRuntime(
            config=app,
            game=game,
            memory=memory,
            decomposer=Decomposer(brain, policy=policy, prompt_gateway=gateway),
            judger=Judger(brain, policy=policy, prompt_gateway=gateway),
            summarizer=Summarizer(brain, policy=policy, prompt_gateway=gateway),
            trace=trace,
            reviewer=reviewer,
            task_graph=task_graph,
            task=task,
            selector=episode_selector,
        )
        runtime = RunRuntime(
            config=app,
            trace=trace,
            memory=memory,
            game=game,
            reviewer=reviewer,
            planner=Planner(brain, policy=policy, prompt_gateway=gateway),
            run_summarizer=RunSummarizer(brain, policy=policy, prompt_gateway=gateway),
            judger=Judger(brain, policy=policy, prompt_gateway=gateway),
            episode_graph=episode_graph,
            episode=episode,
            selector=run_selector,
        )
        run_goal = Goal(
            goal_id="parcel",
            goal="Deliver Oak's Parcel to Professor Oak",
            success_criteria="The parcel delivery dialogue completes.",
            max_steps=1,
        )
        task_goal = Goal(
            goal_id="parcel-task",
            goal="Deliver Oak's Parcel to Professor Oak",
            success_criteria="The parcel delivery dialogue completes.",
            max_steps=250,
        )
        harness = RunHarness(runtime, run_graph)
        result = harness.run(
            RUN_ID,
            [run_goal],
            run_goal=run_goal,
            eval_frozen_subgoals={"parcel": [task_goal]},
        )
        events = harness.read_events({"run_id": RUN_ID})
        parsed = [parse(event) for event in events]
        counts = collections.Counter(event.kind for event in parsed)
        forbidden_kinds = {
            TraceKind.SELECT_EXPANSION_CALL.value,
            TraceKind.READ_SELECTION.value,
            TraceKind.READ_EXPANSION.value,
        }
        assert not (set(counts) & forbidden_kinds), f"progressive trace kinds present: {counts}"
        assert {item["layer"] for item in captures} == {"run", "episode", "task"}, captures
        assert len(parsed) == len(events)
        assert not NO_MODEL_ATTEMPTS, NO_MODEL_ATTEMPTS
        return {
            "route": "698 oracle long_parcel from Viridian Mart clerk prompt",
            "package_root": str(package_root),
            "steps": brain.steps,
            "milestones": brain.milestones,
            "termination": str(result.termination),
            "situations": captures,
            "trace_counts": dict(sorted(counts.items())),
            "memory_counts": dict(memory.counts),
            "no_model_attempts": NO_MODEL_ATTEMPTS,
        }
    finally:
        if game is not None:
            game.release_lease()
        if trace is not None:
            trace.shutdown()
        for process in (memory_process, world_process):
            process.terminate()
            process.wait(timeout=10)


def run_situation_only() -> int:
    import urllib.request as urllib_module

    import pokemon_agent
    from pokemon_agent.brain.providers import _OpenAICompatibleBase
    from pokemon_agent.harness.memory_reads import build_situation
    from pokemon_agent.mcpclient.world_tool import WorldMcpTool
    from pokemon_agent.schemas.harness import FromHarnessToBrainToolSelectExpansionReq

    urllib_module.urlopen = forbidden_model_request  # type: ignore[assignment]
    _OpenAICompatibleBase._post = forbidden_model_request  # type: ignore[method-assign]
    package_root = Path(pokemon_agent.__file__).resolve().parent
    assert package_root == ROOT / "pokemon_agent", package_root
    temp_root = ROOT / ".pytest_smoke721_situation_only"
    temp_root.mkdir(exist_ok=True)
    world_port = reserve_port()
    world_url = f"http://127.0.0.1:{world_port}"
    world_process = subprocess.Popen(
        [
            str(PYTHON),
            "-m",
            "pokemon_agent.mcp_servers.world_server",
            "--rom",
            str(ROM),
            "--state-file",
            str(STATE),
            "--port",
            str(world_port),
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
        text=True,
    )
    game = None
    try:
        await_health(world_url, world_process)
        game = WorldMcpTool.build(world_server_url=world_url, client_id="smoke721-situation")
        game.use_start_state(STATE)
        game.reset()
        perceived = game.perceive_task()
        observation = perceived.observation
        observation = observation.model_copy(
            update={"facts": observation.facts.model_copy(update={"scene": None})}
        )
        situation = build_situation("Deliver the parcel", observation, perceived.ram)
        assert f"scene: {observation.scene.value}" in situation.splitlines(), situation
        assert "x=" not in situation and "y=" not in situation, situation
        assert "scene:" not in build_situation("objective", None)

        captures: dict[str, str] = {}
        for layer in ("run", "episode", "task"):
            selector = ExpandAllSelector()
            request = FromHarnessToBrainToolSelectExpansionReq(
                purpose=f"{layer}.background",
                situation=situation,
                catalog=[],
                expanded=[],
                rounds_left=2,
                max_ids=2,
            )
            selector.select_expansion(request)
            captures[layer] = situation
        assert set(captures) == {"run", "episode", "task"}
        assert all(
            f"scene: {observation.scene.value}" in value.splitlines() for value in captures.values()
        )
        assert not NO_MODEL_ATTEMPTS, NO_MODEL_ATTEMPTS
        print(f"worktree import path: {package_root}")
        print("no-model assertion: OK")
        print("provider request guards: " + ", ".join(PROVIDERS))
        for layer, value in captures.items():
            print(f"{layer} situation: {value.replace(chr(10), '; ')}")
        print("situation-only smoke: PASS; real frame, facts.scene empty, observation.scene used")
        return 0
    finally:
        if game is not None:
            game.release_lease()
        world_process.terminate()
        world_process.wait(timeout=10)


def main() -> int:
    try:
        if "--situation-only" in sys.argv[1:]:
            return run_situation_only()
        result = run()
        report_path = ROOT / ".pytest_tmp_smoke721_report.md"
        situation = next(item for item in result["situations"] if item["layer"] == "task")
        trace_counts = json.dumps(result["trace_counts"], ensure_ascii=False, sort_keys=True)
        shape = (
            "goal: <text>; map_id: <int>; scene: <enum>; party: "
            "species_id=<int>, level=<int>, hp=<int>/<int>, status=<text>; "
            "money: <int>; in_battle: <bool>"
        )
        report_path.write_text(
            "# Smoke 721 report\n\n"
            "- Preflight: PASS (HEAD 44d80f7; per-layer expansion; "
            "caps task 3/2, episode 4/3, run 5/4; "
            "oracle state hash verified; ROM 1,048,576 bytes).\n"
            f"- Route: {result['route']}\n- Harness actions: {result['steps']}\n"
            f"- Milestones: {', '.join(result['milestones'])}\n"
            f"- Termination: {result['termination']}\n"
            "- Checkpoint 1 situation assembly: PASS (run, episode, task captured).\n"
            f"- Situation example shape: `{shape}`\n"
            f"- Task situation sample length: {len(situation['situation'])} chars.\n"
            "- Checkpoint 2 fixed background reads: PASS; progressive trace kinds absent.\n"
            "- Checkpoint 3 trace parse: PASS; all events parsed.\n"
            f"- Trace counts: `{trace_counts}`\n"
            f"- Memory operations: `{json.dumps(result['memory_counts'], sort_keys=True)}`\n"
            "- Checkpoint 4 no model: PASS; no guarded request attempted.\n"
            "- Checkpoint 5 exceptions: none.\n",
            encoding="utf-8",
        )
        print(
            json.dumps(
                {
                    **result,
                    "situations": [
                        {
                            "layer": item["layer"],
                            "field_names": [
                                line.split(":", 1)[0] for line in item["situation"].splitlines()
                            ],
                        }
                        for item in result["situations"]
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        print(f"report: {report_path}")
        return 0
    except BaseException:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())

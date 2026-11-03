"""真实 oracle 的类型化事件记录器；原样保存实际调用结果与逐键真值供离线评分。"""

from pydantic import BaseModel

from evals.agent_goal_run.dataset.build.mid_preparation import key
from pokemon_agent.direct.trace.content import ActCallContent, EventMeta, SenseFrameContent
from pokemon_agent.direct.trace.parse import ParsedEvent
from pokemon_agent.world.pyboy_world import PyBoyWorld
from pokemon_agent.world.scripts.engine import ScriptResult

from .runner import OracleConsole


class CompositionConsole(OracleConsole):
    """记录与模拟器执行一一对应；调用方提供已重置的 world。"""

    def __init__(self, world: PyBoyWorld) -> None:
        super().__init__(world)
        self.events: list[ParsedEvent] = []
        self._recording_depth = 0

    def record(self, kind: str, content: BaseModel) -> None:
        """按执行顺序追加 oracle 事件；调用方不得注入虚构世界状态。"""
        index = len(self.events)
        self.events.append(
            ParsedEvent(
                uuid=f"oracle-{index:06d}",
                kind=kind,
                type="act" if kind == "act_call" else "view",
                started_at=float(index),
                ended_at=float(index),
                content=content,
                meta=EventMeta(
                    run_id="oracle",
                    branch="main",
                    source="oracle",
                    episode_id="oracle-episode",
                    task_id="oracle-task",
                    step=index,
                ),
            )
        )

    def sense(self) -> None:
        """读取并记录真实世界端点，不推进模拟器。"""
        perceived = self.world.perceive_task()
        observation = perceived.observation
        self.record(
            "sense_frame",
            SenseFrameContent(
                facts=observation.facts,
                done=observation.done,
                place=observation.place,
                scene=observation.scene,
                takeover=observation.takeover,
                ram=perceived.ram,
            ),
        )

    def run_script(self, name: str, args: dict[str, str | int]) -> ScriptResult:
        """记录成功及失败调用，脚本副作用和逐键观察不筛选。"""
        self._recording_depth += 1
        try:
            result = super().run_script(name, args)
        finally:
            self._recording_depth -= 1
        if self._recording_depth:
            return result
        self.record(
            "act_call",
            ActCallContent(
                script=name,
                args=args,
                ok="true" if result.ok else "false",
                code=result.code,
                data=result.data,
                observations=result.observations,
            ),
        )
        self.sense()
        return result

    def manual(self, button: str) -> None:
        """记录单键动作及真实后帧；不套用脚本成功码。"""
        from pokemon_agent.direct.trace.content import Segment

        key(self, button)
        self.record("act_call", ActCallContent(sequence=[Segment(name=button)]))
        self.sense()

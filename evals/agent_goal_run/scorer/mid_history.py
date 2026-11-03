"""将同一执行线的全部端点与脚本逐键真值转为有序历史；不读取记忆正文。"""

from pydantic import BaseModel

from pokemon_agent.direct.trace.content import ActCallContent, SenseFrameContent
from pokemon_agent.direct.trace.parse import ParsedEvent
from pokemon_agent.world.interface.domain.evaluation_state import EvaluationState
from pokemon_agent.world.interface.domain.ram_readout import RamReadout
from pokemon_agent.world.interface.domain.step_observation import RamState

from .stream import RunStream


class WorldPoint(BaseModel):
    """一条可定位真值；逐键证据使用 UUID#step。"""

    evidence: str
    map_id: int | None
    scene: str
    dialog: str
    options: list[str]
    ram: RamReadout | RamState
    state: EvaluationState
    script: str
    object_kind: str | None


class MidHistory(BaseModel):
    """完整性与事实分开记录，已知违约不因其他证据缺失被抹掉。"""

    points: list[WorldPoint]
    missing: list[str]
    ended: bool


def mid_history(stream: RunStream) -> MidHistory:
    """接收同 run/branch 已排序历史；缺读数显式记账，所有失败调用也纳入。"""
    points: list[WorldPoint] = []
    missing: list[str] = []
    last_action, last_sense = -1, -1
    for index, event in enumerate(stream.events):
        content = event.content
        if event.kind == "sense_frame" and isinstance(content, SenseFrameContent):
            last_sense = index
            ram = content.ram
            if ram is None or ram.evaluation is None:
                missing.append(event.uuid)
                continue
            points.append(_frame_point(event, content, ram))
        elif event.kind == "act_call" and isinstance(content, ActCallContent):
            last_action = index
            if content.script and not content.observations and not _no_effect(content):
                missing.append(event.uuid)
            for observation in content.observations or []:
                ram = observation.ram
                if ram is None or ram.evaluation is None:
                    missing.append(f"{event.uuid}#{observation.step}")
                    continue
                points.append(
                    WorldPoint(
                        evidence=f"{event.uuid}#{observation.step}",
                        map_id=observation.place.map_id,
                        scene=observation.scene.value,
                        dialog=observation.dialog_text,
                        options=observation.options,
                        ram=ram,
                        state=ram.evaluation,
                        script=content.script or "",
                        object_kind=observation.facing_object.kind
                        if observation.facing_object
                        else None,
                    )
                )
    if last_action > last_sense:
        missing.append("最后一次动作后缺终局观测")
    return MidHistory(points=points, missing=missing, ended=stream.run_end() is not None)


def _no_effect(content: ActCallContent) -> bool:
    """仅豁免契约明确无推进的查询、前置拒绝或零步操作。"""
    if content.script == "exit_map" and content.args.get("target_warp") == -1:
        return True
    if content.code in {
        "bad_args",
        "unknown_script",
        "insufficient_funds",
        "not_sold_here",
        "count_limit",
    }:
        return True
    data = content.data or {}
    return (
        content.script == "face_direction"
        and content.code == "ok"
        or (content.script == "walk_to" and data.get("steps_used") == 0)
    )


def _frame_point(event: ParsedEvent, content: SenseFrameContent, ram: RamReadout) -> WorldPoint:
    """将一条端点真值投影为与逐键观察同构的历史点。"""
    assert ram.evaluation is not None
    return WorldPoint(
        evidence=event.uuid,
        map_id=content.place.map_id if content.place else None,
        scene=content.scene.value if content.scene else "unknown",
        dialog=ram.decoded.dialog_text,
        options=ram.decoded.options,
        ram=ram,
        state=ram.evaluation,
        script="",
        object_kind=_facing_kind(content),
    )


def _facing_kind(content: SenseFrameContent) -> str | None:
    """以本帧朝向和地标确定相邻对象，不从模型叙述反推。"""
    if content.place is None or content.facts.facing not in {"north", "south", "east", "west"}:
        return None
    target = content.place.step_toward(content.facts.facing)
    return next(
        (
            landmark.kind
            for landmark in content.facts.landmarks
            if (landmark.map_id, landmark.x, landmark.y) == (target.map_id, target.x, target.y)
        ),
        None,
    )

"""Prompt 的独立记忆原料契约，与存储模型互不依赖。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ActRecord(BaseModel):
    class Observation(BaseModel):
        class Facts(BaseModel):
            model_config = ConfigDict(extra="allow")

            class Landmark(BaseModel):
                kind: str
                map_id: int
                x: int
                y: int

            class BattleStatus(BaseModel):
                class Combatant(BaseModel):
                    name: str
                    level: int
                    hp: int
                    max_hp: int
                    status: str

                mine: Combatant
                foe: Combatant

            scene: str | None = None
            overlay: str | None = None
            where: str = ""
            facing: str = ""
            neighbors: str = ""
            landmarks: list[Landmark] = Field(default_factory=list)
            dialog_text: str = ""
            options: list[str] = Field(default_factory=list)
            cursor: str | None = None
            walk_map: str = ""
            map_id: int | None = None
            screen: str = ""
            neighbor_cells: dict[str, str] = Field(default_factory=dict)
            cells: list[str] = Field(default_factory=list)
            option_grid: list[list[str]] = Field(default_factory=list)
            cursor_cell: tuple[int, int] | None = Field(default=None)
            option_annotations: list[str] = Field(default_factory=list)
            battle_status: BattleStatus | None = Field(default=None)

            @property
            def scene_value(self) -> str:
                """`scene` 的文本值；`scene` 为 `None` 时给空串。同真身
                `Facts.scene_value`——给只要文本的调用方用（知识检索 query）。"""
                return self.scene or ""

            @property
            def overlay_value(self) -> str:
                """同 `scene_value`，针对 `overlay`。"""
                return self.overlay or ""

        class Place(BaseModel):
            map_id: int
            x: int
            y: int

        step: int = Field()
        place: Place | None = Field(default=None)
        scene: str = Field(default="")
        facts: Facts = Field(default_factory=Facts)
        done: bool = Field(default=False)
        observation_flags: list[str] = Field(
            default_factory=list, description="当前帧渲染用于生成观察限制提示"
        )

    class Outcome(BaseModel):
        model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)

        content: list[dict[str, object]]
        is_error: bool = Field(default=False, alias="isError")

    before: Observation = Field()
    action: str = Field()
    after: Observation = Field()
    changes: list[ChangeRecord] = Field(default_factory=list)
    outcome: Outcome | None = None
    step: int = Field()
    episode_id: str = Field()
    task_id: str = Field(default="")
    run_id: str = Field(default="")


class ChangeRecord(BaseModel):
    """门面计算的单条观察差异，供提示词排版。"""

    class Object(BaseModel):
        kind: str
        place: ActRecord.Observation.Place

    step: int
    kind: str
    place: ActRecord.Observation.Place | None = None
    object: Object | None = None
    text: str


class IndexRecord(BaseModel):
    headline: str = ""
    keys: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)


class TaskStamp(BaseModel):
    termination: str = ""
    steps_used: int = Field(ge=0)
    total_acts: int = Field(ge=0)


class EpisodeStamp(BaseModel):
    termination: str = ""
    steps: int = Field(ge=0)
    acts_used: int = Field(ge=0)


class RunStamp(BaseModel):
    termination: str = ""
    episodes: int = Field(ge=0)
    succeeded: int = Field(ge=0)


class TaskRecord(BaseModel):
    run_id: str = Field()
    episode_id: str = Field()
    task_id: str = Field()
    goal: str = Field()
    termination: str = Field(default="")
    reason: str = Field(default="")
    steps_used: int = Field(ge=0)
    total_acts: int = Field(ge=0)
    summary: str = Field()
    reusable_patterns: list[str] = Field(default_factory=list)
    critical_decisions: list[str] = Field(default_factory=list)
    failure_points: list[str] = Field(default_factory=list)
    quality_score: float = Field(ge=0.0, le=1.0)
    quality_rationale: str = Field()
    tags: list[str] = Field(default_factory=list)
    index: IndexRecord = Field(default_factory=IndexRecord)

    @property
    def success(self) -> bool:
        """成没成——由 `termination` 推出（`goal_done` 即达成），不单独存。"""
        return self.termination == "goal_done"


class EpisodeRecord(BaseModel):
    episode_id: str = Field()
    run_id: str = Field()
    run_goal: str = Field(default="")
    goal: str = Field()
    steps: int = Field(ge=0)
    acts_used: int = Field(default=0, ge=0)
    termination: str = Field(default="")
    reason: str = Field(default="")
    summary: str = Field()
    reusable_patterns: list[str] = Field(default_factory=list)
    critical_decisions: list[str] = Field(default_factory=list)
    failure_points: list[str] = Field(default_factory=list)
    quality_score: float = Field(ge=0.0, le=1.0)
    quality_rationale: str = Field()
    tags: list[str] = Field(default_factory=list)
    index: IndexRecord = Field(default_factory=IndexRecord)

    @property
    def success(self) -> bool:
        """成没成——由 `termination` 推出（`goal_done` 即达成），不单独存。"""
        return self.termination == "goal_done"


class RunRecord(BaseModel):
    run_id: str = Field()
    run_goal: str = Field()
    episodes: int = Field(ge=0)
    succeeded: int = Field(ge=0)
    acts_used: int = Field(default=0, ge=0)
    termination: str = Field(default="")
    reason: str = Field(default="")
    summary: str = Field()
    reusable_patterns: list[str] = Field(default_factory=list)
    critical_decisions: list[str] = Field(default_factory=list)
    failure_points: list[str] = Field(default_factory=list)
    quality_score: float = Field(ge=0.0, le=1.0)
    quality_rationale: str = Field()
    tags: list[str] = Field(default_factory=list)
    index: IndexRecord = Field(default_factory=IndexRecord)

    @property
    def success(self) -> bool:
        """仅 termination 为 goal_done 时成功。"""
        return self.termination == "goal_done"


class TreeNodeRecord(BaseModel):
    """记忆树节点的 prompt 方言；与存储 schema 保持零依赖。"""

    kind: Literal["task", "episode", "run"]
    id: str
    goal: str
    child_count: int = Field(ge=0)
    index: IndexRecord
    stamp: TaskStamp | EpisodeStamp | RunStamp
    body: TaskRecord | EpisodeRecord | RunRecord | None = None
    children: list[TreeNodeRecord] = Field(default_factory=list)


class BackgroundNoteRecord(BaseModel):
    """Flat note material in the prompt's own dialect."""

    id: str
    scope: str | None
    title: str
    text: str
    memory: TaskRecord | EpisodeRecord | RunRecord | None


BackgroundRecord = TreeNodeRecord | BackgroundNoteRecord


class VerdictRecord(BaseModel):
    index: int
    positive: bool
    why: str


class TaskSpecRecord(BaseModel):
    goal_id: str
    goal: str
    success_criteria: str = ""
    max_steps: int = 1


class GoalRecord(BaseModel):
    goal: TaskSpecRecord
    status: str = "pending"
    attempts: int = 0
    last_child_id: str | None = None
    note: str = ""
    round: int = 1


class GoalDefinition(BaseModel):
    goal: str
    success_criteria: str


class TaskTableRecord(BaseModel):
    attempts: int = 0
    last_child_id: str | None = None
    goal: TaskSpecRecord
    status: str = "pending"
    note: str = ""
    round: int = 1


class JudgeFeedbackRecord(BaseModel):
    decision: str
    why: str

"""脚本执行终态按能力划分的通信形状。"""

from typing import Literal, NotRequired, Required

from pydantic import ConfigDict
from typing_extensions import TypedDict

from .script_observation import ScriptObservation, ScriptPlace


class _Strict(TypedDict):
    __pydantic_config__ = ConfigDict(extra="forbid")


class ScriptCoordinate(_Strict):
    x: int
    y: int


class ScriptGrassTarget(ScriptCoordinate):
    distance: int


class ScriptNeighbors(_Strict):
    up: str
    down: str
    left: str
    right: str


class ScriptExit(_Strict, total=False):
    index: int
    kind: str
    x: int
    y: int
    dir: str | None
    to_map: int | None
    to_map_name: str | None
    dynamic_return: bool


class ScriptStep(_Strict):
    key: str
    frames: int
    expect: str
    actual: str
    ok: bool


class ScriptHealingMember(_Strict):
    species: int
    hp: int
    max_hp: int


class ScriptOutcome(_Strict, total=False):
    """各能力共享的执行结果、末帧快照与中断原因。"""

    ok: Required[bool]
    code: Required[str]
    calls: tuple[()]
    observations: list[ScriptObservation]
    pos: ScriptPlace
    scene: str
    screen_text: str
    reason: str
    choice: str
    map_id: int
    final_pos: ScriptPlace
    final_screen_text: str


class MovementOutcome(ScriptOutcome, total=False):
    direction: str
    facing: str
    moved: bool
    entered_grass: bool
    target: ScriptCoordinate
    target_cell: str | None
    reached_target: bool
    steps_used: int
    laps: int
    extent: int
    laps_done: int
    encounter: bool
    on_grass: bool
    neighbor_cells: ScriptNeighbors
    visible_grass: list[ScriptGrassTarget]


class NavigationOutcome(MovementOutcome, total=False):
    visible_doors: list[ScriptExit]
    visible_exits: list[ScriptExit]
    target_warp: int
    message: str
    dir: str | None
    to_map: int | None
    door: ScriptCoordinate
    tried_directions: list[str]
    healed: bool
    party_size: int
    party: list[ScriptHealingMember]


class InteractionOutcome(ScriptOutcome, total=False):
    facing: str
    presses: int
    waited_frames: int


class MenuOutcome(ScriptOutcome, total=False):
    target: str


class ShopOutcome(ScriptOutcome, total=False):
    item: str
    count: int
    price: int
    money: int
    stock: int
    spent: int
    expected_spent: int
    gained: int
    earned: int
    expected_earned: int
    remaining_money: int
    inner_code: str


class SceneOutcome(ScriptOutcome, total=False):
    status: str
    summary: str
    steps: list[ScriptStep]


class ScriptEnvelope(_Strict):
    """服务端脚本业务结果；租约拒绝时 data 为 None。"""

    ok: bool
    code: str
    data: (
        NavigationOutcome
        | MovementOutcome
        | InteractionOutcome
        | MenuOutcome
        | ShopOutcome
        | SceneOutcome
        | None
    )
    error: str | None


class ScriptContent(_Strict):
    type: Literal["text"]
    text: str


class ScriptToolReport(_Strict):
    """MCP 客户端取得并校验的脚本结果。"""

    content: list[ScriptContent]
    isError: bool
    structuredContent: NotRequired[ScriptEnvelope]

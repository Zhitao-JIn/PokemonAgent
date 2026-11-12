"""脚本执行过程中逐键观测的通信形状。"""

from typing import NotRequired

from pydantic import ConfigDict
from typing_extensions import TypedDict


class _Strict(TypedDict):
    __pydantic_config__ = ConfigDict(extra="forbid")


class ScriptPlace(_Strict):
    """一次脚本观测中的地图位置。"""

    map_id: int
    map_name: NotRequired[str]
    x: int
    y: int


class ScriptBagItem(_Strict):
    item_id: int
    quantity: int


class ScriptPartyMember(_Strict):
    species: int
    level: int
    hp: int
    max_hp: int
    status: str


class ScriptMemberEvidence(_Strict):
    identity: str
    species: int
    nickname: str
    level: int
    hp: int
    status: str
    moves: list[int]
    experience: int
    signature: str


class ScriptEvaluation(_Strict):
    party: list[ScriptMemberEvidence]
    box_number: int
    box: list[ScriptMemberEvidence]
    pc_items: dict[int, int]
    active_index: int
    enemy_signature: str
    battle_kind: int
    pending_move: int
    learning_index: int


class ScriptRam(_Strict):
    in_battle: bool
    evaluation: ScriptEvaluation | None
    money: int
    bag: list[ScriptBagItem]
    party: list[ScriptPartyMember]


class ScriptFacingObject(_Strict):
    kind: str
    place: ScriptPlace


class ScriptCombatant(_Strict):
    name: str
    level: int
    hp: int
    max_hp: int
    status: str


class ScriptBattle(_Strict):
    mine: ScriptCombatant
    foe: ScriptCombatant


class ScriptObservation(_Strict):
    """世界脚本执行后返回的一次逐键观测。"""

    step: int
    place: ScriptPlace
    facing: str
    scene: str
    overlay: str
    dialog_text: NotRequired[str]
    options: NotRequired[list[str]]
    cursor: NotRequired[str]
    screen: NotRequired[str]
    ram: NotRequired[ScriptRam | None]
    facing_object: NotRequired[ScriptFacingObject | None]
    battle_status: NotRequired[ScriptBattle | None]
    settled: NotRequired[bool]

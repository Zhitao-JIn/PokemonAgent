"""world server 原子层与租约：8 条 tool 的形状、单实例租约、health。

**不起真模拟器**（.venv 无 pyboy，且真机起跑交回用户本机）：`_FakeWorld` 实现
`WorldPort` 的那几个方法，只验 server 这一层的直译与闸门——"按下去世界里
發生什么"是真机冒烟的事，不进 pytest。
"""

from __future__ import annotations

import base64
import json
from typing import Any

import pytest
from starlette.testclient import TestClient

from pokemon_agent.mcp_servers import world_server
from pokemon_agent.world import (
    ActionSpace,
    FrameObservation,
    PlaceInWorld,
    ScreenText,
    StepOutcome,
    TaskScene,
)
from pokemon_agent.world.action_space import compute_action_space

ALL_BUTTONS = ["a", "b", "up", "down", "left", "right", "start", "select"]


class _FakeWorld:
    """`WorldPort` 的最小实现：只记下被调用过什么，位置按脚本走。"""

    def __init__(self, *, moves: bool = True, disabled: set[str] | None = None) -> None:
        self.reset_calls: list[dict[str, Any]] = []
        self.steps: list[tuple[str, bool]] = []
        self.loaded: list[bytes] = []
        self._pos = (12, 13, 8)
        self._moves = moves
        self.disabled = disabled or set()

    # ---- WorldPort ----

    def reset(self, **kwargs: Any) -> None:
        self.reset_calls.append(kwargs)

    def all_actions(self) -> list[str]:
        return list(ALL_BUTTONS)

    def get_action_space(self) -> ActionSpace:
        observation = self.perceive_task().observation
        space = compute_action_space(observation, list(ALL_BUTTONS))
        return space.model_copy(
            update={
                "mask": {
                    name: enabled and name not in self.disabled
                    for name, enabled in space.mask.items()
                }
            }
        )

    def perceive_task(self) -> Any:
        observation = FrameObservation(
            facts={"overlay": "none"},
            step=0,
            scene=TaskScene.WALK,
            place=PlaceInWorld(map_id=self._pos[0], x=self._pos[1], y=self._pos[2]),
        )
        return type(
            "TaskPerceived", (), {"observation": observation, "frame_png": "", "ram": None}
        )()

    def step(self, key: str, *, settle: bool = True) -> StepOutcome:
        self.steps.append((key, settle))
        if self._moves:
            self._pos = (self._pos[0], self._pos[1] + 1, self._pos[2])
        return StepOutcome(settled=True if settle else None, waited_frames=12 if settle else 0)

    def read_wram(self) -> bytes:
        return bytes(range(256)) * 32

    def load_state(self, data: bytes) -> None:
        self.loaded.append(data)


class _FakeWorldConsole:
    """step tool 用合成 WorldConsole，记录逐键等待且不启动模拟器。"""

    def __init__(self, world: _FakeWorld) -> None:
        self.step_observations = []
        self.script_depth = 0
        from _doubles.world_console import FakeMemory

        self.world = world
        self.memory = FakeMemory()
        self.rom = b""
        self.ticks: list[int] = []

    def press(self, key: str) -> None:
        self.world.steps.append((key, True))
        if self.world._moves:
            self.world._pos = (self.world._pos[0], self.world._pos[1] + 1, self.world._pos[2])

    def tick(self, frames: int) -> None:
        self.ticks.append(frames)

    def read(self) -> ScreenText:
        return ScreenText()

    def pos(self) -> PlaceInWorld:
        return PlaceInWorld(map_id=self.world._pos[0], x=self.world._pos[1], y=self.world._pos[2])

    def scene(self) -> str:
        return "walk"

    def facing(self) -> str:
        return ""


@pytest.fixture(autouse=True)
def fake_console_factory():  # noqa: ANN201
    """step tool 默认使用与 fake world 配对的无模拟器 console。"""
    world_server.set_console_factory(lambda: _FakeWorldConsole(world_server._w()))
    yield
    world_server.set_console_factory(None)


@pytest.fixture()
def server():  # noqa: ANN201
    """每个用例一个干净的世界与租约。"""
    world = _FakeWorld()
    world_server.start(world, rom="fake.rom")
    world_server._lease_owner = None
    yield world
    world_server._lease_owner = None


# ---- 一、直译形状 ----


def test_step_reports_settled_and_moved(server: _FakeWorld) -> None:
    """`step` 按单键交给 world，`moved` 由位置变化机械判定。"""
    body = world_server.step(key="up", settle=True, enforce_mask=True, client_id="c1")

    assert body["ok"] is True
    assert server.steps == [("up", True)]
    assert body["data"] == {"moved": True, "settled": True}


def test_step_preserves_settle_false_and_returns_null_settled() -> None:
    world = _FakeWorld(moves=False)
    world_server.start(world, rom="fake.rom")
    world_server._lease_owner = None

    body = world_server.step(key="a", settle=False, enforce_mask=False, client_id="c1")

    assert body["data"] == {"moved": False, "settled": None}
    assert world.steps == [("a", False)]


def test_step_rejects_masked_key_when_enforcement_is_enabled() -> None:
    world = _FakeWorld(moves=False, disabled={"up"})
    world_server.start(world, rom="fake.rom")
    world_server._lease_owner = None

    body = world_server.step(key="up", settle=True, enforce_mask=True, client_id="c1")

    assert body["ok"] is False and body["code"] == "rejected"
    assert world.steps == []


def test_step_allows_masked_key_when_enforcement_is_disabled() -> None:
    world = _FakeWorld(moves=False, disabled={"up"})
    world_server.start(world, rom="fake.rom")
    world_server._lease_owner = None

    body = world_server.step(key="up", settle=False, enforce_mask=False, client_id="c1")

    assert body["ok"] is True
    assert world.steps == [("up", False)]


def test_step_reports_not_moved_when_the_world_did_not_move() -> None:
    """撞墙没动 → moved=False（blocked 的机械依据，不需要 world 额外报告）。"""
    world_server.start(_FakeWorld(moves=False), rom="fake.rom")
    world_server._lease_owner = None
    body = world_server.step(key="up", settle=True, enforce_mask=True, client_id="c1")
    assert body["data"] == {"moved": False, "settled": True}


def test_single_key_step_rejects_masked_keys_and_non_owners() -> None:
    masked_world = _FakeWorld(moves=False, disabled={"up"})
    world_server.start(masked_world, rom="fake.rom")
    world_server._lease_owner = None

    masked = world_server.step(key="up", enforce_mask=True, client_id="masked-client")

    assert masked["ok"] is False and masked["code"] == "rejected"
    assert masked["error"] == "action 'up' is disabled in the current action space"
    assert masked_world.steps == []

    leased_world = _FakeWorld(moves=False)
    world_server.start(leased_world, rom="fake.rom")
    world_server._lease_owner = None
    world_server.reset(client_id="owner")

    denied = world_server.step(key="up", enforce_mask=True, client_id="other")

    assert denied["ok"] is False and denied["code"] == "rejected"
    assert "owner" in denied["error"]
    assert leased_world.steps == []


def test_get_action_space_exposes_one_flat_namespace() -> None:
    """键与脚本在**同一个** mask 里；不可用的显式 False（不是缺席）。"""
    world_server.start(_FakeWorld(), rom="fake.rom")
    body = world_server.get_action_space()

    mask = body["data"]["mask"]
    assert "up" in mask and "a" in mask, "原子键在掩码里"
    assert mask["up"] is True
    assert False in mask.values(), "掩码覆盖整个命名空间（含此刻不可用的）"
    assert {e["name"] for e in body["data"]["entries"]} == {n for n, on in mask.items() if on}


def test_perceive_task_returns_the_memory_scene() -> None:
    """内存观测经 tool 信封返回场合，不调用视觉模型。"""
    world = _FakeWorld()
    world_server.start(world, rom="fake.rom")
    assert world_server.perceive_task()["data"]["observation"]["scene"] == "walk"


# ---- 二、单实例租约 ----


def test_first_client_takes_the_lease_and_the_second_is_rejected(server: _FakeWorld) -> None:
    """同一时刻只允许一个推进者——两个模拟器并存是这台机器的硬红线。"""
    assert world_server.reset(client_id="c1")["ok"] is True
    assert world_server.step(key="up", settle=True, enforce_mask=True, client_id="c1")["ok"] is True

    denied = world_server.step(key="up", settle=True, enforce_mask=True, client_id="c2")
    assert denied["ok"] is False and denied["code"] == "rejected"
    assert "c1" in denied["error"]


def test_read_only_tools_do_not_take_the_lease(server: _FakeWorld) -> None:
    """看一眼不该抢锁：只读 tool 不占租约（否则旁观者会把推进者锁在外面）。"""
    world_server.get_action_space()
    world_server.perceive_task()
    assert world_server._lease_owner is None
    assert (
        world_server.step(key="up", settle=True, enforce_mask=True, client_id="c2")["ok"] is True
    ), "租约还没人拿"


def test_only_the_holder_can_release_the_lease(server: _FakeWorld) -> None:
    world_server.reset(client_id="c1")
    assert world_server.release_lease("c2")["ok"] is False

    assert world_server.release_lease("c1")["ok"] is True
    assert (
        world_server.step(key="up", settle=True, enforce_mask=True, client_id="c2")["ok"] is True
    ), "还了就能换人"


# ---- 三、health 与注册表 ----


def test_health_reports_ready_and_lease_holder() -> None:
    world_server.start(_FakeWorld(), rom="fake.rom")
    world_server._lease_owner = None
    app = world_server.mcp.streamable_http_app()
    with TestClient(app) as client:
        body = client.get("/health").json()
        assert body["status"] == "ok"
        assert body["service"] == "pokemon-world"
        assert body["ready"] is True
        assert body["lease_owner"] is None

        world_server.reset(client_id="c1")
        assert client.get("/health").json()["lease_owner"] == "c1"


def test_registry_lists_the_atomic_layer() -> None:
    """注册表 = 能力面：7 条原子 + 租约归还 + 37 条脚本（§7 一脚本一 API）。"""
    import asyncio

    from mcp.shared.memory import create_connected_server_and_client_session

    world_server.start(_FakeWorld(), rom="fake.rom")

    async def list_tools() -> set[str]:
        async with create_connected_server_and_client_session(
            world_server.mcp._mcp_server
        ) as session:
            await session.initialize()
            tools = await session.list_tools()
            return {t.name for t in tools.tools}

    names = asyncio.run(list_tools())
    assert names == {
        "reset",
        "get_action_space",
        "perceive_task",
        "step",
        "read_wram",
        "load_state",
        "save_state",
        "release_lease",
        # 脚本层（§7，一脚本一 API）
        "face_direction",
        "walk_to_adjacent",
        "walk_to",
        "circle_walk",
        "bounce_in_tall_grass",
        "talk_to_adjacent_npc",
        "buy_item",
        "sell_item",
        "interact_facing",
        "advance_dialog",
        "wait_until_scene",
        "exit_map",
        "heal_at_center",
        "open_menu_to",
        "shop_quit",
        "naming_enter_name",
        "battle_fight",
        "battle_switch",
        "battle_use_item",
        "battle_run",
        "switch_send_out",
        "bag_use",
        "bag_toss",
        "bag_close",
        "party_switch",
        "party_field_move",
        "party_stats",
        "party_close",
        "pc_withdraw_item",
        "pc_deposit_item",
        "pc_toss_item",
        "pc_withdraw_pokemon",
        "pc_deposit_pokemon",
        "pc_change_box",
        "pc_log_off",
        "learn_forget",
        "learn_skip",
    }, names


def test_client_roundtrip_over_mcp_transport() -> None:
    """经 MCP 调一次 `get_action_space`：信封能过网络、能被 client 解回 dict。"""
    import asyncio

    from mcp.shared.memory import create_connected_server_and_client_session

    world_server.start(_FakeWorld(), rom="fake.rom")

    async def call() -> dict[str, Any]:
        async with create_connected_server_and_client_session(
            world_server.mcp._mcp_server
        ) as session:
            await session.initialize()
            result = await session.call_tool("get_action_space", {})
            return json.loads(result.content[0].text)

    body = asyncio.run(call())
    assert body["ok"] is True and body["data"]["mask"]["up"] is True


def test_reset_passes_start_state_only_when_supplied(server: _FakeWorld) -> None:
    """start_state 只在传入时转发给 world（base64 解码），并占住租约。"""
    data = b"\x00sample\xff"

    assert world_server.reset(client_id="c1")["ok"] is True
    assert "start_state" not in server.reset_calls[-1]
    body = world_server.reset(state_base64=base64.b64encode(data).decode("ascii"), client_id="c1")

    assert body["ok"] is True
    assert server.reset_calls[-1]["start_state"] == data
    assert world_server._lease_owner == "c1"


def test_reset_with_start_state_still_checks_lease_before_world(server: _FakeWorld) -> None:
    world_server.reset(client_id="c1")
    before = list(server.reset_calls)

    denied = world_server.reset(state_base64="U1RBVEU=", client_id="c2")

    assert denied["ok"] is False and denied["code"] == "rejected"
    assert server.reset_calls == before
    assert world_server._lease_owner == "c1"


@pytest.mark.parametrize("owner", [None, "c1"])
def test_read_wram_keeps_lease_owner_unchanged(server: _FakeWorld, owner: str | None) -> None:
    """只读 tool 不占租约：owner 原样，且世界一次都没被驱动。"""
    world_server._lease_owner = owner
    before = (list(server.steps), list(server.loaded), list(server.reset_calls))

    body = world_server.read_wram()

    assert body["ok"] is True
    assert world_server._lease_owner == owner
    assert (server.steps, server.loaded, server.reset_calls) == before


def test_read_wram_returns_the_world_bytes_base64(server: _FakeWorld) -> None:
    """读回的 WRAM 字节逐字节相同（base64 是线上编码）。"""
    body = world_server.read_wram()

    assert base64.b64decode(body["data"]["wram_base64"]) == bytes(range(256)) * 32

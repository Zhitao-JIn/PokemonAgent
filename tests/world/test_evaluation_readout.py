"""同一成员跨昵称、等级与 PC 存取仍可由原训练家及 DV 对应。"""

from pokemon_agent.world.evaluation_readout import read_evaluation


def test_member_identity_survives_nickname_level_and_party_to_box_changes() -> None:
    memory = bytearray(65536)
    base = 0xD16B
    memory[0xD163] = 1
    memory[base] = 153
    memory[base + 12 : base + 14] = bytes([0x12, 0x34])
    memory[base + 27 : base + 29] = bytes([0xAB, 0xCD])
    memory[base + 33] = 12
    memory[0xD2B5:0xD2B7] = bytes([0x80, 0x50])

    original = read_evaluation(memory).party[0]
    memory[base + 33] = 13
    memory[0xD2B5] = 0x81
    memory[0xDA80] = 1
    memory[0xDA96 : 0xDA96 + 33] = memory[base : base + 33]
    memory[0xDA96 + 3] = 13
    memory[0xDE06:0xDE08] = bytes([0x81, 0x50])
    state = read_evaluation(memory)

    assert original.identity == state.party[0].identity == state.box[0].identity == "1234:abcd"
    assert original.nickname == "A" and state.box[0].nickname == "B"
    assert original.level == 12 and state.box[0].level == 13

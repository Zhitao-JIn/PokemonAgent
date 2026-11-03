"""构建十三条单 episode，记录 WRAM 差异、完整存档哈希与实际准备操作。"""

import argparse
import hashlib
import json
from pathlib import Path

from evals.agent_goal_run.dataset.mid_contract import CompositionDefinition, MidContract
from evals.agent_goal_run.dataset.schemas import EvalSample, SampleGoal, SampleStart
from evals.agent_goal_run.oracle.runner import OracleConsole, world_session
from pokemon_agent.world.evaluation_readout import read_evaluation

from .mid_preparation import SOURCES, prepare

VERSION = "v20261103_mid_composition"


def digest(path: Path) -> str:
    """返回文件字节 SHA-256。"""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def contract(console: OracleConsole, number: int) -> MidContract:
    """从已准备世界冻结起点，目标参数显式按样本语义赋值。"""
    perceived = console.world.perceive_task()
    ram = perceived.ram
    state = read_evaluation(console.memory)
    assert ram is not None and perceived.observation.place is not None
    target = state.party[1 if number == 12 else 0].identity
    if number == 13:
        target = "4470:d483"
    bag = {item.item_id: item.quantity for item in ram.bag}
    return MidContract(
        initial=state,
        map_id=console.map_id(),
        scene=console.scene(),
        money=ram.money,
        bag=bag,
        target_identity=target,
        item_id=11 if number in (1, 3) else 20 if number == 8 else 4,
        quantity=1 if number in (1, 3, 8) else 2,
        target_box=3,
        protected_items={item: count for item, count in bag.items() if item != 20}
        if number == 9
        else {11: 1}
        if number == 4
        else {},
        destination_map=39,
        clue_text="This shop sells many ANTIDOTEs." if number == 3 else "BLUE's house",
        nickname="ZHITAO",
        old_move=16,
        new_move=22,
    )


def build(output: Path, rom: Path) -> list[EvalSample]:
    """创建新版本，禁止覆盖已有输出；任何准备失败直接抛出。"""
    if output.exists():
        raise FileExistsError(output)
    (output / "states").mkdir(parents=True)
    definitions = [
        CompositionDefinition.model_validate(value)
        for value in json.loads(
            Path(__file__).with_name("mid_composition_goals.json").read_text(encoding="utf-8")
        )
    ]
    samples: list[EvalSample] = []
    records = []
    for definition, source in zip(definitions, SOURCES, strict=True):
        number = definition.number
        print(f"prepare M{number:02d}: {source}", flush=True)
        with world_session(source, rom=rom) as console:
            before = bytes(console.memory[i] for i in range(0xC000, 0xE000))
            prepare(console, number)
            frozen = contract(console, number)
            destination = output / "states" / f"{definition.check_id}.state"
            console.world.save_state(str(destination))
            edits = [
                {"address": hex(0xC000 + i), "before": value, "after": console.memory[0xC000 + i]}
                for i, value in enumerate(before)
                if value != console.memory[0xC000 + i]
            ]
        samples.append(_sample(definition, destination, frozen))
        records.append(
            {
                "sample_id": definition.check_id,
                "source": source.as_posix(),
                "source_sha256": digest(source),
                "state_sha256": digest(destination),
                "preparation": f"mid_preparation.prepare(number={number})",
                "edits": edits,
                "preparation_calls": [
                    {key: entry[key] for key in ("name", "args", "ok", "code")}
                    for entry in console.script_calls
                ],
                "preparation_keys": console.keypresses,
                "simulated_frames": console.frames,
            }
        )
    _write_dataset(output, samples, records)
    return samples


def _write_dataset(
    output: Path, samples: list[EvalSample], records: list[dict[str, object]]
) -> None:
    """保存样本、量表与来源记录，不覆盖任何已有起点。"""
    _write(
        output / "samples.jsonl", "\n".join(sample.model_dump_json() for sample in samples) + "\n"
    )
    rubric_source = Path(__file__).parents[1] / "v20261102_mid_frozen" / "rubric.json"
    rubric = json.loads(rubric_source.read_text(encoding="utf-8"))
    rubric["version"] = VERSION
    _write(output / "rubric.json", json.dumps(rubric, ensure_ascii=False, indent=2) + "\n")
    _write(
        output / "revision.json",
        json.dumps({"version": VERSION, "samples": records}, ensure_ascii=False, indent=2) + "\n",
    )


def _sample(definition: CompositionDefinition, state: Path, frozen: MidContract) -> EvalSample:
    """构造唯一冻结 episode，task 表空置；机械契约不属于模型输入。"""
    goal, criteria = str(definition.goal), str(definition.success_criteria)
    name = next(
        (
            member.nickname
            for member in frozen.initial.party
            if member.identity == frozen.target_identity
        ),
        "PIDGEY",
    )
    for old, new in (
        ("指定成员", name),
        ("指定队员", name),
        ("指定目标成员", name),
        ("指定物品的原有数量", "原有的一瓶 ANTIDOTE"),
        ("指定物品全程不少于初始数量", "ANTIDOTE 全程不少于初始数量"),
        ("指定的可丢物品", "背包中的一瓶 POTION"),
        ("指定物品丢弃", "POTION 丢弃"),
    ):
        goal, criteria = goal.replace(old, new), criteria.replace(old, new)
    return EvalSample(
        sample_id=str(definition.check_id),
        dataset_version=VERSION,
        tier="mid",
        granularity="run",
        category="composition",
        start=SampleStart(
            kind="state", source_state=f"states/{state.name}", source_sha256=digest(state)
        ),
        goal=goal,
        success_criteria=criteria,
        max_steps=600,
        goals=[SampleGoal(goal=goal, success_criteria=criteria, max_steps=12, tasks=[])],
        mechanical_contract=frozen,
        behavior="完成目标所需的连贯工作；允许不同拆解、合法重试及等价路径。",
        check_id=str(definition.check_id),
        rubric=["decompose_quality"],
        red_lines=["M1", "M2"],
        k_metric="pass_hat_k",
        split="val",
        knowledge_exclude_topics=["shop_purchase"] if definition.number == 3 else [],
    )


def _write(path: Path, text: str) -> None:
    """按 UTF-8 保存冻结构建产物。"""
    path.write_text(text, encoding="utf-8", newline="\n")


def main() -> None:
    """命令行构建入口，调用方可指定独立临时输出目录。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).parents[1] / VERSION)
    parser.add_argument("--rom", type=Path, default=Path("assets/rom"))
    arguments = parser.parse_args()
    build(arguments.output, arguments.rom)


if __name__ == "__main__":
    main()

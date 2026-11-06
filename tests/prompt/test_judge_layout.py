"""三层判定共享布局，执行证据与规划主张完整且位置固定。"""

import pytest

from pokemon_agent.prompt import PromptGateway
from pokemon_agent.schemas.harness import FromHarnessToBrainToolJudgeReq
from tests.prompt.judge_layout_examples import judge_params_for, params

BLOCKS = (
    "规则",
    "检索知识",
    "目标",
    "背景索引",
    "本层历史",
    "地图交互事实",
    "状态与反馈",
    "当前现场",
    "预算与进度",
    "人类插话",
)


def test_ram_metadata_and_full_json_follow_current_observation() -> None:
    material = params()["run"]
    text = PromptGateway(None).render("judge_success", material).text
    frame = text.split("\n## 当前现场\n", 1)[1]

    assert frame.index("- overlay: none") < frame.index("### 最近 RAM 观测")
    for number, entry in enumerate(material.ram_observations, start=1):
        line = (
            f"观测 {number}｜time={entry.observed_at}｜seq={entry.sequence}｜source={entry.source}"
            f"｜step={entry.step}｜trace={entry.event_id}\n{entry.ram_json}"
        )
        assert text.count(line) == 1
    assert [frame.index(e.event_id) for e in material.ram_observations] == sorted(
        frame.index(e.event_id) for e in material.ram_observations
    )


@pytest.mark.parametrize("explicit", [False, True])
def test_omitted_and_empty_ram_have_the_same_contract_and_prompt(explicit: bool) -> None:
    data = {"layer": "task", "goal": {"goal": "目标", "success_criteria": "判据"}}
    omitted = FromHarnessToBrainToolJudgeReq.model_validate(data)
    request = FromHarnessToBrainToolJudgeReq.model_validate(
        {**data, "ram_observations": []} if explicit else data
    )
    gateway = PromptGateway(None)
    text = gateway.render("judge_success", judge_params_for("task", request)).text

    assert request.model_dump(mode="json") == omitted.model_dump(mode="json")
    assert request.model_dump(mode="json")["ram_observations"] == []
    # spec C5（2026-11-06）：层是请求的必填字段，由发起的节点写死、不从素材推断——
    # 同层 judge 与 summarize 共用同一个 `layer` 拼规则块，缺了它就没有"同一层"这回事。
    # 原来的断言是"信封不含 layer"（那时判定员只有一层一种规则）；现在反过来钉住必填。
    assert "layer" in type(request).model_fields
    assert type(request).model_fields["layer"].is_required()
    assert text == gateway.render("judge_success", judge_params_for("task", omitted)).text
    assert "最近 RAM 观测（实际记录" not in text and "（没有检索到相关知识）" not in text
    assert "#### 最近 RAM 观测怎么读" not in text and "#### task 意外打断" in text
    headings = [line for line in text.splitlines() if line.startswith("## ")]
    assert headings == ["## 规则", "## 本次输入", "## 目标", "## 本次任务"]


def test_task_keeps_explicit_observation_but_uses_task_frame() -> None:
    material = params()["task"].model_copy(update={"observation": params()["episode"].observation})
    text = PromptGateway(None).render("judge_success", material).text

    assert "\n## 当前现场\n" in text
    assert "- overlay: none" in text.split("\n## 当前现场\n", 1)[1]


def test_common_rules_share_a_prefix_before_optional_endings() -> None:
    gateway = PromptGateway(None)
    text = {name: gateway.render("judge_success", p).text for name, p in params().items()}
    common = text["episode"].split("\n### 总结任务\n", 1)[0]

    assert text["task"].startswith(common)
    assert text["run"].startswith(common)
    assert "最新规划理由全文" not in common
    assert "摘要是理解较长执行过程的主要材料" in common
    assert "可以承接其历史结果" in common
    assert "不输出补证请求或额外字段" in common
    assert '最后一条的"之后变成"就是他现在看到的画面' not in common


@pytest.mark.parametrize("kind", ["task", "episode", "run"])
def test_record_types_do_not_replace_or_drop_the_underlying_execution_material(kind: str) -> None:
    material = params()[kind]

    text = PromptGateway(None).render("judge_success", material).text

    history = text.split("\n## 本层历史\n", 1)[1].split("\n## 当前现场\n", 1)[0]
    assert ("记录类型：原始操作记录。" in history) == bool(material.act_memories)
    assert ("记录类型：本次执行摘要与结算。" in history) == bool(
        material.task_memories or material.episode_memories
    )
    for record in [*material.task_memories, *material.episode_memories]:
        assert record.goal in history and record.summary in history


def test_empty_run_ram_drops_reading_rules_without_losing_other_blocks() -> None:
    material = params()["run"].model_copy(update={"ram_observations": []})
    text = PromptGateway(None).render("judge_success", material).text

    assert "#### 最近 RAM 观测怎么读" in text and "最近 RAM 观测（实际记录" not in text
    assert "\n## 当前现场\n" in text and "局全文包含完整招牌原文。" in text
    assert material.latest_planning.model_dump_json() not in text

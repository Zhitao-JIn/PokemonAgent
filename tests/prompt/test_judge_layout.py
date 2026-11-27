"""三层判定共享布局，执行证据与规划主张完整且位置固定。"""

import pytest
from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY

from pokemon_agent.prompt import PromptGateway
from pokemon_agent.schemas.harness import FromHarnessToBrainToolJudgeReq
from tests._doubles.prompt_examples.judge_layout_examples import judge_params_for, params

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


def test_run_ram_is_current_json_without_trace_metadata() -> None:
    material = params()["run"]
    text = PromptGateway(DEFAULT_PROMPT_REGISTRY).render("judge_success", material).text
    frame = text.split("\n## 当前现场\n", 1)[1]

    assert frame.index("- overlay: none") < frame.index("### 当前 RAM 读数")
    ram_block = frame.split("### 当前 RAM 读数\n\n", 1)[1].split("\n## ", 1)[0]
    assert ram_block.strip() == material.ram
    assert not any(
        label in ram_block
        for label in ('"uuid"', '"time"', '"seq"', '"source"', '"step"', '"trace"')
    )


def test_judge_request_requires_explicit_ram_field() -> None:
    data = {"layer": "task", "goal": {"goal": "目标", "success_criteria": "判据"}}
    with pytest.raises(ValueError):
        FromHarnessToBrainToolJudgeReq.model_validate(data)
    request = FromHarnessToBrainToolJudgeReq.model_validate({**data, "ram": None})
    gateway = PromptGateway(DEFAULT_PROMPT_REGISTRY)
    text = gateway.render("judge_success", judge_params_for("task", request)).text

    assert request.model_dump(mode="json")["ram"] is None
    # spec C5（2026-11-06）：层是请求的必填字段，由发起的节点写死、不从素材推断——
    # 同层 judge 与 summarize 共用同一个 `layer` 拼规则块，缺了它就没有"同一层"这回事。
    # 原来的断言是"信封不含 layer"（那时判定员只有一层一种规则）；现在反过来钉住必填。
    assert "layer" in type(request).model_fields
    assert type(request).model_fields["layer"].is_required()
    assert "### 当前 RAM 读数" not in text and "（没有检索到相关知识）" not in text
    assert "#### task 意外打断" in text
    headings = [line for line in text.splitlines() if line.startswith("## ")]
    assert headings == ["## 规则", "## 本次输入", "## 目标", "## 本次任务"]


def test_task_keeps_explicit_observation_but_uses_task_frame() -> None:
    material = params()["task"].model_copy(update={"observation": params()["episode"].observation})
    text = PromptGateway(DEFAULT_PROMPT_REGISTRY).render("judge_success", material).text

    assert "\n## 当前现场\n" in text
    assert "- overlay: none" in text.split("\n## 当前现场\n", 1)[1]


def test_common_rules_share_a_prefix_before_optional_endings() -> None:
    gateway = PromptGateway(DEFAULT_PROMPT_REGISTRY)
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

    text = PromptGateway(DEFAULT_PROMPT_REGISTRY).render("judge_success", material).text

    history = text.split("\n## 本层历史\n", 1)[1].split("\n## 当前现场\n", 1)[0]
    assert ("记录类型：原始操作记录。" in history) == bool(material.act_memories)
    assert ("记录类型：本次执行摘要与结算。" in history) == bool(
        material.task_memories or material.episode_memories
    )
    for record in [*material.task_memories, *material.episode_memories]:
        assert record.goal in history and record.summary in history


def test_run_without_ram_has_no_ram_subblock_or_other_block_changes() -> None:
    material = params()["run"].model_copy(update={"ram": None})
    text = PromptGateway(DEFAULT_PROMPT_REGISTRY).render("judge_success", material).text

    assert "\n### 当前 RAM 读数\n\n" not in text
    assert "\n## 当前现场\n" in text and "局全文包含完整招牌原文。" in text

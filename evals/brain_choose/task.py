"""choose 的 Inspect 主入口：多种合理动作和失败恢复由 AI 给0..1分。"""

from collections.abc import Mapping

from inspect_ai import Task, task
from inspect_ai.dataset import Sample

from evals.brain_choose.dataset import Case, load
from evals.brain_choose.inspect_scorer import contract_scorer, quality_scorer
from evals.brain_choose.inspect_solver import choose_solver
from evals.common.knowledge_pairing import ContextArm, KnowledgeContext, apply_context_arm
from evals.runconfig import load_config, resolve_grader
from pokemon_agent.env import load_env_file


def _prepare_case(
    case: Case,
    context_arm: ContextArm | None,
    knowledge_contexts: Mapping[str, KnowledgeContext] | None,
) -> Case:
    """仅在显式指定 context_arm 时按配对臂替换请求中的 knowledge 字段。"""
    if context_arm is None:
        return case
    context = knowledge_contexts.get(case.case_id) if knowledge_contexts is not None else None
    patched = apply_context_arm(case.request, context_arm, context, "choose")
    return case.model_copy(update={"request": patched})


@task
def brain_choose(
    version: str = "v20261020_1846",
    model: str | None = None,
    grader_model: str | None = None,
    context_arm: ContextArm | None = None,
    knowledge_contexts: Mapping[str, KnowledgeContext] | None = None,
) -> Task:
    """建议参考只供独立 grader；旧 DeepEval 动作命中诊断保留在模块 CLI。"""
    load_env_file()
    configuration = load_config()
    model = model or str(configuration["models"]["text_model"])
    grader = resolve_grader(configuration["evaluation_models"], grader_model)
    cases = [_prepare_case(item, context_arm, knowledge_contexts) for item in load(version)]
    metadata: dict[str, object] = {
        "capability": "choose",
        "dataset_version": version,
        "tested_model": model,
        "grader_model": grader.model if grader is not None else "none",
    }
    if context_arm is not None:
        metadata["context_arm"] = context_arm
    return Task(
        dataset=[
            Sample(
                id=case.case_id,
                input=case.request.goals[-1].goal,
                metadata={"case": case.model_dump(mode="json")},
            )
            for case in cases
        ],
        solver=choose_solver(model),
        scorer=[contract_scorer(), quality_scorer(grader)],
        model="none",
        fail_on_error=False,
        metadata=metadata,
    )

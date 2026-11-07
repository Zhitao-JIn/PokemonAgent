# 冻结单节点样本：规范与 obstacle 样本的 runner、评分器

- 整理日期：2026-11-05（Europe/Berlin）
- 设计文档：[spec.md](spec.md)

## 问题

现在有 5 个冻结单节点 case，分在三个目录：`choose_single_node`（1）、`judge_single_node`（1）、`obstacle_single_node`（3）。前两个有 DeepEval runner 和确定性评分器；`obstacle_single_node` 只有 `run.py`，它只读 `case.json`（pallet），靠几个派生标志观察，不走 DeepEval；`cases/` 下两个 poison 样本既没有 runner，也没有评分器，`evaluation_contract` 只是声明，没有代码检查。

另外“单节点样本该长什么样”只散落在三份 SPEC 里，没有一处统一写明：必须有哪些字段、什么算通过、出错怎么记、结论能说到哪一步。

## 目标

1. 写一份统一的单节点样本规范（字段、冻结规则、处理组规则、评分规则、结果与结论边界），三类目录对照检查。
2. 给 `obstacle_single_node` 的 3 个 case 补 DeepEval runner 与确定性评分器，使 `python -m evals.obstacle_single_node` 能逐 case、逐处理组、逐型号重复地跑，并把通过与否落成 DeepEval 原生结果。
3. 评分器的判据来自 case 里声明的 `expected`，不写死在代码里；`evaluation_contract` 里的约束要么被检查，要么明确标为“样本构造约束”。

## 验收

- 评分器与 runner 在不调用真实模型的情况下可测（假 brain），且冻结 prompt、图片字节不变。
- 不改生产代码、prompt、`choose_single_node`、`judge_single_node`。
- 不以真实模型调用作验收；是否跑真实对照由使用者另行决定。

## 非目标

- 不把三个目录合并成一个，不改 `choose_single_node` 的结构化请求方式。
- 不给 `judge_single_node` / `choose_single_node` 加新 case。
- 不从单节点结果推断长期成功率。

## 2026-11-07 记录

本日从已保存的基线 trace 复核并新增两个代表性失败样本：一个 `choose`，一个 `judge`。它们分别依据同一步工具反馈和机械终态证据重新标注，现由 DeepEval runner 默认加载。新增用于复现具体局部错误，不以整局结果替代节点判断，也不外推长期成功率。

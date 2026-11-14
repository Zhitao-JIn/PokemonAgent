# 模型输入措辞归位与异常隔离（L9）intent

补写说明（2026-11-14）：本线在主 session 缺席期间已完成并合入（902，合入 `70eac4d`）。本文依据审计原文、`changelog/2026-11-13.md` 的 902 记录与 main 上的代码补写；与记录或代码不一致处，以记录和代码为准。

来源：审计总表第 6b、12 项（§6 `render_budgets`、§9 兜底 headline、§11 D2）；`docs/audit/fix_lines.md` L9。

## 问题
1. 展示文字写在 Python 里：`prompt/budget.py::render_budgets` 硬编码预算相关措辞；harness 兜底（`episode_done/fallback.py`、`run/summarize_run/fallback.py` 等）硬编码"摘要生成失败：本局机械汇总 N 个 task"之类 headline，这些文字会作为记忆索引进入后续 prompt。措辞落在 prompt 模块之外，违反"措辞全在模板里"。
2. 异常原文写进记忆再作为模型输入：`task/task_entry.py`、`episode_done/error_summary.py` 把异常快照写进 TaskMemory / EpisodeMemory 的 `reason` / `judge_reason`，之后被检索进 prompt。

## 目标
- 预算展示、harness 机械结算与判定文案进入版本化 prompt 单元，harness 只传事实、不拼措辞。
- 异常原文不再进入摘要素材与记忆说明，模型看到的是任务相关的固定说明。

## 已决定
- 总表第 12 项里"trace 内部 id 进 judge prompt"部分归 L3（887–888，`docs/trace_exit/`），不在本线。
- 历史记忆不批量清理（用户，2026-11-14）；已有记录可能仍含旧异常详情。

## 检查点
- 单个检查点（902）：文案单元、注入依赖和异常隔离相互牵连，不拆。

## 不做
- 不改 trace 的事件种类、位置与字段，原始主异常仍写入原有错误 trace；不改预算渲染结果与既有 golden；不改配置、冻结数据；不碰 `reviewer/`。

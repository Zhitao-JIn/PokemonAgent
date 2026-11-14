# 模型输入措辞归位与异常隔离（L9）spec

补写说明（2026-11-14）：依据 902 的 changelog 记录与提交 `d8f7bf6` 的代码补写。

## D1 预算展示文案
`prompt/budget.py` 里 Python 硬编码的 `render_budgets` 措辞移出，进入版本化 prompt 单元 `budget`（`prompt/tasks/fragments/budget/v1/`：`assemble.py`、`meta.json`、`prompt.md`，参数在 `params.py`）。注册表新增 `budget`。

## D2 harness 机械结算与判定文案
任务 / 单局 / run 的机械摘要、兜底与判定说明进入 prompt 单元 `harness_text`（`prompt/tasks/harness_text/v1/`，参数在 `params.py`，渲染入口 `prompt/harness_text/render.py`）。注册表新增 `harness_text`。harness 经注入的渲染器取文案（`render_text(deps.prompt_renderer, …)`），不再自己拼措辞；渲染器由装配点（`build.py`、`direct/prompt_tool.py`）接线，三层 runtime（`task_runtime`、`episode_runtime`、`run/runtime`）新增必填的文案渲染依赖。

## D3 异常隔离
异常路径只向摘要与记忆传递固定的安全说明（`ErrorReasonInput`，按 context 区分）；原始主异常仍写入原有错误 trace，次生异常（摘要、记忆写入、trace 失败）只记日志，`add_note` 只写异常类型名，不写原文。

## D4 既有 prompt 版本
`decide_action` v19、`decompose` v17、`run_plan` v11、`summarize` v10、`summarize_run` v8、`summarize_task` v12 接线变化，源文件 hash 随之变化；预算渲染结果与既有 golden 保持不变。

## D5 不做
不批量清理历史记忆；不改 trace 事件种类、落点与字段。

## 影响面（共享契约）
三层 runtime 新增必填文案渲染依赖；prompt 注册表新增两项并公开文案模型。

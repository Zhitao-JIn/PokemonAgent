# FM-072：摘要逐键判正负只看画面变化，不看 task 终局，错误选择被记成“正确经验”

- 整理日期：2026-11-06（Europe/Berlin）
- 分类：M 记忆·上下文与收尾 / 摘要与经验写入
- 状态：已按 CP3 修改并合入 main（`23fc9ed`）；真实重跑中 task 全部成功，摘要里没有出现错误动作被写成正确的情形，但缺少“任务先错后对”的真实样本，修复对该场景的效果未被直接检验。
- 关联：[FM-070](FM-070-model-repeats-noop-direction-under-pc-dialog.md)、[FM-071](FM-071-overlay-dialog-rendered-as-active-menu-in-prompt.md)。
- 适用边界：summarize_task / summarize 对按键动作逐个判断“方向正确/错误”的步骤。

## 现象与触发

基线摘要对每一键按“按下后画面是否变化”判断：进入 RED's PC 的那一键让画面从菜单变到 `Accessed my PC.` 对话，被记为“方向正确”，尽管该 task 的终局要求选 SOMEONE's PC、这一步正是错误。错误选择因此可能作为正确经验沉入记忆。

## 证据与定位

- 依据 spec 对摘要提示词的核对与基线 M13 trace 中的选择序列（RED's PC 选择 5 次）。
- 摘要提示词（`summarize_task` v10、`summarize` v8）没有“先读 task 终局再判每一键”的步骤。证据强度：提示词文本确定；基线摘要里实际写出错误结论的原文未在本次验证中逐条复核，属推断。

## 根因与确认边界

判断依据只有局部快照变化，未锚定 task 终局。确认：提示词无锚定要求。未确认：在真实运行里这条缺陷造成过多少次错误记忆写入。

## 处理方向与取舍

`summarize_task` v11 增加“判每一键之前，先读本次 task 的终局……”；`summarize` v9 增加“task 总结里已列为失败点或教训的动作，不得在这里写成‘方向正确’”。取舍：只改提示规则，不加机械校验；规则依赖模型遵守。

## 验收要点

- 渲染测试 `tests/prompt/test_summarize_task_outcome_rule.py` 钉住规则文本存在。
- 待补：构造“先选错再纠正”的 task，检查摘要不把错误键写成正确。

## 原始记录

提交 `b3785c5`（CP3），合并 `23fc9ed`；CHANGELOG 865。

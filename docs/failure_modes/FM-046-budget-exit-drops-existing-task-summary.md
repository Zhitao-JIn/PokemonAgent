# FM-046 预算收尾跳过已存在task正文

- 整理日期：2026-10-25（Europe/Berlin）
- 分类：M 记忆·上下文与收尾 / 记忆/收尾；次分类：B 预算·终止与生命周期
- 状态：历史缺陷已定位；当前 done 格已移除绕过摘要分支，异常兜底尚未测试
- 适用边界：本文记录给定版本下的失败模式；历史存在不等于当前仍存在，候选或单次通过不等于稳定修复。

## 现象与触发

已有task摘要和交互证据，上层最终材料却显示“本局无正文”。

## 证据与定位

overnight010 epoch1 task摘要call 01a169ec-7c02-729d-ae1b-2b2855737744与dialog事件01a169ec-458f-7fd5-ae30-f495bbb3de24存在，预算分支直接leave_chapter。

## 根因与确认边界

BUDGET_TERMINATIONS收尾绕过已有记忆蒸馏，并把跳过误述为没有记忆。

## 处理方向与取舍

预算不足抛异常并停止新增模型调用；task 异常入口从已落盘 ActMemory 写 TaskMemory 兜底。当前行为由 CHANGELOG 754 引入，尚未针对原案例复跑验证。

## 验收要点

上限耗尽进入异常兜底后仍能追溯已有 task 内容，来源章与正文不互相冒充；不靠摘要补不存在动作。

## 原始记录

- [.coordination/e2e-overnight/SUMMARY.md](../../.coordination/e2e-overnight/SUMMARY.md)

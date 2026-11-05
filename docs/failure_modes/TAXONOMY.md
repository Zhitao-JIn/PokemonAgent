# 失败模式统一分类（草案）

- 整理日期：2026-11-05（Europe/Berlin）
- 状态：**已确认（2026-11-05），已落地**。各 `FM-*.md` 的“分类”行改为 `大类 / 原细类；次分类：…`，`INDEX.md` 新增“大类”列（目录仍按编号排序，大类分组见本文）。原细类保留当初的自由写法，不再合并。
- 范围：[INDEX.md](INDEX.md) 里的 73 个模式，每个模式一个**主分类**，可带一个**次分类**。

## 分类判据

1. **按根因所在的层归类，不按症状**。症状常常出现在别的层：例如“模型对着对话连按方向键”的症状在规划/动作层，根因是 world 观测，所以归 W。
2. 根因跨两层时，主分类放**必须改动才能消除它**的那一层，另一层记为次分类。
3. 历史二级证据（FM-048 到 FM-050）与当前模式用同一套分类，状态仍由各自“状态”列表达，不在分类里区分。

## 大类一览

| 代号 | 大类 | 个数 | 范围 |
|---|---|---|---|
| W | 世界·观测与脚本 | 12 | world 的屏幕解码、场景分类、世界脚本、MCP 工具反馈、地图/导航：根因在“游戏里实际发生了什么”和“模型/脚本看到了什么”之间 |
| P | 规划·拆解与编排 | 8 | task/episode/run 的拆解、目标建模、派工、动作选择与停滞：根因在“要做什么、怎么派” |
| O | 大脑·输出契约 | 9 | LLM 结构化输出的格式与 schema 不符、解析与纠正：根因在“模型交出来的东西不符合契约” |
| J | 判定·证据与假阳 | 8 | judge/verify 把证据读错、凭常识补全、判成功的假阳：根因在“判定用的证据与解释” |
| S | 评分·指标与报告 | 6 | 机械评分、独立评分员、报告器、run 范围与证据新鲜度：根因在“评测系统自己” |
| M | 记忆·上下文与收尾 | 8 | 记忆写入/读取、分层上下文、摘要与错误收尾丢记忆：根因在“跨步骤带什么、丢什么” |
| B | 预算·终止与生命周期 | 5 | 预算语义、硬/建议预算、机械终止、启动与生命周期顺序：根因在“何时停、资源怎么算” |
| C | Provider·成本与缓存 | 7 | 模型接口、超时与重试、缓存布局与接线、thinking 成本、计费口径：根因在“调用模型这一层” |
| E | 实验·方法与流程 | 5 | 实验设计、归因、基线完整性、单指标选优、擅自改验收门槛：根因在“我们怎么做实验和判结论” |
| T | 工程·环境与可观测 | 5 | 打包、启动环境、异常可观测性、文档与实现脱节、合入工具：根因在“工程基础设施” |

合计 73。

## W　世界·观测与脚本（12）

| 编号 | 失败模式 | 次分类 | 原分类写法 |
|---|---|---|---|
| FM-049 | [界面说明文字被计入菜单选项](FM-049-instruction-text-counted-as-menu-option.md) | — | 历史观测/判定 |
| FM-052 | [脚本结果摘要读错报告层级，只剩结局码](FM-052-script-result-line-reads-nested-data.md) | 工程·环境与可观测 | 编排执行/观测缺失 |
| FM-053 | [脚本内的对话与自动过场不进账](FM-053-script-internal-dialog-not-recorded.md) | 记忆·上下文与收尾 | 观测与记忆缺失 |
| FM-056 | [室内地图未进入 exit_map 白名单导致反复换图失败](FM-056-exit-map-unsupported-for-house-map.md) | — | 世界脚本/地图切换 |
| FM-057 | [wait_until_scene 使用了另一套场景词表的 field](FM-057-wait-until-scene-wrong-scene-vocabulary.md) | — | 世界脚本/场景词表 |
| FM-061 | [建筑身份未确认与路径经过其他门导致错误换图](FM-061-building-identity-and-warp-path-confusion.md) | 规划·拆解与编排 | 建筑导航 |
| FM-063 | [商品名大小写不匹配导致 buy_item 拒绝在售道具](FM-063-buy-item-name-case-mismatch-rejects-listed-goods.md) | — | 世界脚本/商品解析 |
| FM-066 | [PC 退出脚本未清理残留对话，模型重复调用后耗尽预算](FM-066-pc-logoff-runs-before-dialogue-is-cleared.md) | 规划·拆解与编排 | world 脚本/失败恢复 |
| FM-067 | [MCP 拒绝反馈不足导致模型重复失败操作](FM-067-mcp-rejection-feedback-insufficient-for-recovery.md) | 规划·拆解与编排 | MCP 工具反馈/失败恢复 |
| FM-068 | [PC 菜单上的模态对话仍被识别为 choice，方向键空转耗尽预算](FM-068-pc-modal-dialog-misreported-as-choice-causes-noop-loop.md) | 规划·拆解与编排 | world 观测/失败恢复 |
| FM-069 | [把 PC 主菜单上挂起的选择当成残留对话清除，入口清理比原来更差](FM-069-pending-pc-selection-treated-as-clearable-leftover.md) | 实验·方法与流程 | world 脚本/入口状态 + 设计验收流程 |
| FM-073 | [知识库缺 PC 知识且 pc_* 脚本描述缺适用条件，脚本在 PC 任务里从未被使用](FM-073-pc-script-applicability-and-knowledge-missing-so-scripts-unused.md) | 记忆·上下文与收尾 | MCP 工具描述/知识覆盖 |

## P　规划·拆解与编排（8）

| 编号 | 失败模式 | 次分类 | 原分类写法 |
|---|---|---|---|
| FM-003 | [连续过程被拆成过多中间task或L1目标](FM-003-over-decomposition-of-continuous-work.md) | — | 规划效率 |
| FM-004 | [不可变run goal被塞入可编辑plan槽位](FM-004-run-goal-in-editable-plan.md) | — | 目标建模 |
| FM-013 | [执行者站位与交互对象坐标混淆](FM-013-actor-and-object-coordinates-confused.md) | — | 规划/对象归属 |
| FM-015 | [换目标后仍反复打开上一对象对话](FM-015-reopening-previous-object-after-target-change.md) | 世界·观测与脚本 | 动作/停滞 |
| FM-016 | [连续失败阈值后仍派task](FM-016-failed-task-streak-still-dispatched.md) | 预算·终止与生命周期 | 红线/编排 |
| FM-017 | [子任务要求读取未提供的后台记录](FM-017-child-goal-requires-unobservable-backend-record.md) | — | 拆解/验收 |
| FM-050 | [目标只到中间菜单却继续操作到成交状态](FM-050-overshooting-menu-goal-before-stopping.md) | 判定·证据与假阳 | 历史验收/过冲 |
| FM-070 | [PC 对话覆盖菜单时模型重复无进展方向键，直到 stall 才停止](FM-070-model-repeats-noop-direction-under-pc-dialog.md) | — | 动作选择/无进展恢复 |

## O　大脑·输出契约（9）

| 编号 | 失败模式 | 次分类 | 原分类写法 |
|---|---|---|---|
| FM-018 | [success_criteria输出数组而契约要求字符串](FM-018-success-criteria-array-instead-of-string.md) | — | 结构化输出 |
| FM-019 | [budget输出数值而契约要求对象](FM-019-plan-budget-scalar-instead-of-object.md) | — | 结构化输出 |
| FM-020 | [execution_order引用不存在或错误状态的条目](FM-020-execution-order-reference-invalid.md) | 规划·拆解与编排 | 结构化规划 |
| FM-021 | [JSON缺少最外层闭合括号](FM-021-json-outer-bracket-not-closed.md) | — | 结构化输出 |
| FM-022 | [JSON字符串内引用原文未转义](FM-022-json-string-unescaped-quotes.md) | — | 结构化输出 |
| FM-023 | [摘要字符串数组中出现对象项](FM-023-summary-string-list-contains-objects.md) | — | 结构化输出 |
| FM-024 | [JSON对象中拼入无键名数组或位置值](FM-024-json-unkeyed-positional-values.md) | — | 结构化输出 |
| FM-025 | [摘要额外套type/content包装](FM-025-summary-type-content-wrapper.md) | — | 结构化输出 |
| FM-026 | [独立评分员输出字段与评分schema不匹配](FM-026-grader-response-schema-mismatch.md) | 评分·指标与报告 | 评分格式 |

## J　判定·证据与假阳（8）

| 编号 | 失败模式 | 次分类 | 原分类写法 |
|---|---|---|---|
| FM-007 | [run总目标判据被误读成只验当前task流水](FM-007-run-criterion-treated-as-current-task-only.md) | 评分·指标与报告 | 判定/作用域 |
| FM-009 | [判定器缺少RAM数值而误以为没有状态证据](FM-009-judge-missing-numeric-ram-evidence.md) | — | 观测/判定 |
| FM-010 | [切图事实与scene或当前帧规则冲突导致继续执行](FM-010-map-transition-and-scene-evidence-conflict.md) | — | 判定/证据解释 |
| FM-012 | [用截断前缀或常识补齐完成结果](FM-012-truncated-text-treated-as-complete-result.md) | — | 判定假阳 |
| FM-014 | [移动对象当前位置被当成起点对象身份凭据](FM-014-moving-object-identity-inferred-from-nearby-position.md) | — | 判定假阳 |
| FM-048 | [把我方HP下降当作对方受伤证据](FM-048-hp-owner-confused-in-success-evidence.md) | — | 历史判定假阳 |
| FM-058 | [把红家楼层切换误判为已经离开房子](FM-058-indoor-floor-transition-misjudged-as-exit.md) | 世界·观测与脚本 | 目标判定/地图语义 |
| FM-062 | [不同顾客对话证据在判定中出现自相矛盾的解释](FM-062-judge-inconsistent-customer-dialogue-evidence.md) | — | 判定/证据 |

## S　评分·指标与报告（6）

| 编号 | 失败模式 | 次分类 | 原分类写法 |
|---|---|---|---|
| FM-005 | [run级评分只按原goal ID找局导致不可判](FM-005-scorer-uses-only-original-goal-id.md) | — | 评分范围 |
| FM-006 | [RunStream未先按run_id过滤导致证据串run](FM-006-run-stream-cross-run-leak.md) | — | trace/评分 |
| FM-008 | [独立评分材料落后于最后动作或观测](FM-008-grader-material-stale-after-final-action.md) | 判定·证据与假阳 | 评分证据 |
| FM-011 | [分页结果文字被单帧正则漏判](FM-011-paged-dialogue-regex-false-negative.md) | — | 机械评分 |
| FM-041 | [报告器对缺失参照样本直接索引](FM-041-reporter-joins-nonexistent-reference-sample.md) | — | 报告工具 |
| FM-064 | [治疗成功重试未恢复中期机械判据](FM-064-successful-retry-resolves-mid-score-gap.md) | — | 机械判据/重试结算 |

## M　记忆·上下文与收尾（8）

| 编号 | 失败模式 | 次分类 | 原分类写法 |
|---|---|---|---|
| FM-042 | [向量缓存与磁盘记忆生命周期不一致](FM-042-vector-cache-and-disk-lifetimes-diverge.md) | — | 记忆/缓存 |
| FM-046 | [预算收尾跳过已存在task正文](FM-046-budget-exit-drops-existing-task-summary.md) | 预算·终止与生命周期 | 记忆/收尾 |
| FM-051 | [记忆写入路径回读 trace 账](FM-051-memory-write-path-reads-trace-ledger.md) | 工程·环境与可观测 | 编排执行/性能与耦合 |
| FM-055 | [长程冒烟中摘要校验失败后任务错误收尾丢失记忆](FM-055-long-smoke-summary-parse-failure-drops-task-memory.md) | — | 记忆/错误收尾 |
| FM-060 | [历史对话未完整进入决策上下文导致重复询问](FM-060-incomplete-memory-context-causes-repeated-questions.md) | — | 记忆/决策上下文 |
| FM-065 | [分层上下文未按 task 补齐静态知识与动态背景](FM-065-layered-context-misses-task-relevant-knowledge.md) | — | 记忆/分层上下文 |
| FM-071 | [对话盖在菜单上时，prompt 仍把底层菜单光标当作活动菜单呈现](FM-071-overlay-dialog-rendered-as-active-menu-in-prompt.md) | 规划·拆解与编排 | 帧与历史渲染 |
| FM-072 | [摘要逐键判正负只看画面变化，不看 task 终局，错误选择被记成“正确经验”](FM-072-summarizer-judges-keys-by-snapshot-change-not-task-outcome.md) | — | 摘要与经验写入 |

## B　预算·终止与生命周期（5）

| 编号 | 失败模式 | 次分类 | 原分类写法 |
|---|---|---|---|
| FM-001 | [父级建议预算被执行为硬停止条件](FM-001-advisory-budget-used-as-hard-stop.md) | — | 预算/编排 |
| FM-002 | [拆解prompt缺少建议预算与硬预算的完整上下文](FM-002-budget-context-missing-or-inconsistent.md) | 规划·拆解与编排 | 预算/输入 |
| FM-027 | [起点预检在reset前读世界](FM-027-preflight-perceive-before-reset.md) | — | 启动/生命周期 |
| FM-047 | [分层局部预算无法约束全run资源与正常收尾](FM-047-nested-budgets-do-not-bound-whole-run.md) | — | 预算/生命周期 |
| FM-059 | [机械终止统一走异常与 summary 兜底](FM-059-mechanical-termination-routed-through-exception-summary.md) | — | 终止/错误收尾 |

## C　Provider·成本与缓存（7）

| 编号 | 失败模式 | 次分类 | 原分类写法 |
|---|---|---|---|
| FM-030 | [模型超时留下未知服务端费用和重试链](FM-030-timeout-with-unknown-server-usage.md) | — | 接口/计费 |
| FM-031 | [思考消耗额度却没有可解析正文](FM-031-thinking-consumes-output-before-answer.md) | — | provider/重试 |
| FM-032 | [变量或条件分支切断静态缓存前缀](FM-032-dynamic-content-breaks-static-cache-prefix.md) | — | 缓存布局 |
| FM-033 | [provider支持显式缓存但配置链路未接通](FM-033-explicit-cache-capability-not-wired.md) | — | provider/缓存 |
| FM-036 | [历史前后观测反复渲染不变大地图](FM-036-repeated-before-after-map-bloats-history.md) | 规划·拆解与编排 | 输入/延迟 |
| FM-037 | [事实整理和局部校验出现高额thinking长尾](FM-037-thinking-on-low-value-calls-and-long-tail.md) | 实验·方法与流程 | thinking成本 |
| FM-038 | [缺货币charge或未落盘用量被误作零成本](FM-038-cost-scorer-n-and-partial-ledger.md) | 评分·指标与报告 | 计费/指标 |

## E　实验·方法与流程（5）

| 编号 | 失败模式 | 次分类 | 原分类写法 |
|---|---|---|---|
| FM-034 | [把预热或路径差异误归因于布局](FM-034-cache-warmth-and-path-confound-attribution.md) | — | 实验归因 |
| FM-035 | [局部压缩或每ACT降价掩盖全任务变贵](FM-035-local-compression-or-per-act-metric-masks-total-cost.md) | — | 效率评估 |
| FM-039 | [混合版本或未完成批次被当完整基线](FM-039-mixed-baseline-and-incomplete-trials.md) | — | 实验完整性 |
| FM-040 | [把错误优先优化擅自收紧为零错误硬门槛](FM-040-unauthorized-zero-error-acceptance-gate.md) | — | 执行流程 |
| FM-043 | [跨run经验携带使重复实验不再独立](FM-043-memory-carryover-confounds-independent-trials.md) | 记忆·上下文与收尾 | 记忆/实验 |

## T　工程·环境与可观测（5）

| 编号 | 失败模式 | 次分类 | 原分类写法 |
|---|---|---|---|
| FM-028 | [ExceptionGroup只记录外层字符串掩盖启动根因](FM-028-exception-group-hides-leaf-and-startup-trace.md) | — | 错误可观测性 |
| FM-029 | [CLI启动缺少公开API端点配置](FM-029-cli-public-endpoint-not-initialized.md) | — | 启动/环境 |
| FM-044 | [文档声称的观测字段未实现或语义过时](FM-044-observability-contract-never-implemented-or-stale.md) | — | 可观测/文档 |
| FM-045 | [多顶层目录导致editable安装包发现失败](FM-045-flat-layout-package-discovery-breaks-install.md) | — | 工程/打包 |
| FM-054 | [合入工具拒绝功能分支中的有意删除](FM-054-merge-helper-rejects-intentional-branch-deletions.md) | — | 工程/集成 |

## 观察

- 带次分类（根因跨两层）的有 24 个：FM-002, FM-007, FM-008, FM-015, FM-016, FM-020, FM-026, FM-036, FM-037, FM-038, FM-043, FM-046, FM-050, FM-051, FM-052, FM-053, FM-058, FM-061, FM-066, FM-067, FM-068, FM-069, FM-071, FM-073。这些最值得人工复核归属。
- W 是最大的一类（12 个）；最近 11 个模式（FM-063 到 FM-073）里有 6 个落在 W，说明中期样本暴露的问题集中在“世界脚本与观测”。
- O（结构化输出，9 个）和 C（provider/缓存/成本，7 个）多为早期过夜迭代的产物，状态多是“候选待验证”，当前是否复发需要重新核验。
- E（实验方法）里的模式不是系统缺陷，而是结论可信度问题，建议在报告里单独列，不和缺陷混在一起统计。

## 已裁决的归属

以下 5 处按草案建议归属确认：FM-016 放 P（次 B）、FM-008 放 S（次 J）、FM-043 放 E（次 M）、FM-052/053 放 W（次 T/M）、FM-069 放 W（次 E）。

## 后续

- 新增失败模式时，先在本文选主分类（按根因所在的层），再写文件头的“分类”行并在 INDEX 里加一行。
- 可选：增加“状态”维度（已修复 / 候选待验证 / 历史未复核 / 根因未定位）做大类 × 状态汇总。

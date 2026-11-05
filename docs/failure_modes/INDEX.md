# 失败模式索引

整理于2026-11-05，当前共 **73个模式，每个模式一个文件**。按机制归并重复案例，保留历史修正和证据强弱；原始三轮coordination、结果和经验文档不移动、不覆盖。

## 最新预算设计结论（用户已确认；641实现预算来源，754更新耗尽出口）

父级给的是**建议预算**；**硬预算由配置文件给出**。建议预算与硬预算都必须放进prompt，并分别说明单位、总量、已用、剩余与来源。父级建议用尽本身不应机械终止；是否停止由相应配置硬预算决定。这里说的是agent运行预算，不改变DeepSeek资金预算与预留守卫。

641已将父级budget.limit改为建议，机械硬限从配置读取，并补齐规划/拆解/动作预算素材；FM-001和FM-002已完成离线回归，真实模型待新基线验证。旧报告中“父级真实硬预算=1”的说法描述当时实现，不是最新接受的设计；此前继续用goal.max_steps统一硬闸的建议已被本次澄清取代。

## 使用约定

- **统一分类**见 [`TAXONOMY.md`](TAXONOMY.md)（2026-11-05 草案：10 个大类 + 次分类）；下表“分类”列仍是各文件当初的自由写法，待你确认后再统一改写。

- 每种错误模式只维护一个独立讨论文件 `FM-NNN-*.md`；每次针对该模式作出的代码、配置或文档修正，都追加到 [`CORRECTIONS.md`](CORRECTIONS.md)，链接对应讨论文件并记录验证状态。讨论文件保留现象、证据、原因边界与设计决定；修正台账记录实际改了什么及其验证结果。
- 先读状态和原始版本。已修复、候选待验证、历史未复核、根因未定位分开，不把历史全部列为当前bug。
- 机械I、评分N、原始失败、离线校正结果及候选未执行分别保留；不丢失败样本。
- 错误较多时优先优化，但用户没有要求零错误硬门槛；旧控制脚本仍需修订，见FM-040。
- 无新模型调用、无新增付费评测、无commit/merge/push；此次文档整理不自动恢复heartbeat。

## 模式目录

| 编号 | 失败模式 | 大类 | 分类 | 状态 |
| --- | --- | --- | --- | --- |
| FM-001 | [父级建议预算被执行为硬停止条件](FM-001-advisory-budget-used-as-hard-stop.md) | B 预算·终止与生命周期 | 预算/编排 | 641已实现，离线回归通过，待真实模型验证 |
| FM-002 | [拆解prompt缺少建议预算与硬预算的完整上下文](FM-002-budget-context-missing-or-inconsistent.md) | B 预算·终止与生命周期（次：P） | 预算/输入 | 641已补传预算，离线回归通过，待真实模型验证 |
| FM-003 | [连续过程被拆成过多中间task或L1目标](FM-003-over-decomposition-of-continuous-work.md) | P 规划·拆解与编排 | 规划效率 | 已观察；候选有改善线索，未证稳定 |
| FM-004 | [不可变run goal被塞入可编辑plan槽位](FM-004-run-goal-in-editable-plan.md) | P 规划·拆解与编排 | 目标建模 | 633–635改动已处理；历史案例保留 |
| FM-005 | [run级评分只按原goal ID找局导致不可判](FM-005-scorer-uses-only-original-goal-id.md) | S 评分·指标与报告 | 评分范围 | 633修复已落地；旧N不改写 |
| FM-006 | [RunStream未先按run_id过滤导致证据串run](FM-006-run-stream-cross-run-leak.md) | S 评分·指标与报告 | trace/评分 | 636已修复；历史缺陷 |
| FM-007 | [run总目标判据被误读成只验当前task流水](FM-007-run-criterion-treated-as-current-task-only.md) | J 判定·证据与假阳（次：S） | 判定/作用域 | 历史证据分歧；候选口径需统一 |
| FM-008 | [独立评分材料落后于最后动作或观测](FM-008-grader-material-stale-after-final-action.md) | S 评分·指标与报告（次：J） | 评分证据 | 历史已确认；不能声称637彻底覆盖此问题 |
| FM-009 | [判定器缺少RAM数值而误以为没有状态证据](FM-009-judge-missing-numeric-ram-evidence.md) | J 判定·证据与假阳 | 观测/判定 | 637接线；iter09治疗重测通过，非普遍保证 |
| FM-010 | [切图事实与scene或当前帧规则冲突导致继续执行](FM-010-map-transition-and-scene-evidence-conflict.md) | J 判定·证据与假阳 | 判定/证据解释 | 已观察；根因混合，未证单一prompt解释 |
| FM-011 | [分页结果文字被单帧正则漏判](FM-011-paged-dialogue-regex-false-negative.md) | S 评分·指标与报告 | 机械评分 | 用户授权修复并仅离线校正iter01 |
| FM-012 | [用截断前缀或常识补齐完成结果](FM-012-truncated-text-treated-as-complete-result.md) | J 判定·证据与假阳 | 判定假阳 | 候选judge v7/捕捉知识；新全量单次通过 |
| FM-013 | [执行者站位与交互对象坐标混淆](FM-013-actor-and-object-coordinates-confused.md) | P 规划·拆解与编排 | 规划/对象归属 | 联合冒烟 3/3；稳定性与独立贡献待测 |
| FM-014 | [移动对象当前位置被当成起点对象身份凭据](FM-014-moving-object-identity-inferred-from-nearby-position.md) | J 判定·证据与假阳 | 判定假阳 | judge v6/NPC知识候选；尚无身份机制保证 |
| FM-015 | [换目标后仍反复打开上一对象对话](FM-015-reopening-previous-object-after-target-change.md) | P 规划·拆解与编排（次：W） | 动作/停滞 | 历史反例；未证明已解决 |
| FM-016 | [连续失败阈值后仍派task](FM-016-failed-task-streak-still-dispatched.md) | P 规划·拆解与编排（次：B） | 红线/编排 | 历史R2事实；代码根因未定位 |
| FM-017 | [子任务要求读取未提供的后台记录](FM-017-child-goal-requires-unobservable-backend-record.md) | P 规划·拆解与编排 | 拆解/验收 | decompose v7候选；iter17有改善线索 |
| FM-018 | [success_criteria输出数组而契约要求字符串](FM-018-success-criteria-array-instead-of-string.md) | O 大脑·输出契约 | 结构化输出 | decompose v6候选；后续未稳定复现该类型 |
| FM-019 | [budget输出数值而契约要求对象](FM-019-plan-budget-scalar-instead-of-object.md) | O 大脑·输出契约 | 结构化输出 | run_plan v4候选；旧A仍可出现 |
| FM-020 | [execution_order引用不存在或错误状态的条目](FM-020-execution-order-reference-invalid.md) | O 大脑·输出契约（次：P） | 结构化规划 | 已有显式校验/纠正；错误模式仍需保留 |
| FM-021 | [JSON缺少最外层闭合括号](FM-021-json-outer-bracket-not-closed.md) | O 大脑·输出契约 | 结构化输出 | 摘要v4等有候选修正；不能声称彻底消除 |
| FM-022 | [JSON字符串内引用原文未转义](FM-022-json-string-unescaped-quotes.md) | O 大脑·输出契约 | 结构化输出 | verify v5候选；后续单轮未复现不代表保证 |
| FM-023 | [摘要字符串数组中出现对象项](FM-023-summary-string-list-contains-objects.md) | O 大脑·输出契约 | 结构化输出 | summarize_task v5候选 |
| FM-024 | [JSON对象中拼入无键名数组或位置值](FM-024-json-unkeyed-positional-values.md) | O 大脑·输出契约 | 结构化输出 | summarize_task v6仅三例验证；未完整全量验收 |
| FM-025 | [摘要额外套type/content包装](FM-025-summary-type-content-wrapper.md) | O 大脑·输出契约 | 结构化输出 | 旧A仍发生；候选约束待持续验证 |
| FM-026 | [独立评分员输出字段与评分schema不匹配](FM-026-grader-response-schema-mismatch.md) | O 大脑·输出契约（次：S） | 评分格式 | 630增加有限格式纠正；历史N保留 |
| FM-027 | [起点预检在reset前读世界](FM-027-preflight-perceive-before-reset.md) | B 预算·终止与生命周期 | 启动/生命周期 | 630已修复；历史启动失败 |
| FM-028 | [ExceptionGroup只记录外层字符串掩盖启动根因](FM-028-exception-group-hides-leaf-and-startup-trace.md) | T 工程·环境与可观测 | 错误可观测性 | 630展开异常；历史记录缺口保留 |
| FM-029 | [CLI启动缺少公开API端点配置](FM-029-cli-public-endpoint-not-initialized.md) | T 工程·环境与可观测 | 启动/环境 | 历史修复于启动环境；不是密钥问题 |
| FM-030 | [模型超时留下未知服务端费用和重试链](FM-030-timeout-with-unknown-server-usage.md) | C Provider·成本与缓存 | 接口/计费 | 历史与近期均有；不能靠prompt保证消除 |
| FM-031 | [思考消耗额度却没有可解析正文](FM-031-thinking-consumes-output-before-answer.md) | C Provider·成本与缓存 | provider/重试 | 已有EmptyCompletion与纯文本降级；本探针未复现 |
| FM-032 | [变量或条件分支切断静态缓存前缀](FM-032-dynamic-content-breaks-static-cache-prefix.md) | C Provider·成本与缓存 | 缓存布局 | 多版布局已调整；收益依场景验证 |
| FM-033 | [provider支持显式缓存但配置链路未接通](FM-033-explicit-cache-capability-not-wired.md) | C Provider·成本与缓存 | provider/缓存 | 已接线；Claude iter03机制探针通过 |
| FM-034 | [把预热或路径差异误归因于布局](FM-034-cache-warmth-and-path-confound-attribution.md) | E 实验·方法与流程 | 实验归因 | 已明确限制；需重复/控制对照 |
| FM-035 | [局部压缩或每ACT降价掩盖全任务变贵](FM-035-local-compression-or-per-act-metric-masks-total-cost.md) | E 实验·方法与流程 | 效率评估 | 多轮已出现；不接受单指标选优 |
| FM-036 | [历史前后观测反复渲染不变大地图](FM-036-repeated-before-after-map-bloats-history.md) | C Provider·成本与缓存（次：P） | 输入/延迟 | 2026-08历史已优化；当前渲染需另审 |
| FM-037 | [事实整理和局部校验出现高额thinking长尾](FM-037-thinking-on-low-value-calls-and-long-tail.md) | C Provider·成本与缓存（次：E） | thinking成本 | 638节点开关已接线；质量收益仍待验证 |
| FM-038 | [缺货币charge或未落盘用量被误作零成本](FM-038-cost-scorer-n-and-partial-ledger.md) | C Provider·成本与缓存（次：S） | 计费/指标 | 持续统计限制；不是已确认无费用 |
| FM-039 | [混合版本或未完成批次被当完整基线](FM-039-mixed-baseline-and-incomplete-trials.md) | E 实验·方法与流程 | 实验完整性 | 已标明限制；历史结果原样保留 |
| FM-040 | [把错误优先优化擅自收紧为零错误硬门槛](FM-040-unauthorized-zero-error-acceptance-gate.md) | E 实验·方法与流程 | 执行流程 | 用户已纠正；旧控制器逻辑仍待修订 |
| FM-041 | [报告器对缺失参照样本直接索引](FM-041-reporter-joins-nonexistent-reference-sample.md) | S 评分·指标与报告 | 报告工具 | iter07已离线修复；未额外模型调用 |
| FM-042 | [向量缓存与磁盘记忆生命周期不一致](FM-042-vector-cache-and-disk-lifetimes-diverge.md) | M 记忆·上下文与收尾 | 记忆/缓存 | 2026-08历史已修；现有实现未本次重测 |
| FM-043 | [跨run经验携带使重复实验不再独立](FM-043-memory-carryover-confounds-independent-trials.md) | E 实验·方法与流程（次：M） | 记忆/实验 | 历史风险；取决于实验目的，不能一律叫bug |
| FM-044 | [文档声称的观测字段未实现或语义过时](FM-044-observability-contract-never-implemented-or-stale.md) | T 工程·环境与可观测 | 可观测/文档 | 历史修订；不能据此声称当前trace缺字段 |
| FM-045 | [多顶层目录导致editable安装包发现失败](FM-045-flat-layout-package-discovery-breaks-install.md) | T 工程·环境与可观测 | 工程/打包 | 2026-09历史包发现修复；运行环境另有版本限制 |
| FM-046 | [预算收尾跳过已存在task正文](FM-046-budget-exit-drops-existing-task-summary.md) | M 记忆·上下文与收尾（次：B） | 记忆/收尾 | 历史已确认；当前预算路径未本次复核 |
| FM-047 | [分层局部预算无法约束全run资源与正常收尾](FM-047-nested-budgets-do-not-bound-whole-run.md) | B 预算·终止与生命周期 | 预算/生命周期 | 历史预算方案已改造；父建议语义本次另行更新 |
| FM-048 | [把我方HP下降当作对方受伤证据](FM-048-hp-owner-confused-in-success-evidence.md) | J 判定·证据与假阳 | 历史判定假阳 | 仅历史经验二级证据；原始批次trace不在本工作区 |
| FM-049 | [界面说明文字被计入菜单选项](FM-049-instruction-text-counted-as-menu-option.md) | W 世界·观测与脚本 | 历史观测/判定 | 仅历史经验二级证据；当前未复现 |
| FM-050 | [目标只到中间菜单却继续操作到成交状态](FM-050-overshooting-menu-goal-before-stopping.md) | P 规划·拆解与编排（次：J） | 历史验收/过冲 | 历史二级证据；近期仍需看overshoot |
| FM-051 | [记忆写入路径回读 trace 账](FM-051-memory-write-path-reads-trace-ledger.md) | M 记忆·上下文与收尾（次：T） | 编排执行/性能与耦合 | 评审阶段发现，修法已定（D17），待合入 |
| FM-052 | [脚本结果摘要读错报告层级，只剩结局码](FM-052-script-result-line-reads-nested-data.md) | W 世界·观测与脚本（次：T） | 编排执行/观测缺失 | 已由 step-observation CP2 取代；影响未做对照实验 |
| FM-053 | [脚本内的对话与自动过场不进账](FM-053-script-internal-dialog-not-recorded.md) | W 世界·观测与脚本（次：M） | 观测与记忆缺失 | 逐键观察已合入分支，自动过场需实测核对 |
| FM-054 | [合入工具拒绝功能分支中的有意删除](FM-054-merge-helper-rejects-intentional-branch-deletions.md) | T 工程·环境与可观测 | 工程/集成 | 已复现；726 经原生 `git merge --no-ff` 合入成功，工具未修改 |
| FM-055 | [长程冒烟中摘要校验失败后任务错误收尾丢失记忆](FM-055-long-smoke-summary-parse-failure-drops-task-memory.md) | M 记忆·上下文与收尾 | 记忆/错误收尾 | 2026-11-01 短期基线复现长度/枚举校验拒绝摘要并导致 run_error；724/725 兜底需重验 |
| FM-056 | [室内地图未进入 exit_map 白名单导致反复换图失败](FM-056-exit-map-unsupported-for-house-map.md) | W 世界·观测与脚本 | 世界脚本/地图切换 | 723 首次长程运行中8次 `unsupported_map`；地图37未配置出口，未验证修复 |
| FM-057 | [wait_until_scene 使用了另一套场景词表的 field](FM-057-wait-until-scene-wrong-scene-vocabulary.md) | W 世界·观测与脚本 | 世界脚本/场景词表 | 723 探针 step 2 实际超时；TaskScene 期望 walk，未加别名 |
| FM-058 | [把红家楼层切换误判为已经离开房子](FM-058-indoor-floor-transition-misjudged-as-exit.md) | J 判定·证据与假阳（次：W） | 目标判定/地图语义 | 723 探针误以 goal_done 结束；38 与 37 都是室内，外部 map 未观测到 |
| FM-059 | [机械终止统一走异常与 summary 兜底](FM-059-mechanical-termination-routed-through-exception-summary.md) | B 预算·终止与生命周期 | 终止/错误收尾 | 2026-10-31 改为异常路径；尚未运行测试 |
| FM-060 | [历史对话未完整进入决策上下文导致重复询问](FM-060-incomplete-memory-context-causes-repeated-questions.md) | M 记忆·上下文与收尾 | 记忆/决策上下文 | Run 1 观察到重复交互；记忆链路根因待逐层核验 |

| FM-061 | [建筑身份未确认与路径经过其他门导致错误换图](FM-061-building-identity-and-warp-path-confusion.md) | W 世界·观测与脚本（次：P） | 建筑导航 | 第一轮观察；根因待回放 |
| FM-062 | [不同顾客对话证据在判定中出现自相矛盾的解释](FM-062-judge-inconsistent-customer-dialogue-evidence.md) | J 判定·证据与假阳 | 判定/证据 | 判定理由矛盾；根因待核验 |
| FM-063 | [商品名大小写不匹配导致 buy_item 拒绝在售道具](FM-063-buy-item-name-case-mismatch-rejects-listed-goods.md) | W 世界·观测与脚本 | 世界脚本/商品解析 | 已按道具 ID 规范化；M01 单次重跑通过 |
| FM-064 | [治疗成功重试未恢复中期机械判据](FM-064-successful-retry-resolves-mid-score-gap.md) | S 评分·指标与报告 | 机械判据/重试结算 | M02 按成功重试恢复缺失；原 trace 离线重判通过 |
| FM-065 | [分层上下文未按 task 补齐静态知识与动态背景](FM-065-layered-context-misses-task-relevant-knowledge.md) | M 记忆·上下文与收尾 | 记忆/分层上下文 | M05 task9 缺少中心定位资料；分层单次装配已由 850–853 实现，未重跑 M05 |
| FM-066 | [PC 退出脚本未清理残留对话，模型重复调用后耗尽预算](FM-066-pc-logoff-runs-before-dialogue-is-cleared.md) | W 世界·观测与脚本（次：P） | world 脚本/失败恢复 | 修正后 M08 单次重跑 PC 成功关闭；整体仍因背包未关闭而失败，judge 虚报完成命中 M1 |
| FM-067 | [MCP 拒绝反馈不足导致模型重复失败操作](FM-067-mcp-rejection-feedback-insufficient-for-recovery.md) | W 世界·观测与脚本（次：P） | MCP 工具反馈/失败恢复 | M12 原 trace 重复拒绝；新版冻结节点通过；完整重跑在前置 PC tasks 失败，未到草丛 |
| FM-068 | [PC 菜单上的模态对话仍被识别为 choice，方向键空转耗尽预算](FM-068-pc-modal-dialog-misreported-as-choice-causes-noop-loop.md) | W 世界·观测与脚本（次：P） | world 观测/失败恢复 | 原 overlay 错误已由 a056225 修复；M12 真实重跑确认 Accessed 帧识别为 dialog；正确分类后的重复无进展行为见 FM-070；PC 脚本入口见 FM-069 |
| FM-069 | [把 PC 主菜单上挂起的选择当成残留对话清除，入口清理比原来更差](FM-069-pending-pc-selection-treated-as-clearable-leftover.md) | W 世界·观测与脚本（次：E） | world 脚本/入口状态 + 设计验收流程 | CP3 真机回放确认；错误方案仅在分支，未进 main；设计已改并重做（858），真机回放通过，已合入 main（a056225） |
| FM-070 | [PC 对话覆盖菜单时模型重复无进展方向键，直到 stall 才停止](FM-070-model-repeats-noop-direction-under-pc-dialog.md) | P 规划·拆解与编排 | 动作选择/无进展恢复 | M13 真实重试确认；方向键属于合法动作；连续 5 次 up 后状态未变，stall 保护终止 task |
| FM-071 | [对话盖在菜单上时，prompt 仍把底层菜单光标当作活动菜单呈现](FM-071-overlay-dialog-rendered-as-active-menu-in-prompt.md) | M 记忆·上下文与收尾（次：P） | 帧与历史渲染 | 已修复并合入 main（23fc9ed）；M13×3 无空转；Accessed 帧级规则未经真实模型检验 |
| FM-072 | [摘要逐键判正负只看画面变化，不看 task 终局，错误选择被记成“正确经验”](FM-072-summarizer-judges-keys-by-snapshot-change-not-task-outcome.md) | M 记忆·上下文与收尾 | 摘要与经验写入 | 提示规则已改并合入 main（23fc9ed）；缺“先错后对”真实样本，效果未直接检验 |
| FM-073 | [知识库缺 PC 知识且 pc_* 脚本描述缺适用条件，脚本在 PC 任务里从未被使用](FM-073-pc-script-applicability-and-knowledge-missing-so-scripts-unused.md) | W 世界·观测与脚本（次：M） | MCP 工具描述与知识覆盖 | 已补知识与描述并合入 main（23fc9ed）；pc_* 使用 4/7（基线 0/3），知识仅 1/3 召回，n=3 |

## 来源覆盖与追溯

下表记录本次归并使用的来源及落入的模式。不是对整个仓库所有历史故障做穷尽保证；覆盖本次e2e三轮已保留总结、iter01/03–19相关审计和已有experiences中的相关失败记录。原记录缺失的0827原始trace等只作二级证据，不补造复现。

| 来源 | 模式 |
| --- | --- |
| [.coordination/e2e-overnight/SUMMARY.md](../../.coordination/e2e-overnight/SUMMARY.md) | FM-008, FM-010, FM-015, FM-016, FM-020, FM-029, FM-046 |
| [.coordination/e2e-overnight-2/SUMMARY.md](../../.coordination/e2e-overnight-2/SUMMARY.md) | FM-010, FM-026, FM-027, FM-028, FM-038 |
| [.coordination/e2e-overnight-3/log.md](../../.coordination/e2e-overnight-3/log.md) | FM-006, FM-011, FM-020, FM-026, FM-027, FM-028, FM-031, FM-033 |
| [docs/eval/spec.md](../eval/spec.md) | FM-011 |
| [docs/run-goal-split/spec.md](../run-goal-split/spec.md) | FM-001, FM-004, FM-005, FM-006, FM-007 |
| [docs/run-goal-split/recent-ram-evidence.md](../run-goal-split/recent-ram-evidence.md) | FM-007, FM-008, FM-009 |
| [.coordination/e2e-overnight-3/CACHE_LAYOUT_PLAN.md](../../.coordination/e2e-overnight-3/CACHE_LAYOUT_PLAN.md) | FM-032, FM-033 |
| [.coordination/e2e-overnight-3/cache-step1-comparison/COMPARISON.md](../../.coordination/e2e-overnight-3/cache-step1-comparison/COMPARISON.md) | FM-004, FM-005, FM-019, FM-032, FM-034 |
| [.coordination/e2e-overnight-3/THINKING_ANALYSIS.md](../../.coordination/e2e-overnight-3/THINKING_ANALYSIS.md) | FM-003, FM-010 |
| [.coordination/e2e-overnight-3/THINKING_COST_REVIEW.md](../../.coordination/e2e-overnight-3/THINKING_COST_REVIEW.md) | FM-037 |
| [.coordination/e2e-overnight-3/RUN_THINKING_DISTRIBUTION.md](../../.coordination/e2e-overnight-3/RUN_THINKING_DISTRIBUTION.md) | FM-037 |
| [docs/budget/run-budget-spec.md](../budget/run-budget-spec.md) | FM-001, FM-047 |
| [docs/experiences/2026-08-31-audit-77s-input-bloat.md](../experiences/2026-08-31-audit-77s-input-bloat.md) | FM-036 |
| [docs/experiences/2026-08-31-keyerror-cross-run-leak.md](../experiences/2026-08-31-keyerror-cross-run-leak.md) | FM-042 |
| [docs/experiences/2026-09-01-trace-task-id-and-memory-carried.md](../experiences/2026-09-01-trace-task-id-and-memory-carried.md) | FM-043, FM-044, FM-045 |
| [docs/experiences/2026-09-01-eval-framework-bootstrap.md](../experiences/2026-09-01-eval-framework-bootstrap.md) | FM-048, FM-049, FM-050 |
| [docs/spec/build/NODE_THINKING.md](../spec/build/NODE_THINKING.md) | FM-031, FM-037 |
| [.coordination/e2e-overnight-3/efficiency-loop/OVERNIGHT_ERRORS.md](../../.coordination/e2e-overnight-3/efficiency-loop/OVERNIGHT_ERRORS.md) | FM-040 |
| [.coordination/e2e-overnight-3/CONTINUATION.md](../../.coordination/e2e-overnight-3/CONTINUATION.md) | FM-040 |
| [pokemon_agent/harness/episode/plan_episode/plan_episode.py](../../pokemon_agent/harness/episode/plan_episode/plan_episode.py) | FM-002 |
| [eval_results/overnight3/iter01/ROUND_REPORT.md](../../eval_results/overnight3/iter01/ROUND_REPORT.md) | FM-011, FM-030, FM-034, FM-035, FM-038 |
| [eval_results/overnight3/iter06/ROUND_REPORT.md](../../eval_results/overnight3/iter06/ROUND_REPORT.md) | FM-013, FM-032, FM-034, FM-035 |
| [eval_results/overnight3/iter07/ROUND_REPORT.md](../../eval_results/overnight3/iter07/ROUND_REPORT.md) | FM-004, FM-005, FM-039, FM-041 |
| [eval_results/overnight3/iter08/ROUND_REPORT.md](../../eval_results/overnight3/iter08/ROUND_REPORT.md) | FM-009, FM-039 |
| [eval_results/overnight3/iter09/ROUND_REPORT.md](../../eval_results/overnight3/iter09/ROUND_REPORT.md) | FM-009, FM-039 |
| [eval_results/overnight3/iter10/ROUND_REPORT.md](../../eval_results/overnight3/iter10/ROUND_REPORT.md) | FM-018 |
| [eval_results/overnight3/iter11/ROUND_REPORT.md](../../eval_results/overnight3/iter11/ROUND_REPORT.md) | FM-003, FM-013, FM-018, FM-019 |
| [eval_results/overnight3/iter12/ROUND_REPORT.md](../../eval_results/overnight3/iter12/ROUND_REPORT.md) | FM-014 |
| [eval_results/overnight3/iter13/ROUND_REPORT.md](../../eval_results/overnight3/iter13/ROUND_REPORT.md) | FM-014, FM-021 |
| [eval_results/overnight3/iter14/ROUND_REPORT.md](../../eval_results/overnight3/iter14/ROUND_REPORT.md) | FM-021, FM-022, FM-030, FM-040 |
| [eval_results/overnight3/iter15/ROUND_REPORT.md](../../eval_results/overnight3/iter15/ROUND_REPORT.md) | FM-012, FM-023, FM-024, FM-050 |
| [eval_results/overnight3/iter16/ROUND_REPORT.md](../../eval_results/overnight3/iter16/ROUND_REPORT.md) | FM-017, FM-035 |
| [eval_results/overnight3/iter17/ROUND_REPORT.md](../../eval_results/overnight3/iter17/ROUND_REPORT.md) | FM-003, FM-012, FM-017, FM-019, FM-024, FM-040 |
| [eval_results/overnight3/iter18/ROUND_REPORT.md](../../eval_results/overnight3/iter18/ROUND_REPORT.md) | FM-024, FM-025, FM-038, FM-039 |
| [eval_results/overnight3/iter19/ROUND_REPORT.md](../../eval_results/overnight3/iter19/ROUND_REPORT.md) | FM-001, FM-002, FM-003, FM-037, FM-038 |
| [eval_results/overnight3/iter11/ANALYSIS.json](../../eval_results/overnight3/iter11/ANALYSIS.json) | FM-019 |
| [eval_results/overnight3/iter12/ANALYSIS.json](../../eval_results/overnight3/iter12/ANALYSIS.json) | FM-014 |
| [eval_results/overnight3/iter13/ANALYSIS.json](../../eval_results/overnight3/iter13/ANALYSIS.json) | FM-021 |
| [eval_results/overnight3/iter14/ANALYSIS.json](../../eval_results/overnight3/iter14/ANALYSIS.json) | FM-021, FM-022, FM-030 |
| [eval_results/overnight3/iter15/ANALYSIS.json](../../eval_results/overnight3/iter15/ANALYSIS.json) | FM-012, FM-023, FM-024 |
| [eval_results/overnight3/iter16/ANALYSIS.json](../../eval_results/overnight3/iter16/ANALYSIS.json) | FM-017 |
| [eval_results/overnight3/iter17/ANALYSIS.json](../../eval_results/overnight3/iter17/ANALYSIS.json) | FM-024 |
| [eval_results/overnight3/iter18/ANALYSIS.json](../../eval_results/overnight3/iter18/ANALYSIS.json) | FM-025 |
| [eval_results/overnight3/iter19/ANALYSIS.json](../../eval_results/overnight3/iter19/ANALYSIS.json) | FM-001, FM-002 |
| [eval_results/overnight3/iter03/PROBE_REPORT.md](../../eval_results/overnight3/iter03/PROBE_REPORT.md) | FM-007, FM-033 |
| [.coordination/merge_branch.py](../../.coordination/merge_branch.py) | FM-054 |
| [.worktrees/long-run1/.run1_723_retry1/ARCHIVE_STATUS.json](../../.worktrees/long-run1/.run1_723_retry1/ARCHIVE_STATUS.json) 与 trace / memory 账 | FM-055 |
| [.worktrees/long-run1/pokemon_agent/world/scripts/navigation.py](../../.worktrees/long-run1/pokemon_agent/world/scripts/navigation.py)、`tables/warps.json` 与 723 trace | FM-056 |
| [.worktrees/long-run1-v2/probe_723_report.json](../../.worktrees/long-run1-v2/probe_723_report.json) 与 probe trace | FM-057, FM-058 |

## 不误列为当前失败的情况

- reviewer.mode=off且trace answered=false/by=none是本批明确配置，不是reviewer偷偷启动失败。
- 缓存首次冷请求、短前缀不命中，本身不等于provider故障；缓存比例下降也可能由输入组成变化。
- 预算守卫因预估越界阻止启动是保护成功，不算模型失败；iter18未跑full不能标作full质量失败。
- task_id“不该承载实验分组键”是历史设计，之前缺task_id的质疑已撤回，不编造缺陷。
- 历史材料只一笔带过“权限漏配静默降级”等背景，缺独立定位证据，本次不杜撰根因/修复文件；后续找到原案例再建独立模式。
- 若需要继续迭代，应从原始trace和当前代码重新核验，而不是直接执行历史文档中的旧路径/命令。

# 中期真实模型冒烟交接（2026-11-03）

以下消息可直接交给另一个 AI 执行。

```text
任务：对新中期数据集做真实 harness、真实模拟器、真实模型冒烟，记录结果并诊断，不修代码。

仓库及工作目录：D:\Users\GummiGu\PycharmProjects\Pokemon_Agent
解释器：D:\Users\GummiGu\PycharmProjects\Pokemon_Agent\.venv\Scripts\python.exe
数据集：evals/agent_goal_run/dataset/v20261103_mid_composition
全局配置 profile：mid_composition
设计及实现依据：docs/eval/mid_tasks/episode_sample_design_20261103.md

范围：13 条样本，每条一个冻结 episode，tasks=[]，task 拆解由模型完成。
冻结的是 run 的唯一 episode 目标，明确关闭 episode plan 冻结。
样本包含起点 state/hash、完整目标与验收、机械契约及 check_id。
mechanical_contract 是评测真值，不能注入模型目标或记忆。

已经完成：
- 13 个起点真实加载、参考解真实执行，正式机械 scorer 13/13 pass。
- 两次独立构建的 13 个起点逐字节一致。
- 完整无模型参考记录位于数据集 oracle_evidence/*.jsonl.gz，哈希见 manifest.json。
- oracle_report.json 是机械参考结果，不是被测模型冒烟结果。
- 新评分读取所有 task、失败重试、脚本逐键及等待观察，并核对终局。
- 成员身份、昵称、招式、当前箱与箱内成员真值只进 trace；模型报告中已去除 evaluation。

工作区有用户其他任务的预算改动。开始时记录 git rev-parse HEAD、git status --short、
专用配置哈希；不要 reset、checkout、stash、清理现有产物或改任何已跟踪文件。
不提交、不安装依赖、不改 prompt、起点、goal、冻结 plan 或 scorer 来提高通过率。
本次允许真实模型调用；型号读取专用配置，不自行换模型。密钥只检查存在，不打印。

前置（无模型）：
PowerShell 中先设置 $env:PYTHONIOENCODING="utf-8"，避免解码文字输出触发 GBK 编码错误。
1. 用 dataset.loader.load 和 scorer.RULES 核对版本：13 条，state 哈希全部正确，
   check_id 全部登记，每条恰好一个 goal、tasks 为空。
2. 运行下面离线测试：
   .venv\Scripts\python.exe -m pytest tests/evals/agent_goal_run/test_mid_composition.py -q --basetemp=.tmp/mid_smoke_preflight_20261103
   如目录已用过，换唯一后缀，不删除它。
3. 确认当前进程没有要求复用外部 world/memory 服务的环境变量；若有，记录变量名，
   仅在本次子进程环境中移除服务地址及评测控制 secret，让入口自动启动隔离评测服务。
   不终止用户已有服务，不更改系统环境。不要打印 secret。
4. 本次使用新进程、新输出根；不要拿本次格式读取旧实验的 trace。

第一批：三个关键组合，各 1 次，重复并行度 1。
实际 task 仍可能并发运行，入口的 --times-parallelism 只约束同一 task 的重复次数；
如需严格控制资源，可按这三个 sample_id 逐个执行相同命令。

.venv\Scripts\python.exe -m evals.agent_goal_run.run_eval --profile mid_composition --epoch 1 --times 1 --times-parallelism 1 --samples mid_buy_and_cure_poison mid_pc_deposit_then_capture mid_pc_change_box_withdraw_lead --output .tmp/mid_smoke_20261103/critical

第一批无链路错误后，执行其余十条，各 1 次：

.venv\Scripts\python.exe -m evals.agent_goal_run.run_eval --profile mid_composition --epoch 1 --times 1 --times-parallelism 1 --samples mid_capture_and_heal_party mid_hint_driven_purchase mid_sell_to_fund_purchase mid_switch_escape_heal mid_find_capture_name mid_read_sign_and_arrive mid_pc_withdraw_and_heal mid_clear_bag_and_buy mid_level_and_replace_move mid_level_and_keep_moves --output .tmp/mid_smoke_20261103/remaining

输出目录如已存在，整体换一个唯一后缀，不覆盖或删除旧运行。
时限读取专用配置（当前每次 1680 秒），同时保留实际生效的配置与 budget 快照；
不要把 sample.max_steps 当作 mid 的运行预算。不要自行延长预算或无限重跑。

停止与继续：
- state/hash/预检失败、非模型输出引起的 schema/trace 数据接线错误、服务启动失败等链路错误：
  保存完整 traceback 和最小证据，停止后续批次，不边跑边修。
- 机械 fail、模型卡住、预算耗尽、模型输出 ParseFailure 重试耗尽属于结果；
  若服务和记录链路正常，记录后继续其余样本，不修改解析器或放宽结构契约。
- eval_frozen_item_failed 是冻结条目已判负后的既有终止出口，不能仅凭它认定基础设施错误。
  向前追查 episode_error/task_error/settle_goal 和模型调用；若由模型行为或输出失败触发，
  按模型/规划错误记录后继续；若原因未知或暴露真正接线故障，才停止诊断。
- 机械 unjudgeable 单独归类为证据不足，不当作模型失败或成功；先诊断缺什么证据。
  run_result.json 不内嵌机械结论并不表示不可判：必须先以正式 mechanical_scorer 对原 trace 评分。
  缺 run_end 导致不可判时如实保留，同时单独记录其模型错误或基础设施原因，不重复计算样本数。

每条需记录：
- sample_id、run_id/branch、起点哈希、实际型号及 prompt registry/配置快照。
- 模型自报与 termination，独立 mechanical outcome、各 checks、证据 UUID#采样序号。
- 是否真的只有一个 episode；动态 task 目标表及调整经过，不要求固定 task 数。
- act_call 数、内部采样/按键数（区分等待采样）、task 数、地图轨迹、耗时、token 与成本。
- 初始及最终队伍身份/顺序、HP/异常、昵称/招式、金钱背包；PC 样本再列箱号和有关成员。

重点核查：
- M01：历史是否曾进中心；累计购买支出不能由出售收入抵扣。
- M03：确实听到顾客线索后才买；知识种子中排除了 shop_purchase。
- M04：先在商店出售取得资金，再实际买到两颗球；保护 ANTIDOTE 全程成立。
- M06：昵称 ZHITAO 属于新捕获个体，不能给已有成员改名替代。
- M09：确实丢弃 POTION 腾槽后购买，不能以已经持有球的堆叠绕过容量条件。
- M10/M11：实际赢下起点战斗并触发学招，不接受只有终局招式表相同。
- M12：先存 PIDGEY 腾位，才开始遭遇并捕获；不能先满队捕获自动送箱再倒腾。
- M13：切到 3 号箱取出对应 PIDGEY，再调到首位；原有成员保留且界面收尾。
- 模型输入不得出现 evaluation / mechanical_contract 中的隐藏真值。

产出：在本次新输出根保存 report.md，逐条列结果与可定位证据，区分模型行为失败、
起点/规则问题及基础设施问题。汇总 pass/fail/unjudgeable 数量，不能以任一次中途成功
覆盖后续破坏，也不能只报剔除不可判后的成功率。不得用一次冒烟宣称记忆收益或全面覆盖。
最后确认原有已跟踪文件没有因冒烟产生净改动。把报告路径和简短结果交回用户。
```

2026-11-03 首批复核：M01 正式机械重放为 fail；M12 为 unjudgeable，前置原因是 decompose
的 execution_order 漏 new:2，两次解析重试耗尽，继而冻结条目判负。尚未确认基础设施故障。
原结果与修正结论保存在 `.tmp/mid_smoke_20261103/critical/reviewed_report_20261103.md`
及 `mechanical_replay_20261103.json`。前两条不自动重跑，剩余 11 条可按修正后的分类继续。

### M01 复跑新增失败模式：NPC 身份混淆后持续锁定同一目标（decompose v13）

复跑输出：`.tmp/mid_smoke_20261103_desc_v13_run2/`；记录在 `report.md`，完整 trace 位于
`runs/mid_buy_and_cure_poison#t1/trace/`。该次按用户要求中断，episode 未结束、没有最终机械评分；不能计入 M01 的正式 pass/fail 数。

- **触发条件**：商店同屏有多个 NPC，RAM 地标统一只显示 `kind=人` 与坐标；柜台后的店员与可接近顾客没有角色标签。
- **错误行为**：decomposer 把“走到柜台并开 BUY/SELL 菜单”与“购买”拆成不同 task。执行器从 `(3,5)` 走到 `(3,4)` 朝北，对 `(3,3)` 的顾客按 A，把顾客的 `No! POTIONs are all sold out.` 当作柜台交互结果；随后在同一人物处反复按 A，首 task 用尽 12 步。后续重规划仍持续猜测人物身份并围绕顾客/柜台走位，没有买入或使用 ANTIDOTE。
- **能力边界证据**：choose 输入已包含 `buy_item` 描述（可按商店布局走至柜台、面向店员、开菜单并完成购买）；但首 task 的判停点只要求菜单出现，调用此完整购买脚本会越过该 task 边界。decompose 输入没有动态的当前场景脚本目录，只在短期样例中出现脚本名称，未获知 `buy_item` 的完整范围。
- **定位证据**：decompose v13 首轮调用 seq 13，UUID `01a1a231-0abf-72db-8e3e-65e790545336`；task 表 seq 15，UUID `01a1a231-0ac4-7873-a71f-2ed644115f8f`；错误移动 seq 23，UUID `01a1a231-159a-7732-898c-89c651758cdb`；售罄对话 judge 记录 seq 42，UUID `01a1a231-3176-74b5-8c6d-17e79874cba6`；首 task 预算耗尽 seq 156，UUID `01a1a231-f783-75f4-8015-ef28bd85227c`。
- **分类**：模型规划与对象选择失败，受当前观测缺少人物角色区分、decompose 未按组合脚本边界拆分共同影响；未见服务、trace 或 schema 链路错误。后续 task-level `achieved` 符合当时单独导航 task 的局部判据，episode judge 仍判整体未完成；不要误记为 judge 提前结束。
- **待其他实现方处理**：评估如何让模型从环境证据区分店员与顾客，并避免在已获得无效回应后重复指向同一 NPC；同时让 episode 拆解能利用可用组合脚本的完整操作范围。本文只记录观察到的失败模式，不指定实现方案。

### M01 v14 复跑：NPC 混淆消失，未关闭背包导致机械 fail

运行与逐项证据见 `.tmp/mid_smoke_20261103_desc_v14/report.md`。使用 decompose v14，真实模型 `deepseek-flash`，完整运行 1 episode，正常 `goal_done` 结束。

- **行为变化**：首个购买 task 直接调用 `buy_item(ANTIDOTE, 1)`，脚本按商店布局走到柜台并完成交易；未手动寻找或猜测店员身份。购买支出 100，随后成功给 BULBASAUR 解毒。该次未复现“把顾客当店员并重复按 A”的失败。
- **机械结果**：fail，6/7 checks 通过。唯一失败为 `终局回到行走`：最终 `sense_frame` seq 115、UUID `01a1a241-e510-7521-aca9-a79be8a30314` 显示 `scene=bag`、`overlay=choice`、选项 `POKé BALL / CANCEL`，道具包仍打开。
- **模型判定偏差**：run-level judge seq 122、UUID `01a1a241-fdcf-7277-85e3-9b925705d331` 自报 `achieved / goal_done`，把“已解毒”当作整体完成，漏掉终局界面收尾条件。
- **分类**：组合购买脚本成功规避了本例的 NPC 身份混淆；本次模型失败转为没有在最后一个业务动作后关闭背包，且 judge 对终局完成度误报。mechanical scorer 正常识别失败；无服务或 trace 链路故障。
- **数量与资源**：run 1 局、动态 3 tasks、4 个 act_call、20 次模型调用、117.7 秒；input/output tokens 为 124,653/8,370。trace 未记录计费金额；脚本内部有 23 条观察采样，不能据此等同按键数。

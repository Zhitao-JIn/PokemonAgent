# 交接：记忆展开的决策参考与判定证据

日期：2026-11-02
状态：已启用统一 judge_success/v13 与 select_expansion/v2；本次只改提示词与记录类型标注，未新增读取节点或 judge 补证回环。

本次落地：三层使用同一份 judge 规则，摘要配合来源章结算解释历史结果，当前状态仍以当前观测核对；不因缺少完整操作过程而一律拒收摘要。selector 区分决策参考与判定核实，并明确目录、已展开 ID 和空选择的含义。既有 selector 调用仍面向背景，尚未新增 judge 前的本次执行证据展开调用；`fixed` / `progressive` 配置保持原值，不把提示词支持误写成流程已接通。判定仍只输出原有 decision/why，不请求自动补证。下一步应使用本文件列出的正反例做实际模型对照。

## 用户意图

用户希望重新审视 brain 参与记忆展开时的 prompt 和流程，区分两种目的：

1. **为 plan / choose 找参考**：从过往经验中找可借鉴的候选方案、动作线索、约束和失败教训，帮助当前决策。
2. **为 judge 找判据所需证据**：围绕本次目标和成功条件，找能证明或反驳目标完成的相关记录；证据不够时保留不确定性。

这里的“找判据”指寻找**用于核对既定成功条件的证据**，不表示让模型自行更改任务成功条件。用户明确要求 judge 的通用 prompt 不能针对 PC 样本特化。不要把候选经验当成本次执行事实，也不要把 episode/task 记忆的正文叙述当作机器事实。

## 触发案例

短期冻结样本 `script_pc_toss_item_and_log_off` 与 `script_pc_change_box_and_log_off` 在 v4 冒烟中，两次动作均实际完成：主体脚本返回成功，随后 `pc_log_off` 关闭 PC；task、episode 级 judge 判成功。run 级 judge 却认为主体操作的原始证据不足，返回 `continue`；冻结目标表已无可派条目，最终 `planning_exhausted`。这不是两个 task 的拆解问题：每条样本始终是一个冻结 task，task 内执行两次动作。

- 冒烟目录：`.tmp/smoke_pc_five_v4_20261102/`；五条各跑一次，评测报告三条通过、上述两条运行错误。五条 task 级 judge 在主体操作后均先判 `continue`，均完成 PC 关闭。
- 丢弃：原始 `act_call` 文件 `runs/script_pc_toss_item_and_log_off#t1/trace/01a19e2a-4e20-7caa-8c42-ede514021942.json`，脚本对账为 PC 中 POTION `1→0`，内部记录含 `Threw away POTION.`。run 级实际输入在 `.../trace/01a19e2a-e10d-7a43-9232-b40d66246987.json`。
- 切箱：原始 `act_call` 文件 `runs/script_pc_change_box_and_log_off#t1/trace/01a19e2c-79ad-7446-9932-39aa5f496914.json`，脚本对账 `BOX 1 → BOX 3`，内部步骤有光标到达并确认 BOX 3。run 级实际输入在 `.../trace/01a19e2d-0434-71fe-919b-c683f5dd314f.json`。
- 两次 run 级 judge 的 prompt 都含有 episode 蒸馏摘要，摘要文字分别提到丢弃结果和 BOX 3；judge 拒绝仅凭摘要当作原始证据。它没有拿到动作账中的完整脚本内部过程。丢弃案还把背包 `item_id=5` 误认作 POTION；`pokemon_agent/world/tables/items.json` 中 5 是 TOWN MAP，20 才是 POTION，且 PC 仓库数量不能从背包数量直接推出。
- 不要把“文本摘要提到结果”和“模型看到了机器原始证据”混为一谈；也不要把 judge 所说“历史没有此文字”当作字面事实：文字在其收到的摘要中出现过，只是未以独立原始账的形式提供。

## 当前代码事实

1. `pokemon_agent/harness/memory_reads.py::read_working_set` 对直属下一级做 `index → expand`，当前运行的工作集不经过模型选择：task 看本 task 的 act 记忆；episode 看本局 task 记忆；run 看本 run 的 episode 记忆。
2. run 的 `perceive/read_plan_context.py` 读取 episode 工作集，`run/review_and_judge/review_and_judge.py` 把它作为 `episode_memories` 交给 judge，同时附当前 observation、知识、run 背景和按本执行线选出的最近五次 RAM 观测。judge 没有在判定中按需展开下一级的接口。
3. `direct/brain_tool.py::collect_frames` 从 task / episode 记忆收集首末代表帧；这不是完整动作 trace。每个模型调用的真实 prompt、附图与输出可从 `judge_call` 账复核。
4. `memory_reads.py::read_background_with_directory` 面向背景，借助 selector 在目录中选择 ID，再用 memory `expand` 取记录；当前默认 `settings/default.json` 的 `memory_expansion` 是 `fixed`，可配 `progressive`。`_child_rows` 当前下钻 run→episode→task，并排除 act；它不是 judge 对本次判定证据的按需读取。调用 selector 也不意味着任意层原始动作已被展开。
5. `prompt/tasks/select_expansion/v1/prompt.md` 当前是通用目录选择提示；`SelectExpansionParams` / `BrainPort.select_expansion` 和 `memory_reads.py` 定义了 selector 实际能看到的字段、轮数和输出。先核对运行注册表和真实调用方，不要假定只改一段 prompt 就能让 judge 下钻或看到未提供的内容。
6. `EpisodeMemory` / `TaskMemory` 是蒸馏派生物；来源章和原始记录才用于需要为真的判断。trace 的 `act_call` 是这两例中可追溯的机器操作账；但如何暴露、筛选和传递证据要遵守层次及数据边界，不能让 memory 自己解释游戏事实。

## 期望讨论和设计的问题

- 明确选择何种用途：决策参考重视可迁移性、适用条件、正负例和成本；判定证据重视目标条件、执行线身份、时间顺序、原始来源、能支持或反驳什么及仍缺什么。两者可共享基础检索机制，但不应混成“有用就展开”。
- 判断是否需要独立用途标识、两套 prompt / schema、judge 前的证据准备节点或多轮交互；须先检查当前调用链和 LangGraph 三层结构，再提出具体方案，不假定 prompt 单独可解决数据未送达。
- 区分本次执行记录与跨 run 背景：经验是候选，不是本次发生过的事实；摘要可用于定位线索，不能单独替代事实账。选择器可以有目标相关性，但通用规则不能包含特定样本的 PC 解法。
- 证据读取需可追溯到 run / branch / episode / task / step 与原始事件，限定读取范围、顺序、轮数和数量；明确无证据、失败、预算耗尽的语义与 trace，不静默补造事实。
- 任务要求“此刻状态”与“曾经发生 / 前后变化”是不同类型的判据；需要明确使用当前观测、历史事件或前后记录各自能证明什么，避免将背包当作 PC 仓库。
- 遵守项目既有硬约束：无状态 brain；brain 不依赖 harness/world/memory/trace，协议归消费者，跨模块转换在 tool 层；每步有 trace；跨层 Pydantic；三层 LangGraph 调度，不以手写循环替代图；不写旧数据兼容分支。先核对 `AGENTS.md` 和设计文档。

## 建议验收素材

- 用两条已有 trace 构造 judge 输入对照：当前默认输入、补充可追溯机器证据后的输入；记录模型实际收到什么，不能用未来 trace 补造事前事实。
- 使用正反例：已操作但未关闭 PC、两项均完成、主体操作失败但退出成功、摘要声称成功但原始证据缺失 / 矛盾。通用测试还应覆盖非 PC 任务。
- 分开评估 plan/choose 的参考质量与 judge 的证据充分性、假阳/假阴、读取开销及 trace 完整性；不能因为 judge 分数提高就把派生摘要当作真值。
- v4 数据集为 `evals/agent_goal_run/dataset/v20261102_short_frozen_v4/`，由 v3 新建，五条只明确了操作结果与 PC 关闭终态，任务仍各一个；现有机械判据依然要求指定脚本序列。是否改为按可观察结果评分是另一个需要定案的问题，不要擅自改变。

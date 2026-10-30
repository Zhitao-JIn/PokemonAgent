# spec —— 700：渐进读取（select_expansion 的渐进实现、下钻、预算与终止、trace 账）

> 编号 700。每个任务一个 worktree；执行方不提交；删除由用户做。分支建议 `feat/progressive-select`，工作树 `.worktrees/progressive-select`。
> **本文取代旧版 spec（711 视图接口 + 700a/b/c 分阶段方案，已作废）。** 依据：`docs/progressive_memory/intent.md`（第三版）、`docs/memory_read_unify/intent.md`、`docs/memory_read_unify/spec_713a.md`、`spec_713b.md`。
> 前置：712b-Ⅰ、713a、713b 已合入——`index`、`expand`、`select_expansion` 接口与**固定实现**、`read_working_set`/`read_background`、三层读取迁移都已就位。本任务**只补渐进实现**，不改固定实现的任何行为。
> 本 spec 里的事实均由设计侧读代码核实；"待执行方核实"的项在对应检查点先核实，与此处不符就停下汇报。

## 一、目标

让 brain 在背景读取处**按需选择**要展开的记录：先看目录（每条记录的标题 `headline`、关键词 `keys`、摘要与层级关系），选出少量节点展开，必要时沿指针下钻到下一层，直到 task 层为止；原始事实只在 task 层。**固定策略仍是默认与兜底**：渐进找不回一次性线索也可接受，由最后的消融来量化。

只有三个**背景读取**会走渐进：run 的过往 run、episode 的同目标其他局、task 的同目标此前 task。各层的**工作集读取**永远是全读，不经选择。

## 二、决定

| 编号 | 决定 |
|---|---|
| D1 | **提示词**：新增任务 `select_expansion`（`pokemon_agent/prompt/tasks/select_expansion/`，`params.py` 与 `v1/assemble.py`，登记与激活方式、渲染网关沿用 `summarize_run`（`prompt/tasks/summarize_run/v7`）的写法与 `registry.json` 约定；旧版本不动）。输入：读取目的（`purpose`，按读取点给一句人话说明）、`situation`（见 D6）、目录条目（每条一行：`id`、`kind`、`goal`、`headline`、`keys`、完整 `summary`；目录摘要不截断）、已展开的 id、剩余轮数与每轮上限。输出严格 JSON：`{"expand": ["id", ...], "reason": "一行"}`。提示词要求：只能从目录里选 id；最多选每轮上限个；认为目前信息已够就返回空列表；`reason` 只用于审计。**提示词文本里不得出现任何具体游戏内容或任务答案**（人名、地名、物品名、路线一律不得出现，示例用抽象占位）；必须通过 `scripts/check_prompt_boundary.py` 的四条守卫与 `scripts/lint_prompt_generalization.py` |
| D2 | **渐进实现**（`brain/brain.py`）：`BrainLlmConfig.expansion == "progressive"` 时，`select_expansion` 渲染 D1 的提示词、调 `retrieve` 位置的 provider、解析并校验 JSON（`expand` 个数 ≤ 每轮上限，id 全部来自目录且不在已展开里，无重复），失败抛 brain 域的 `AttemptFailed` 一族异常（带这次的账），沿用 brain 现有的重试与失败归类。713b 里 `Brain` 构造期对 `"progressive"` 抛的 `NotImplementedError` 删除。固定实现与 `Selector` 对固定路径的"不走 `_attempt_loop`、不写调用账"**保持不变** |
| D3 | **`retrieve` 位置与配置**：`BrainLlmConfig` 新增 `retrieve: LinkSpec \| None`（`brain/interface/llm_config.py`）；配置 `models.retrieve`（`settings/schema/models.py` 与 `settings/default.json`；缺省时**沿用 `models.plan` 的型号与超参**，在配置读取层补缺省，不在 brain 里写死）；`brain/build_llm_providers.py` 与 `direct/node_brain_factory.py`、`BrainTool.build` 相应接线；`loop.memory_expansion` 现在接受 `"progressive"`；另新增 `loop.memory_expansion_max_rounds: int`（默认 2）与 `loop.memory_expansion_max_ids: int`（默认 2），写进 `LoopConfig` 与 `default.json`。**没有字符数或 token 数上限，也不截断** |
| D4 | **执行方桥识别**：`pokemon_agent/brain/providers.py` 的 `_executor_role()`（约第 1112–1114 行）里的方法名集合加入 `select_expansion`，使执行方桥（707）收到该方法的请求时能识别角色 |
| D5 | **`Selector` 的渐进路径**（`direct/brain_tool.py`）：配置为 `progressive` 时，`select_expansion` 走 `_attempt_loop("select_expansion", ...)`、渲染并盖章提示词版本、返回整条 `calls`（与 `summarize_run` 同一套），超时与重试耗尽按 `MaxRetriesExceeded`/`BudgetExhausted` 抛出由读取循环接住（见 D7）。新增 trace 账名 `SELECT_EXPANSION_CALL`（调用账，进 `MODEL_CALL_KINDS`；`direct/trace/{content,parse,render}.py` 与 `schemas/harness` 的 `TraceKind` 按 `SUMMARIZE_RUN_CALL` 的样子补齐渲染、解析与"账名 → 链路名"映射） |
| D6 | **`situation` 的装配**（2026-10-30 修订）：每层 `perceive` 在取到当前帧后，将 `observation` 与独立的 `RamReadout` 一并存入本层 context；task 的 `ram` 经 `close_step` 与当前 observation 一同转入 `task_ctx`。三处背景读取从这两类数据过滤固定白名单，生成文字传入 `read_background`。白名单：目标文本；地图编号 `place.map_id`；场景 `Facts.scene`；金钱 `RamReadout.money`；队伍每只的物种、等级、HP、最大 HP、状态（`RamReadout.party`）；是否战斗 `RamReadout.in_battle`。不使用地图坐标、朝向、地标、对话文字、选项、光标、覆盖层、背包、战斗细节、屏幕解码、业务视图、选单完整性。白名单写死在代码里，不接受临时增加字段。字段读不到则省略，不抛错。装配函数放 `harness/memory_reads.py`，三层共用。 |
| D7 | **渐进读取循环**（2026-10-30 修订，选项 a）：`harness/memory_reads.py` 的 `read_background` 新增参数 `descend: bool`、`max_rounds`、`max_ids`（取自配置）。**每圈都执行**：每层每圈在 `perceive` 中用当前帧的 situation 调一次选择，再 expand；不做"目录未变化则沿用"的优化（已由用户否决）。`descend=False` 时行为与 713b 完全相同。`descend=True`：单次背景读取内，每轮 expand 之后，对展开的 run、episode 行，用子 scope 取下层目录并并入（run→episode 行，episode→task 行，task 为叶子）；`max_rounds` 指**单次背景读取内的下钻轮数**，不是整局轮数。终止：目录无未展开行；选择器返回空列表；单次读取的轮数用完；累计两次失败（AttemptFailed 耗尽、非法 id、Deadline 耗尽）。任何终止都不抛，带着已展开内容继续。返回按目录出现顺序。模型开销的整体上限沿用现有的 advisory budget，不另设字符或 token 上限。 |
| D8 | **读取账**（只在 `descend=True`，即渐进策略下写；固定策略一律不写，保持 713b 的事件序列逐一不变）：新增 trace 账名 `READ_SELECTION`（每轮一条：`purpose`、`round`、目录行数、选中的 id、`reason`、来源 `progressive`）与 `READ_EXPANSION`（每次 `expand` 一条：id 列表、返回条数、`missing` 条数、返回正文总字符数——**仅用于审计，不据此截断**）；记入对应读取点所在层（run 或 episode）的 trace，`meta.source` 取读取函数名；`direct/trace/{content,parse,render}.py` 与 `TraceKind` 按现有 `READ_*` 账的写法补齐（严格解析模型 `extra="forbid"`） |
| D9 | **不展开到原始观察**：渐进读取最细到 task 的记录（含 `facts`）；`ActMemory` 不进渐进读取。**不改 `decide_action`**。**不动**工作集读取 |
| D10 | **失败不挡路**：`select_expansion` 的任何失败都不得让规划或派发失败（D7 的"不报错"）；`expand` 返回的 `missing` 视为库不一致，记一条 `READ_EXPANSION` 并跳过缺失的 id，不计入失败次数 |

## 三、检查点

| 检查点 | 内容 | 核对点 |
|---|---|---|
| CP0 核实 | 第五节核实项 | 与本 spec 事实一致 |
| CP1 配置与接线 | D3、D4、D5 的接线部分 | `models.retrieve` 缺省沿用 `plan`；`progressive` 能构造 `Brain` 与 `Selector` |
| CP2 提示词 | D1 | 四条守卫 `[ OK ]`、泛化 lint 通过；渲染结果有金标快照 |
| CP3 渐进实现与解析 | D2、D5 | 假 provider 脚本化 JSON 的单元测试通过；重试、失败归类与账齐全 |
| CP4 读取循环 | D6、D7、D8、D10 | 预算、终止、失败、下钻的合成测试通过；固定策略的 713b 金标仍通过 |
| CP5 trace 与收尾 | D5、D8 的 trace 部分 | `parse` 能解析新账；全量绿 |

## 四、允许范围

- `pokemon_agent/prompt/tasks/select_expansion/`（新）、`pokemon_agent/prompt/registry.json`（或项目现行的登记文件，以核实结果为准）、`pokemon_agent/prompt/__init__.py`（导出，若 `summarize_run` 有同类导出）
- `pokemon_agent/brain/{brain.py,providers.py,build_llm_providers.py}`、`pokemon_agent/brain/interface/{llm_config.py,__init__.py}`
- `pokemon_agent/direct/{brain_tool.py,node_brain_factory.py}`、`pokemon_agent/direct/trace/{content,parse,render}.py`
- `pokemon_agent/schemas/harness/`（`TraceKind` 新增两三个账名及导出）
- `pokemon_agent/settings/schema/{loop,models}.py`、`pokemon_agent/settings/default.json`、`evals/config.json`（`models.retrieve` 缺省沿用 `plan`，若评测配置需要显式写则只增这一项）
- `pokemon_agent/harness/memory_reads.py`；三层 `perceive` 里调用 `read_background` 的位置（`harness/run/perceive/read_plan_context.py`、`harness/episode/perceive/retrieve_episode_index.py`、`harness/task/perceive/retrieve_task_background.py`），只改传参（`descend`、预算、`situation`）
- 依赖上述的测试、夹具与新增测试
- `CHANGELOG.md`

不改：`docs/`（除本 spec 与 `intent.md`）、固定实现的任何行为、`index`/`expand` 服务端（713a）、工作集读取、数据集与冻结种子、`decide_action`、评测执行。

## 五、待执行方先核实（动手前必须核）

1. 713b 已合入：`git grep -n "select_expansion" -- pokemon_agent` 能看到 `BrainPort`、`Brain`、`Selector`；`git grep -n "def read_background"`；没有就停下汇报。
2. 提示词任务的登记方式：`pokemon_agent/prompt/` 下 `summarize_run` 的目录结构、`registry.json`（或等价文件）、`PromptGateway.render` 的调用点；贴出，并按它新增 `select_expansion`。
3. `scripts/check_prompt_boundary.py --root .` 与 `scripts/lint_prompt_generalization.py` 的现状输出（起点必须全 `[ OK ]`）。
4. `settings/schema/models.py` 里 `plan` 位置的字段与 `default.json` 的写法，确认"缺省沿用 plan"在配置读取层怎么补（如已有同类缺省机制就沿用）。
5. 各层 `perceive` 分别持有 `Observation`/`TaskObservation` 与 `RamReadout`；地图编号来自 `observation.place.map_id`，场景统一来自 `observation.facts.scene`，金钱、队伍与战斗标志来自 RAM。task 专有场合字段不作为 situation 来源；背包字段不进入 situation。坐标、朝向、画面文字等字段不进入 situation。
6. `direct/trace/render.py` 里 `TraceKind.SUMMARIZE_RUN_CALL: "summarize_run"` 一类的映射表与 `MODEL_CALL_KINDS` 的构造：新账名要补进哪几处。
7. 全量基线**先跑**，必须全绿再动手。

## 六、测试要求

不调用真实模型，不启动模拟器。假 provider 用脚本化的 JSON 回复。

- `select_expansion` 渐进实现：合法选择；返回目录外 id、重复 id、超每轮上限、非 JSON、缺字段各一例，走 brain 现有失败归类与重试；提示词渲染的金标快照（同一输入渲染字符串逐字固定）。
- 读取循环（用脚本化假选择器与假 memory 端口，端口基于内存里的一小棵记录树）：① 一轮选 2 个 run → 下一轮从其子 episode 里选 → 到 task 为止；② 连续一轮返回空即停；③ 轮数用完即停；④ 累计两次失败即停且不抛；⑤ `Deadline` 耗尽即停；⑥ `expand` 的 `missing` 被跳过、不计失败；⑦ 返回顺序按目录出现顺序；⑧ `descend=False` 时与 713b 行为一致（复用 713b 的金标）。
- 账：渐进策略下每轮写一条 `READ_SELECTION`、每次 `expand` 写一条 `READ_EXPANSION`，字段齐全且 `parse` 能读成严格模型；固定策略下**不写**这两种账（用 713b 的事件序列断言）。
- `situation`：三层各一例，字段缺失时省略不抛；不含帧、不含路线。
- 配置：`models.retrieve` 缺省沿用 `models.plan`；`loop.memory_expansion` 取非法值被拒绝；`progressive` 能完成装配。
- 执行方桥：`_executor_role()` 对 `select_expansion` 返回非 `unknown` 的角色。

## 七、验收

- 全量基线先取（以实测为准，`failures=0`、`errors=0`、`skipped=72`）；最终同口径；**现有断言一条都不改**；713b 的金标仍通过。
- 守卫四条 `[ OK ]`；泛化 lint 通过；ruff 三项；两种 `git diff --stat` 逐行一致；`CHANGELOG.md` 顶部新增 700 条目（五段），"影响面"写明新增配置项、新增 trace 账名、新增提示词任务与版本。
- 汇报含：核实项结论；提示词全文（新增，供设计侧审查泄露）；D7 的终止条件各自对应的测试；`situation` 各字段的来源表；"需要用户删除"清单。

## 八、停止条件

遇到下列任一情形停下汇报，不要重试、不要绕过：改动超出允许范围；起点不是全绿或守卫不 `[ OK ]`；713b 未合入；需要改固定实现或工作集读取的行为；提示词需要写入任何具体游戏内容才能工作；需要新增字符或 token 上限；需要执行被禁止的 git 命令；任何真实模型调用。

## 九、评测口径（执行**不在**本任务，由用户定时间；DeepSeek 计量一次只允许一件事占用）

消融：同一份任务二样本，固定策略与渐进策略各用各自冻结的种子（710 两种策略一起冻）对照。指标：成败、到目标地点的步数、检索命中（展开结果里是否含与任务二关键信息相关的 `facts`，按机械判据）、每个背景读取点的展开轮数与展开条数、`READ_EXPANSION` 的返回字符数与 token、错误展开率（展开了与目标无关的节点的比例）。固定策略是兜底，渐进不如固定也是可接受的结论。

## 十、不做

不改固定实现与工作集读取；不引入字符或 token 上限；不展开到原始观察；不改写入格式（若消融证明 `headline`/`keys` 不够用，那是单独立项，会使种子重冻）；不做知识库的渐进展开；不跑评测；不做独立的 memoryer 进程，不用 pydantic-ai。

## 十一、situation 字段判据（2026-10-30 确定，以后增删字段按此执行）

判据只有两条，按顺序判断：

1. **硬约束：不泄露答案**。字段若会直接给出答案或操作（对话原文、选项文字、物品或地标位置、路线或朝向），不论对选择多有用，都不进入 situation。这是提示词边界的要求，不是效率问题。
2. **有效性**：字段是否会让 brain 做出更有效实现目标的展开。反映进度、资源、健康、当前行为模式的字段取；体量大且与展开无关的不取。

坐标按判据 2 不取（变化快、区分度低、会暴露路线）。

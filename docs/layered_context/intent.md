# intent —— 分层静态检索与动态上下文增量归并

> 流程位置：intent.md（已确认）→ spec.md → plan.md → 实现与对照验证
> 状态：已确认（2026-11-04）

## 一、一句话意图

Run、episode、task 各自只在本层作用域建立一次静态 knowledge/background 上下文；执行过程中把新产生的动态记录增量并入状态，避免每轮反复 index、expand 和重新选择旧背景。

## 二、为什么

M05 的 task9 上下文包含局部地图和前序寻路 task 的失败摘要，却没有中心位置或正确出口信息。episode 级 knowledge query 按整局目标检索，返回一般移动/遇敌资料，没有命中宝可梦中心地图连接知识。另一方面，当前多层 perceive 会反复读取累积工作集：run 每次 perceive 重读本 run 的 EpisodeMemory 并重新筛选过往 RunMemory；episode 每次 perceive 重读本 episode 的 TaskMemory、重筛其他 EpisodeMemory；task 每步 perceive 重读当前 task 的全部 ActMemory。背景筛选在存在候选时还可能调用 selector 模型。

静态知识与动态历史混在重复读取路径里，导致检索目标太宽、候选反复展开，并让本层刚产生的信息必须经存储层再读回来。

## 三、信息分类

- **静态 knowledge**：跨本次执行仍成立的机制和地图事实，例如地图连接、中心所在地图、入口与护士柜台交互方式。每层用自己的目标与初始观测检索一次；必须保留来源和适用地图/场景。
- **静态 background index**：进入本层前已有的同作用域历史目录及所选详情。Run 读取其他 run 背景；episode 读取可用于本目标的历史 episode/task 背景；task 读取同目标的历史 task 背景。每个作用域只做一次 index、selection 与必要的 expand。
- **动态 working set**：本次运行中新产生的事实。Run 增量吸收 EpisodeOutput；episode 增量吸收 TaskOutput/TaskMemory；task 增量吸收每次 action 的 ActMemory。不得每轮重新查询并 expand 已在本层状态中的全部记录。
- **当前观测**：每层仍按现有约定在 perceive 取新帧。实时位置、场景、RAM 和局部地图始终以当前观测为准；静态知识和历史背景不能覆盖它。

地图位置要区分：中心坐标、地图连接是静态事实；本次已走过的格子、尝试过的出口与返回码是动态事实。

## 四、逐层修法

### Run 层

1. 首次 perceive 取帧后，按 run goal 检索一次 run-scoped knowledge。
2. 首次 perceive 读取一次既有 RunMemory 背景目录，调用 selector/expand 仅对选中的历史记录展开一次。
3. 首次装载本 run 的历史 EpisodeMemory；后续 episode 结束时从本次 EpisodeOutput 增量追加，不再对 `run_id` 重做 index+expand。
4. 后续 perceive 只刷新当前世界观测并合并刚结束 episode 的结果；静态背景沿用。

### Episode 层

1. 首次 perceive 取帧后，按 episode goal 检索一次 episode-scoped knowledge，供本层判断和拆解。
2. 首次读取本 episode 的既有 TaskMemory，并读取一次适用的历史 episode/task 背景目录，选择并展开一次。
3. 每个 task 结算后，直接从 pending TaskOutput/已写入的 TaskMemory 摘要增量更新 working set；不在每圈重新 index+expand 全部 TaskMemory。
4. scene 变化或 task 失败不自动重查静态 knowledge；如需刷新，应由明确的失效条件触发并记录原因，不回到无界的每圈检索。

### Task 层

1. task 开始后的首次 perceive 取帧，按当前 task goal + 当前 observation 检索一次 task-scoped knowledge。该 query 可比 episode query 更具体（例如“从 ROUTE_1 哪个出口去 Viridian City 宝可梦中心”）。
2. 首次读取一次同 episode、同 task goal 的历史 TaskMemory 目录，由 selector 选择并展开；后续 action step 沿用，不重复 selection/expand。
3. 每次动作的结果与新 ActMemory 直接增量加入 task working set；perceive 仍取新观测，但不再 index+expand 当前 task 全部 ActMemory。
4. task prompt 同时呈现 task knowledge、静态背景目录/已展开详情、动态 task working set，并明确来源与时间；当前状态始终来自新鲜观测。

## 五、成本目标

- 旧背景详情每层作用域最多展开一次；模型 selector 不因同一批候选在每个 loop 重复调用。
- 新产生的 ActMemory、TaskMemory、EpisodeMemory 通过子层结果增量传递，不为读回刚写入的数据反复调用 memory index/expand。
- Knowledge recall 每层作用域只调用一次；其是否触发 embedding/reranker 模型由 provider 配置决定，不预设为零成本。
- 每个 task 新增一份目标更具体的 knowledge 素材，可能增加 prompt token；必须记录 selector 调用数、memory index/expand 次数、recall 次数和各层 prompt token，比较旧/新方案。

目标是降低重复 expand 和 selector 开销，同时提高 task 相关静态事实的召回，不承诺每类调用数都下降。

## 六、约束与不做

- 不把动态失败经验写成跨 run 静态 knowledge；事实存储的分类由来源与生命周期决定，不由语言相似度决定。
- 不让历史位置、摘要或 knowledge 覆盖当前 RAM/观测。
- 不在每个 action step 重查 knowledge、背景索引或展开历史目录。
- 不删除现有 trace；新增/变更的读取必须有明确 trace 账，能核对每层查询次数、候选、展开 ID 与增量来源。
- 不在本 intent 阶段修改代码、记忆数据、prompt 活动版本或冻结样本。

## 七、验收方向与待定项

- M05 task9 的 task-scoped query 能检索到含适用地图来源的中心位置/地图连接 knowledge，并把它放进 choose prompt。
- task1…N 的历史 background 只对每个 task scope 做一次 selection/expand；episode/run 既有背景也只在各自 scope 首次装配。
- 同一执行中新产生的 ActMemory、TaskMemory、EpisodeMemory 能增量进入父层 working set；不会漏掉已结算结果，也不会重复计数。
- trace 可证明每层 knowledge recall 和静态 background selection/expand 的次数；工作集不再每圈执行全量 index+expand。
- 选取含多 task、scene 变化和失败重试的样本做离线/合成回归，再对 M05 做单变量模型对照；同时报告成功条件、selector 模型调用、memory I/O 和 prompt token 变化。

后续 spec 需要定：三层状态载体中静态上下文的生命周期字段；selector 是否采用全量目录一次选择或分批但只扩一次；working set 增量传递的 Pydantic 交界契约；knowledge 的地图适用 metadata 与 query 构造；失败/重开 task 时静态 task context 是否重新初始化。

# 短期评测：Task 内重复运行与内存评分输入

## 目的

将短期端到端评测改为：一个样本对应一个 Inspect task；该 task 的 solver 执行配置的 `times=k` 次独立游戏运行；solver 把 k 条结构化结果放入当前 task 的 Inspect 状态；scorer 一次读取并聚合这 k 条结果。scorer 不读取 run 目录、trace 文件或 `.eval` 文件。

本文件定义短期评测的运行与评分契约。实现使用 Inspect AI 的 task-local `StoreModel` 通道；定向测试验证 scorer 只从该内存通道接收结果。

## 术语与运行单位

- **task**：数据集中的一个样本目标。一个 Inspect sample/task 只对应一个 `sample_id`。
- **time**：同一个 task 内的一次独立游戏运行。`times=k` 表示 solver 为该 task 产生 k 条运行结果。
- **epoch**：整套选中 task 集合的一轮评测。短期基线有 20 个 task、3 个 epoch；每个 epoch 内每个 task 都运行 `times=3` 次。
- **run**：一次 time 对应的 Pokemon Agent 执行，有独立 `run_id`、工作目录、模拟器进程、trace 和 memory 副本。

因此三轮基线共有 3 个 epoch、每个 epoch 20 个 task；每个 task 有 3 个 time，每轮共 60 个 run，三轮共 180 个 run。`times` 与 `epochs` 是两个不同配置维度，不能再用 Inspect 的 `epochs=k` 表示 task 内重复。

## 目标数据流

```text
一次 epoch 的 Inspect eval（20 个 task）
  └─ 每个 task 调用一次 solver
       ├─ solver 并行调度 times=1..k 的独立 run，受 solver 自己的并发上限约束
       ├─ 收齐成功、失败、异常、超时、无效或缺失的每次运行结果
       └─ 将 TaskRunBundle 写入当前 task 的结构化状态
            └─ scorer 单次读取 TaskRunBundle，直接算 task 级结果与指标
```

Inspect 的 sample/epoch 调度负责整套 task 集合与 epoch；solver 负责单个 task 内 time 的调度及并发。task 内并发不能通过把 `times` 设置为 Inspect epochs、增加 Inspect sample 数或提高 Inspect 的全局连接数来实现。

## 结构化结果契约

solver 必须为每个 task 产生一个 `TaskRunBundle`，包含 `sample_id`、配置的 `times`、实际收集到的各次结果以及覆盖情况。建议使用 Pydantic 模型，并通过 Inspect 当前受支持的 task-local `TaskState.store`/`StoreModel` 通道传递；scorer 从传入的 `TaskState` 读取该对象，不从文件系统恢复它。

每个 time 对应一个 `RunAttemptResult`，至少包含：

- `time_index`：1 到 k 的稳定序号。
- `run_id`：本次独立运行的标识。
- `invalid` / `error`：worker 的无效起点、运行异常或结果收集错误；超时用固定状态值记录。
- 原始 `run_result` 与类型化 `TraceEvent`：作为机械判据、红线和效率测量的输入证据。
- `work_dir`：仅供报告和人工复核定位；scorer 不得从中打开文件。
- scorer 根据上述证据计算 `run_status`、机械 `success`、`redline_violation` 和数值指标；缺证据时用 `null`，不得补零或推算。
- `work_dir` / trace 路径等审计引用可保留，但只能供报告与人工复核使用，scorer 不得据此打开文件。

`TaskRunBundle` 必须保留 k 个预期位置。某次 worker 崩溃、超时或没有产物时，也要在该位置生成带对应状态的结果；不能静默缩短列表。若 solver 因自身取消而无法生成结果，bundle 需明确标出缺失的 time index。

## solver 契约

1. 每个 Inspect task 调用 solver 一次；solver 为该 `sample_id` 生成恰好 k 个 time 槽位。
2. solver 拥有 task 内并发策略。并发上限是显式配置，范围为 `1..k`；达到上限时排队，不得无界创建 worker。基线可以将上限设为 3。
3. 各 time 相互隔离：独立 `run_id`、工作目录、模拟器与服务实例、memory 初始副本、trace 根和预算计时。不得共享可变 memory 或模拟器状态。
4. 单次 run 的 timeout、运行异常或无效起点转成该 time 的结构化结果并继续收集其它 time；一个 time 失败不取消同 task 其它 time。系统级取消/评测进程崩溃按外层评测失败处理。
5. 等所有 time 进入终态后，solver 将完整 `TaskRunBundle` 写入 task-local 状态，再返回给 Inspect。task 完成前 scorer 不应启动。
6. 运行产物照常保存，用于审计、复现与 trace 浏览。保存成功与否不能改变已经采集到的结构化评分输入；若评分所需证据缺失，应将对应结果标为 `unknown` 或 `invalid`，而不是让 scorer 去读落盘文件补齐。

## scorer 契约与指标口径

scorer 对一个 `TaskRunBundle` 调用一次，直接使用 bundle 内的 k 条结果：

- **pass@k**：本 task 至少有一个 `run_status=ok` 且 `success=true` 的 time，则 task 通过；否则不通过。`error`、`timeout`、`invalid`、`unknown`、缺失结果均不算通过。
- **pass^k**：本 task 的 k 个 time 全部 `run_status=ok` 且 `success=true` 才通过；任一失败、unknown、error、timeout、invalid 或缺失 time 都算未通过。按完整配置 task 集合宏平均，并报告通过 task 数。
- **最终判定一致率**：逐 time 比较最后一条 run 层 `judge_success` 的二元结论与机械判据 pass/fail；仅两者都可判的 time 进入一致率分母，同时报告可比较数与其占预期 time 总数的覆盖率。任一方不可判时不计作分歧。
- **task 的最终机械结果**：保持现有 pass@k 口径；红线单独统计，不自动改写 pass，除非另有明确判据变更。
- **状态计数**：分别统计 k 次运行的 `error`、`timeout`、`invalid`、`unknown` 与缺失数。
- **红线**：分别统计本 task 触线次数及是否至少一次触线；不可评估状态不计作未触线。
- **数值指标**：先对该 task 的有效 time 取均值，缺失测量不视为 0。跨 task 汇总时，每个 task 等权，另可报告 run 等权均值作为并列诊断值。
- **证据**：分数 metadata 可包含 task 级摘要和 run 引用，供 Inspect 报告展示；判分过程本身只消费 `TaskRunBundle`。

跨 task 的 round-level pass@k 与 pass^k 分别是每个 task 对应布尔值的宏平均，分母为本 epoch 配置的完整 task 集合。判定一致率按可比较的 run/time 对汇总。三轮 epoch 的跨轮均值、样本标准差与极差由只读 round 汇总器计算；汇总器读 Inspect 输出用于报告，不参与单个 task 的判分。

## runner 与配置

- `times`：一个 task 内的独立运行数 k。
- `epochs`：完整 task 集合重复评测的轮数；基线配置为 3。
- `times_parallelism`：solver 内 task-local 并发上限，基线目标值为 3。
- 每个 epoch 启动一次覆盖完整选中样本集的 Inspect eval，Inspect task `epochs` 固定为 1。runner 以 epoch 序号命名该轮输出；三轮日志分别输入只读汇总器。
- 若运行单 task 冒烟，可只选择一个样本并设置 `times`，仍走相同 solver→bundle→scorer 路径。

## 验收要求

不调用真实模型的测试至少覆盖：

1. k 个独立 run 结果被同一个 task-local bundle 收集，scorer 单次收到完整 bundle。
2. task 内并发不超过 `times_parallelism`，且每个 time 的 run ID / 工作目录 / 隔离依赖互不相同。
3. 有一个成功 time 时 pass@k 为通过；全部失败时不通过。
4. error、timeout、invalid、unknown 和缺失 time 均不算 pass，并分别计数；一个 time 异常不阻断其它 time。
5. 红线与 pass 分开统计；数值均值只使用有测量值的 time。
6. scorer 不访问 `Path`、trace backend、run JSON、trace JSON 或 `.eval` 文件；通过替身文件访问器设为立即报错，仍可完成评分。
7. runner 一次 epoch 对完整 task 集合只建立一份 task 数据集，Inspect epochs 为 1；三 epoch 由 runner/基线编排层控制。

## 当前实现与迁移边界

当前实现由 `run_eval.py` 为一个 epoch 建立完整 Inspect 数据集，Inspect task `epochs=1`；每个 task 的 `run_k_solver` 并行执行配置的 times，将事件收进 `TaskRunBundle`；`e2e_scorer` 与可选 grader 从当前 task 的 store 读取该 bundle。run 产物仍落盘用于审计，评分路径不读取这些文件。

第一轮既有产物属于旧执行结构下的历史基线，保留原目录与逐 run 证据。新结构产物使用新的唯一输出目录；只读汇总器可以读取旧日志用于历史比较，但它不参与单个 task 的判分。

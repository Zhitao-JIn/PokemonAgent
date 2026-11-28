# 配置合并说明（根目录 `config.json`）

状态：已实施，语义变化已由用户确认接受（2026-11-03）。本文只描述现状与变化，不含修订历史。

## 一、结构

Pokemon 人工维护的运行配置只有一个文件：仓库根目录 `config.json`。运行时覆盖文件（`load_config(overlays)` 的叠加层、评测写出的 `run_config.json`）按深合并规则叠在它之上，合并结果落成配置快照。

Memlab 是独立服务，使用自己的根目录 YAML 配置，不并入 Pokemon `AppConfig`。PC0 的基线配置是 `memlab_service.yaml`；1007 为索引深度与索引注入实验提供 `memlab_service.index4.yaml`、`memlab_service.index4.inject_index.yaml`。`evals.memory_select` 的 `trial` / `full` 通过 `--memlab-config PATH` 选择其一，缺省使用基线文件；相对路径从当前 worktree 根解析。评测只改写 `.tmp/pc0/` 内派生文件中的单次花费限额，并在报告中记源文件名、SHA-256 及相关 Memlab 参数。配置源保持只读。

这项归置只覆盖 Pokemon 与 Memlab 的运行、评测配置。CI 工作流、`pyproject.toml`、prompt 注册表及历史实验记录仍由各自原位置管理。

| 顶层键 | 内容 | 取代的旧文件 |
| --- | --- | --- |
| `run` / `models` / `retry` / `loop` / `budget` / `memory` / `review` / `trace` / `paths` / `services` / `debug` | 全局运行策略；`action_limits` 已删除 | `pokemon_agent/settings/default.json` |
| `prompt` | 只有 `registry`：prompt 注册表文件的路径 | 见第二节 |
| `eval.default_profile`、`eval.profiles.{short,mid,long,mid_composition}` | 4 个 eval 档位，用 `--profile` 选择 | `evals/config.json`、`config_short.json`、`config_mid.json`、`config_long.json`、`config_mid_composition.json` |
| `eval.experiments.{attic_exit,run1_seed}` | 实验入口各自的 `probe` 与 `app`（对全局配置的覆盖） | `experiment/attic_exit/config.json`、`experiment/run1_seed/seed_run1.json` |

密钥仍只来自环境变量 / `.env`；运行时覆盖、运行快照是生成物；数据集与游戏数据不属于运行配置。

## 二、prompt 由注册表控制，配置只指向注册表

- 每个任务 / 片段当前生效哪个版本，**只由注册表文件决定**：`pokemon_agent/prompt/registry.json`（`{"tasks": {"<任务>": {"active": "<版本>"}}}`）。
- `config.json` 的必填 `prompt.registry` 只是这份注册表的位置（相对仓库根），**不直接控制任何版本**。基础配置写 `pokemon_agent/prompt/registry.json`。
- 不再有命名变体（原 `prompt.profiles`、`@combined` 之类的选择写法、`evals/agent_goal_run/prompt_registry/*.json` 四个变体文件已移除）。需要对比两个版本时，直接改注册表里的 `active`，用 git 记录差异。
- 如确需让某次评测临时指向另一份注册表，可用运行时覆盖把 `prompt.registry` 改成别的路径（评测的 `--prompt-registry` 即走这条），这仍是"指向"，不是在配置里写版本。
- 每次 run 的快照记录实际生效的任务版本与内容哈希（`BrainTool.prompt_versions`），归因看这里。
- `evals/agent_goal_run/prompt_matrix.json` 是旧因子实验的历史记录，顶部有 `_note` 说明，代码不读它。

## 三、预算与超时的语义变化

### 1. 删除 `budget.reserve_s`，`Deadline` 不再预留收尾时间

- 旧：单次请求允许时长 = `min(单请求时限, 剩余时间 − reserve_s − 拟等待退避)`，低于 `min_request_s` 就抛 `BudgetExhausted`。默认 `reserve_s = 60`，实验入口各自覆盖（`attic_exit` 为 0，`run1_seed` 为 30）。
- 新：允许时长 = `min(单请求时限, 剩余时间 − 拟等待退避)`。`Deadline(wall_clock_s, min_request_s)` 不再接收预留参数；`wall_clock_s` 是完整总时限。

### 2. 3 个 eval 档位的 `wall_clock_s` 各加 120 秒

| 档位 | 旧 `wall_clock_s` | 新 `wall_clock_s` |
| --- | --- | --- |
| short | 240 | 360 |
| mid | 1560 | 1680 |
| long | 17400 | 17520 |
| mid_composition | 1680 | 1680（不变） |

因为同时删掉了预留，评测里请求可用的总时间窗口随之变化：旧窗口 = `wall_clock_s − 60`（short 180、mid 1500、long 17340），新窗口 = `wall_clock_s`（360、1680、17520）。`mid_composition` 的数值没有改，窗口也相应多出原先的 60 秒预留。

### 3. 样本进程时限不再单独配置

- 旧：每档有顶层键 `timeout`，`derive_sample_budget` 读取它。旧配置里四档的 `timeout` 都等于各自的 `wall_clock_s`。
- 新：`timeout` 键删除，`derive_sample_budget` 直接取该样本预算的 `wall_clock_s`。

### 4. 单请求超时并入各模型链路

- 旧：`request_timeouts_s = {choose: 25, judge: 60, verify: 60, summarize: 60}`；`models.text.timeout_s = 10`、`models.judge.timeout_s = 45`。
- 新：删除 `request_timeouts_s`，各调用点直接取对应链路的 `models.<链路>.timeout_s`：

| 调用 | 取值 | 秒 |
| --- | --- | --- |
| choose | `models.text.timeout_s` | 25（旧 10，且原 `request_timeouts_s.choose` 为 25） |
| judge | `models.judge.timeout_s` | 60（旧 45，且原 `request_timeouts_s.judge` 为 60） |
| verify / summarize / summarize_run / summarize_task | `models.summary.timeout_s` | 60 |
| plan / decompose | `models.plan.timeout_s` | 90 |

### 5. 删除无引用字段

`budget.max_decompositions` 在代码里没有任何读取处，已删除。

## 四、使用方式

- 全局默认：改 `config.json` 对应键。
- 选 eval 档位：`--profile short|mid|long|mid_composition`，缺省 `eval.default_profile`（short）。
- 切换 / 对比 prompt 版本：改 `pokemon_agent/prompt/registry.json` 的 `active`。
- 一次性实验：写一个只含要覆盖键的覆盖文件，传给 `load_config(overlays)`；不要改 `config.json` 再忘记改回。

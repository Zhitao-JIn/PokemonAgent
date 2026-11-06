# Prompt 缓存与组装优化 —— intent（已确认 2026-11-06）

## 本线范围（用户 2026-11-06 定）
先做 D（judge 与 summarize 同层共享前缀）及其前提（评测端按链路设 thinking、DeepSeek 思考开关缓存探针），随后跑全 DeepSeek 基线评测；之后另开线建立节点集，用于比较各节点上的模型差异。A 的不变量随 D 一起落实；B、C 保留为后续候选，本线不做。

## 背景与数据来源
- 真实 trace 取自 `.tmp/` 下保留的评测运行（全部 deepseek-flash，评测 profile 四条链路同型号）：
  - 11-01 short（decide_action v13 / judge_success v12）：`baseline_r1`、`baseline_f3946aa_*`
  - 11-02 mid（v13 / v12 / decompose v12）：`mid_baseline_20261102_013532`
  - 11-03 short（v17 / v13，prompt_layout v4）：`baseline_short_v4_20261103_restart_0040`
  - 11-04 mid（v18 / v14 / decompose v16）：`m05_layered_20261104`（单次运行）
- 当前生效版本（decide_action v19、judge_success v15、decompose v17、run_plan v11、summarize_task v11、summarize v9、summarize_run v7）尚无真实 trace；布局与 v17 时期相同（prompt_layout v4）。
- 分析脚本与目录清单：`.tmp/prompt_cache_analysis/`（只读，不入库）。
- 口径：命中率 = cached_tokens / input_tokens；"前缀上限"= 每次调用与此前任一调用的最长公共字符前缀 / 本次字符数（模拟一个无过期的全局前缀缓存）。DeepSeek 实测命中率与该上限相差 2–5 个百分点，可用它离线比较布局。字符不是 token。

## 跨版本对比结论
1. 真实命中率：11-01（v13）冷启动约 63%，11-03（v17）约 56%；11-01 的 epoch2/3 因重复跑同一批样本被前一轮预热，达 69–76%，不可直接比。
2. 同 19 个样本配对（baseline_r1 对 11-03）：命中率 59.4% → 54.6%，但每次调用输入 4730 → 3724 token（-21%），未命中输入/次约 1920 → 1691 token（-12%）。命中率下降主要因为静态规则变短（choose 规则 5780 → 708 字符，judge 5007 → 2180），能命中的分母变小；实际未命中成本下降。命中率不能单独作为优化目标，以"每次未命中输入"为主指标。
3. 节点内前缀（与调度无关）：choose 27% → 40% 提升（841 接口前置生效）；judge 37% → 32%；三个 summarize 不变（≈0–7%）。
4. 块顺序模拟（用 11-03 与 11-04 真实 prompt 重排）：
   | 候选 | choose 前缀上限 short / mid |
   |---|---|
   | 现状（接口在历史前） | 71.7% / 64.9% |
   | 接口移到历史后 | 66.9% / 48.0% |
   | 目标放到知识前 | 71.1% / 64.0% |
   judge 把按层追加的条件规则（task 意外打断、RAM 读法）移到尾部：无收益（三层本来各自成族）。现行 prompt_layout v4 顺序是测试过的候选里最好的，保留。
5. 同层相邻调用的历史全部是只追加（choose 107/107、judge 198/198），没有改写历史的问题。

## 未命中成本在哪里（11-03 short，按未命中字符）
| 节点 | 次数 | 未命中字符/次 | 占全部未命中 | 主要来源 |
|---|---:|---:|---:|---|
| judge_success | 576 | 5600 | 约 43% | 本层历史新增记录 78% |
| summarize_task | 126 | 18145 | 约 30% | 本层历史 98%（整段未命中） |
| decide_action | 329 | 5034 | 约 22% | 本层历史新增记录 80% |
| summarize / summarize_run | 126 / 121 | ≈1450 | 约 5% | 历史与结算 |

- 历史里 75–83% 的字符是 MCP 工具结果 JSON（`memory_records` v7 以 `indent=2` 渲染），其中脚本的 `observations` 数组占 65–72%，行首缩进约占三分之一。
- summarize_task 的历史与同 task 最后一次 judge·L2 的历史几乎逐字相同（中位 8391 / 8402 字符，仅条目标题不同），但两者规则不同，前缀在第一个字附近就分叉，所以整段重付。
- mid（11-04）choose 每次未命中里，检索知识、背景索引、接口各约 900 字符：每开一个新 task 目标与索引变化，后面全部重来，属于必然代价。

## 要做的事
A. **保留 prompt_layout v4 块顺序**，并把两条不变量写进 spec 与检查：
   - 同一 task 内，"本层历史"之前的块逐字不变（已核对：知识、背景索引三层都由 `knowledge_loaded` / `background_loaded` 守卫，只在本层开始时装一次；memory_tree 的 select_expansion 只在这些装载函数里调用，task 内不再变化）。
   - 本层历史只追加。
   离线检查复用 `scripts/prompt_block_usage.py` 的"共同前缀断点"，在评测汇总里给出每节点"只追加率"和断点所在块。
B. **工具结果紧凑渲染**：memory_records 与 decide_action 的工具结果改为紧凑 JSON（不删字段、不截断）。离线重渲染 11-03 全部 prompt：总字符 -19%，summarize_task -28%，choose -20%，judge -18%（字符口径，token 收益较小，须实测）。是否进一步把 `observations` 数组改成与"当时看到"同款的逐行表格，作为可选项。
C. **当前操作接口块按变化频率拆开**
   - 构成（每次调用平均，short / mid）：1711 / 2745 字符；脚本说明 63% / 67%，地图字段读法+地形图例 11% / 20%，按键语义说明约 10%，可选按键列表本身仅 2%。
   - 变化：short 相邻 choose 中 31/203 次接口块变化；变化时地图读法出现/消失 31 次、按键列表 24 次、文字读法 24 次、脚本集合 15 次。按键列表在块的第三行，一变就连带后面的脚本说明与整段历史重付。
   - 做法（C1）：接口说明、全部按键语义、地图字段读法（含地形图例）、文字与选单读法这些与掩码无关的固定文字常驻规则；"当前操作接口"块只留本场合可用脚本的说明；本次可选按键列表放到 prompt 最末。接口块从此只在脚本集合变化（场景切换）时才变。
   - 变体（C4）：在 C1 基础上把脚本说明块移到规则之后、检索知识之前，使新 task 开始时（目标、知识、索引都变）脚本说明仍可复用。
   - 离线模拟（每次未命中字符，short / mid）：现状 5034 / 3921；C1 4930 / 3714（-2% / -5%）；C4 4931 / 3632（-2% / -7%）；接口整体移到尾部 5735 / 5000（更差）；脚本说明在历史里只追加 4954 / 3956（无收益）；全部脚本说明进规则 -6% / -16% 但每次多带 1–4 千字且出现不可用脚本，不采用。C1/C4 每次多带约 470 字常驻说明（走缓存）。
   - mid 的 choose 未命中主要是新 task 开始时知识、索引、接口一起重付（每个新 task 约 8.5 千字），接口块调整只能拿掉其中接口那一份。

D. **judge 与 summarize 同层共享前缀**（用户 2026-11-06 确定做，前提是 judge 与 summary 用同一型号，见"模型配置"）
   - 现状：同一 task 最后一次 judge·L2 与随后的 summarize_task 带着几乎相同的历史（中位约 8.4 千字），但两者开头规则不同，历史整段重付；11-03 short 里 summarize_task 约占全部未命中字符的 30%。
   - 做法：同层的 judge 与 summarize 前缀逐字一致直到历史末尾：`[共用前言] [检索知识] [目标] [背景索引] [本层历史]`，之后才是各自的 `[角色规则与输出契约] [各自的现场/结算/预算]`。task 层对 judge·L2 与 summarize_task，episode 层对 judge·L1 与 summarize，run 层对 judge·L0 与 summarize_run。
   - 连带：历史条目渲染统一（judge 现为"第 N 步 + 记录类型"，summarize 为"第 N 条"）；summarize 因此多看到知识与背景索引（走缓存）；角色规则移到历史之后，需要质量验证。
   - choose 换厂商后不参与共享。

## 模型配置（全 DeepSeek 基线，用户 2026-11-06 定）
- choose（text 链路）：deepseek-flash，thinking 关（Luna 本线不用）
- judge：deepseek-flash，thinking 开
- summary：deepseek-flash，thinking 关
- plan：未改动（deepseek-flash，thinking 开）
- 现有评测覆盖只改型号名（`evals/common/overlay.py` 只写 `models.<链路>.model`），thinking 继承根配置（judge 现为关）；需让评测 profile 能按链路设 thinking 与 cache_marker。

## 已定（用户 2026-11-06）
- summarize 三层补齐与 judge 相同的目标（含成功标准）、检索知识与背景索引，task_id 等本层专属行移到历史之后。
- 三层同改：task 层 judge·L2 ↔ summarize_task，episode 层 judge·L1 ↔ summarize，run 层 judge·L0 ↔ summarize_run。
- 不做改前对照，D 合入后直接出一版基线。
- 基线：short 冻结集与 mid 组合集都跑，各 2 轮（times=2），尽量放在 DeepSeek 非高峰时段。
- 思考开关：先跑探针。若 DeepSeek 思考开与关之间能共用缓存，按 judge 开、summary 关；若不能，judge 与 summary 都开（judge 是关键判定节点，保留思考；按现行 flash 价格，未命中输入约为输出单价的三分之一、命中约为未命中的 1/30，summary 每次省下的约 5 千 token 未命中输入大致抵得上 1.7 千以内的思考输出）。

## 前置探针（低花费，先于实现）
1. DeepSeek 同一前缀 thinking 开与关之间能否互相命中缓存（D 成立的前提；设计侧沙箱与用户电脑上的 Linux 环境都连不到 api.deepseek.com，由执行方或用户本地运行）。

## 不做
- 不改块顺序（见对比结论 4）。
- 不删信息源、不截断历史；减量阶梯另案（token-ladder-plan）。
- 不改 provider 缓存机制（Qwen 显式缓存、Claude 多断点）；只记录待核项：生产 summary 的 `cache_marker` 只覆盖约 1.1k 字符规则，可能低于 Claude 最小可缓存长度，需用生产 trace 核实。

## 后续
- spec：`docs/prompt_cache/spec.md`；plan：`docs/prompt_cache/plan.md`（868–872）。
- B（工具结果紧凑渲染）、C（接口块拆分，倾向 C4）留作后续候选。
- 基线之后另开线建立节点集。

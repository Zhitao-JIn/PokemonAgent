# 测试重写 / 修复线（intent + spec + plan 合一）

状态：设计（2026-11-22），第一批 918–920 已取号。后续批次每个模块另发立项申请。
先例：docs/test_import_fix/plan.md（909）。

## 一、意图

让全量 pytest 在用户本机（无代理变量终端、项目根 venv）稳定全绿，并清理已登记的测试债务。这是一条减负与修稳的线，不是重建；以后按模块重做测试的规则不变：小模块先，每个模块先问用户测试范围（单元 / 集成），再写 spec。

范围（用户 2026-11-22 确认，全部纳入，一步一步来）：
1. 环境敏感用例 test_timeout_discards_the_session_before_the_next_call。
2. tests/evals/agent_goal_run/ 下 6 个文件互相 import test_evals_checks，共用函数搬进 tests/_doubles/。
3. 依赖环境的用例：test_model_identity 缺 DEEPSEEK_API_KEY；test_eval_service_wiring 3 条被 safe-delete 护栏拦截。
4. 测试瘦身：随模块审查进行，只清“又慢又低价值”的，不设总耗时目标。
5. 评测类测试物理搬迁到 evals 旁，独立入口；默认 pytest 不含也不 import evals。

## 二、规则 v1

- R1 环境无关：默认 pytest 在任何干净检出里结果一致。用例自己设置或清除所需环境变量；不连网、不依赖外部服务（含 Meilisearch、MEILI_MASTER_KEY）；缺外部数据就 skip 并写明原因，不能红。
- R2 测试文件之间不互相 import，共用替身放 tests/_doubles/，同目录也不例外。
- R3 快的单元 / 契约测试保留；整图重复覆盖、恒跳过、测已删之物、只验证 fake 自己的可删；既慢又保护关键不变量的灰区保留并标 slow（默认跳过，沿用 494 对 checkpoint 的做法）；对账型和依赖外部数据的移出。
- R4 默认 pytest 只测 pokemon_agent；评测测试物理搬迁、独立入口，一刀切不逐个裁量。
- R5 只动测试，不动生产代码；如需改，另立检查点并先经用户同意。
- R6 不为旧数据格式留测试（AGENTS.md 铁律 7）。
- R7 删除、搬移、改写都要：消费者检查、收集总数与用例数前后对照；改写做破坏验证（改坏被测行为，新测试应失败，恢复后逐字节相等）。

## 三、规格

### 918（CP-1）环境敏感用例对代理变量不敏感

现象：进程继承 HTTP_PROXY / HTTPS_PROXY / ALL_PROXY 时，HTTPX 预建 SSL 上下文，首次 echo 约 840ms，超过用例 request_timeout=0.5 的预算。结论已定：不改 trust_env，不为 loopback 改生产代码。

- T1 tests/mcpclient/test_client.py::test_timeout_discards_the_session_before_the_next_call 在创建 McpClient 之前，用 monkeypatch.delenv(name, raising=False) 清掉六个变量名：HTTP_PROXY、HTTPS_PROXY、ALL_PROXY 与对应小写 http_proxy、https_proxy、all_proxy。
- T2 保留 request_timeout=0.5 与全部断言；不改同文件其它用例；不新增 fixture 或 conftest。
- T3 注释只放文件头与函数头；变更原因不进代码，进 changelog。

### 919（CP-2）依赖环境的用例不再依赖外部环境

- T4 tests/direct/trace/test_model_identity.py::test_brain_identity_survives_real_budget_wrapping_and_disk_round_trip 的 [False] / [True] 两个参数在缺 DEEPSEEK_API_KEY 时失败（用例内已设 DASHSCOPE_API_KEY 占位，没设 DEEPSEEK_API_KEY；config.json 里多个模型链路的 api_key_env 为 DEEPSEEK_API_KEY，brain/providers.py 的 DeepSeekProvider 读它）。先 grep 读取点，再在用例内 monkeypatch.setenv 设置占位值；占位值不得是真实密钥。
- T5 tests/evals/test_eval_service_wiring.py 的 3 条用例（test_short_goal_closes_services_after_worker_error_or_timeout、test_concurrent_short_goal_samples_receive_distinct_service_environments、test_world_case_caller_closes_world_service_after_each_worker_outcome）在执行方沙箱被 safe-delete 护栏拦截。先查它们依赖的删除路径（subprocess、tmp_path、被测 evals 代码里的目录清理等）：测试内可修则修；属于沙箱护栏或需改生产代码 / evals 代码的，不改，只在汇报里写证据。
- T6 用例数不变。

### 920（CP-3）全量逐文件耗时探针（只读）

- T7 在 worktree 里跑全量 pytest，-o junit_family=xunit1 --junitxml 加 --durations=60，聚合成逐文件表（文件、用例数、秒数、占比、失败、跳过）和最慢 60 个用例；脚本与产物只放 worktree 根下 .pytest_tmp/probe/，不入库、不暂存。
- T8 耗时表以用户本机无代理终端的一次运行为准；执行方沙箱数字只作草稿。报告写明代理变量、DEEPSEEK_API_KEY 与 MEILI_MASTER_KEY 状态、pokemon_agent 导入路径。

## 四、计划

基线：执行方开工时的最新 main（立项时为 590a077，代码与 917 合入的 5d1e819 相同；开工前与统筹对一次）。全量基线 3203 / 0 / 0 / 77（用户本机口径）。

| 号 | 检查点 | 分支 · worktree | 允许清单（新增 / 修改 / 删除分开） |
|---|---|---|---|
| 918 | CP-1 | feat/test-fix-proxy-918 · .worktrees/test-fix-proxy-918 | 修改：tests/mcpclient/test_client.py；新增 0；删除 0 |
| 919 | CP-2 | feat/test-fix-env-919 · .worktrees/test-fix-env-919 | 修改：tests/direct/trace/test_model_identity.py；tests/evals/test_eval_service_wiring.py 仅当调查结论为测试内可修才改，否则不改只写证据；新增 0；删除 0 |
| 920 | CP-3 | 不开分支 · .worktrees/test-probe-920 | 无；产物只放 .pytest_tmp/probe/ |

三个检查点互不依赖、文件不重叠，可并行；各用独立 worktree，不共用。

验收：
- 918：用户本机无代理终端全量绿；破坏验证（改坏预算或被测行为，用例应失败，恢复后逐字节相等）；用例数不变；设计侧另在有代理变量的终端单跑该用例，证明已不敏感。
- 919：未设 DEEPSEEK_API_KEY 的终端通过；用例数不变；破坏验证。
- 920：报告含逐文件表与最慢 60 个用例，注明终端环境。
- JUnit 只写用户本机数字（无代理变量终端：env | grep -i proxy 无输出；项目根 venv；DEEPSEEK_API_KEY 设为测试占位值；MEILI_MASTER_KEY 状态如实写；确认 pokemon_agent 导入路径指向哪个 worktree）；执行方沙箱数字只给用例数增减。

不得触碰：除各项允许清单外的一切文件，含 tests/evals/agent_goal_run/ 下 6 个互相 import 的文件、pyproject.toml、AGENTS.md、CLAUDE.md、conftest、tests/_doubles/、changelog/；912 预定的 tests/scripts/test_launch_check_report.py；超出清单先报后做。任何改动不得依赖本机 Meilisearch 与 MEILI_MASTER_KEY。

契约：不触；真实模型 0；不改生产代码。

停止条件：
- 立即停：超出允许清单；需要删除文件；出现模型请求；需要执行被禁止的 Git 命令；与并行任务出现文件冲突；改动需要动生产代码（先报）。
- 记录后继续：执行方沙箱里已知的代理变量、safe-delete 护栏与 0.5s 时序失败（记录名称即可）。

## 四·补记（2026-11-23）

### 923 全量耗时异常点单文件探针（只读，已关闭）
结论：tests/budget/test_advisory_budget.py 的 [1] 用例（920 全量 74.63 s）单跑仅 0.6–0.8 s，判为全量中的一次性开销，不改、不标 slow；tests/integration/test_brain_scope_consistency.py（约 60 s）三次单跑稳定 51–62 s，判为用例自身成本。cProfile：_assert_indexes 约 93 s，PromptGateway.__init__ 被构造 618 次，registry.load_unit 19158 次。

### 924 brain_scope 一致性用例的 gateway 复用
- 根因：tests/_harness_fixtures/prompt_text.py 的 index_text / record_text 每次调用都新建 PromptGateway(DEFAULT_PROMPT_REGISTRY)，_assert_indexes 对每个节点调用 index_text 两次。
- 改法：该文件内新增惰性、带 functools.lru_cache 的取 gateway 辅助函数（首次调用时构造，不在 import 时构造），index_text / record_text 改为调用它；签名与返回值不变。gateway 每次 render / _compose 仍重新校验源文件哈希，缓存不会读到过期内容；tests 内无用例替换 DEFAULT_PROMPT_REGISTRY。
- 分支 · worktree：feat/test-fix-gateway-924 · .worktrees/test-fix-gateway-924；允许清单：修改 tests/_harness_fixtures/prompt_text.py；新增 0；删除 0。
- 不得触碰：其余全部文件，含 9 个使用方测试文件、生产代码、DEFAULT_PROMPT_REGISTRY；922 占用的 memory/knowledge_memory/、scripts/knowledge_legacy_uuids.txt、tests/scripts/test_check_knowledge_atoms.py、docs/knowledge_recall/e1_spec.md；912 的 tests/scripts/test_launch_check_report.py。
- 验收：单跑 test_brain_scope_consistency.py 全绿且约 10 s 内（写明机器负载）；9 个使用方文件各自单跑全绿；沙箱干净环境全量 3203 / 0 / 0 / 77；破坏性验证（让缓存函数指向错误注册表或让 index_text 返回空串，应有用例失败，还原后 diff 只剩预期改动）；ruff check 与 ruff format --check 通过。真实模型 0；契约不触。

### 931 删除 4 个恒跳过的旧格式用例（D33）
- 依据：第二轮只读审查（mcpclient / mcp_servers / trace / direct，约 344 个用例，无失败、无环境敏感用例）。tests/direct/ 下 4 个用例带 @pytest.mark.skip "D33: 冻结旧格式数据"，读 evals 冻结数据集 v20261020_1846，恒跳过（R3）且为旧格式依赖（R6）。用户 2026-11-25 决定删除，不改写。
- 范围：删除 tests/direct/test_planning_correction.py（整个文件，3 个用例）；删除 tests/direct/test_node_thinking.py 末尾的 test_node_thinking_does_not_override_empty_completion_retry_fallback，其余保留。
- 分支 · worktree：feat/test-fix-d33-direct · .worktrees/test-fix-d33-direct；允许清单：修改 tests/direct/test_node_thinking.py；删除 tests/direct/test_planning_correction.py；新增 0。对第三部分第 3 条（不删除文件）仅就 test_planning_correction.py 例外。
- 覆盖损失（登记）：重试时纠错通道（合法引用 / 缺少 / 非法）与传输失败重试不虚构纠错文本，删除后无等价非跳过测试；这些用例原本恒跳过，运行期覆盖为 0。需恢复则另立项重写。
- 验收：改前 tests=3203 skipped=77，改后 tests=3199 skipped=73，failures=0 errors=0，差集仅这 4 个用例 id；test_node_thinking.py 单跑全绿；ruff check 与 ruff format --check 通过（无未用 import）。纯减法，R7 的破坏验证不适用，以收集数对账代之。真实模型 0；契约不触。
- 同轮登记、不在本批：tests/direct/test_judge_ram_observations.py 顶层 import evals（R4），随评测物理搬迁批次处理；tests/direct/test_step_observation_summary.py 导入 tests.prompt.distillation_examples（R2），与 tests/prompt/ 下 3 个使用方一起在审 prompt 模块时搬到 tests/_doubles/；tests/evals/ 下其余 D33 跳过随评测批次处理。

### 932 清理 golden 语料里的旧格式回退（R6）
- 依据：第三轮只读审查（prompt / scripts / memory，约 678 个用例，无失败、无跳过、环境干净）。tests/prompt/golden/summarize_task/ 有 15 个 request_kind=legacy 的旧格式用例（各含 .req.json 与 .prompt.txt，共 30 个文件）；回放它们的 tests/prompt/golden_cases.py::parse_request 带"缺字段补默认值"的回退（task_goal_id、run_goal、episode_goal_id、acts_used、reason、summary_source 等），违反铁律 7 / R6。用户 2026-11-25 决定按 R6 清理，含删文件。
- 做法（2026-11-25 缩小后）：删除 15 个 legacy 用例的 30 个 golden 文件；GoldenCase.request_kind 去掉 "legacy" 取值；parse_request 的默认值补全保留不动。缩小原因：执行方尝试去回退后，基线实测 103 个 current 样本（judge_success 19、run_plan 1、summarize 15、summarize_run 20、summarize_task 25、verify 23）的请求缺 task_goal_id / episode_goal_id / summary_source，仍靠回退补全；用户 11-25 当时裁决只做旧样本清理，字段回填与删回退登记为后续债；11-27 重新裁定为按原路径重建活跃场景并删除历史回退，范围见 953。
- 允许清单：修改 tests/prompt/golden_cases.py（仅 request_kind 的取值）；删除 tests/prompt/golden/summarize_task/ 下 15 个 legacy 用例的 .req.json 与 .prompt.txt（共 30 个，文件名清单在派工里逐个列出）；新增 0。
- 验收：收集用例 id 差集为空（全仓没有测试按 summarize_task 目录逐文件参数化，删这 30 个文件不使任何 id 消失），tests 数与 skipped 不变，失败 0；test_golden_baseline.py 单跑绿；R7 替代验证：记 sha256，临时把 "legacy" 加回 Literal 跑 tests/prompt/ 仍绿，还原后 sha256 一致。契约不触；真实模型 0；不改生产代码。
- 并发（主 session 判定）：与 929 可并行，可先于 929 合入主线；929 的 golden 不变判据以其验收提交相对 479ce6a 的差异为准，929 后续 M1 并入 932 的删除时不重判。

### 953 重建活跃格式 golden 并移除解析历史回退（R6）
- 依据：932 已删除 15 组 `summarize_task` legacy golden；933 已把 `golden_cases.py` 搬到 `tests/_doubles/prompt_examples/`。用户 2026-11-27 决定保住活跃 R6 场景，按当前结构原位重建，再删除 `parse_request()` 的历史字段回退；不批量缩减 golden。
- 只读基线：main `1e8778b` 有 162 个 `request_kind=current` 请求、4 个 retry。受影响活跃请求共 82 个：judge_success 21（19 缺键、2 个 task_goal_id 为 null）、run_plan 1、summarize 15、summarize_task 25、summarize_run 20。另有健康 current 55 个、verify 25 个；本项均原样保留。
- 允许清单：原位修改上述 82 个活跃 `.req.json`（最终精确路径派发前核对）；修改 `tests/_doubles/prompt_examples/golden_cases.py` 删除三处历史默认值回退；同 stem `.prompt.txt` 仅在重建后的渲染证据表明确有必要时改；`tests/prompt/test_planning_stamps.py` 仅在所选样本路径必须变化时改。不得触及健康 current 55、4 个 retry、25 个 verify，生产代码、prompt 模板、注册表及其它文件均不动。
- 重建输入：优先按原路径与场景原位重建。若任一请求的目标 ID 或其它语义素材无法由该场景的原始记录/同请求目标表确认，立即停止并汇报，不造值、不改样本选择。真实模型 0；不得因重建变更 prompt 版本。
- 验收：82 个请求均以当前 request 模型严格解析，不靠默认补字段；两处活跃 null 的目标 ID 有原记录证据；请求 ID / 目录和总数保持（162 current、4 retry、verify 25），健康 55 逐字节不变；每个受影响请求对应的 `.prompt.txt` 与当前 gateway 渲染逐字节一致，快照仅按允许清单变更；`test_golden_baseline.py` 与 `test_planning_stamps.py` 保持覆盖并通过，后一文件除非路径变化不改。无模型调用、无生产或 prompt/registry 改动。
- 停止条件：受影响集合超过 82 个请求、需触碰允许清单外文件、无法从原记录确认素材、任何快照差异无法解释，均先停并报设计侧，不静默删场景或改覆盖。

### 933 搬迁 tests/prompt 的共享辅助模块（R2）
- 范围：tests/prompt/{layout_examples,unit_fixtures,golden_cases,distillation_examples,judge_layout_examples,decision_example}.py 搬到 tests/_doubles/prompt_examples/（同名，含 __init__.py）；同步改约 30 个导入方（tests/direct/prompts 下 2 个、tests/direct/test_step_observation_summary.py、tests/settings/test_build_real_config.py，以及 tests/prompt/ 下 23 个测试文件；精确清单在派工时由 grep 复核）。
- 风险：golden_cases.py 里有按 __file__ 数层级的路径锚点（PACKAGED_REGISTRY 等），搬迁后必须重新定位并以全量通过为证；tests/prompt/__init__.py 去留需核对。
- 验收：全量用例数前后相同，失败 0；tests/ 下不再有同目录辅助导入（`from .xxx import`、`from tests.prompt`）；ruff 通过。
- 依赖（主 session 判定）：排在 932 合入之后；并依赖 929 合入主线（929 的测试清单含 judge_layout_examples、layout_examples、test_gateway、test_gateway_task_index、test_wiring 等，与搬迁大面积重叠）；两项满足后由统筹发"现在可派"，基线届时重报。

## 五、后续批次（本次不取号）

按模块审查，小模块先：integration / budget / assembly / settings → mcpclient / mcp_servers / trace / direct → prompt / scripts / memory → harness / world / brain → evals（含 agent_goal_run 共用函数搬迁、评测物理搬迁、默认入口约定同步）。每个模块先问用户测试范围，只读审查按 R1–R7 分类，只在有灰区或要删文件时找用户，再另发立项申请。

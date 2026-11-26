# 上线验收 · spec

状态：用户已确认（2026-11-26 12:08，"ok912"）。依据 `docs/launch_check/intent.md`（用户已定：旧数据一定清；真机总花费 ≤ ¥50）。日期 2026-11-21。

## L1 顺序
清旧数据 → 预检 → 真机跑 → 报告核对。三步各有产物，前一步不过不进下一步。真机运行与清理都由用户在本机执行（真实模型密钥与文件删除都在用户手里）；设计 session 不读原始 trace，核对只读报告脚本的输出。

## L2 清旧数据（用户本机执行，逐目录确认）
原则：全是工作区产物，不入 git；删之前先由 `git check-ignore -v` 与 `git ls-files` 证明"被忽略且无已跟踪文件"，有已跟踪文件的目录不整删。**保留**：`memory/knowledge_memory/`（含派生的 `index.jsonl`）、`evals/**/dataset/`、`experiment/`、`assets/`、`_local_roms/`、`eval_assets_pack*`（样本包，需要时重建）。

候选清单（设计 session 在预检前给出每项的忽略/跟踪状态与大小，用户逐项点头才进删除命令）：
1. `memory/episode_memory/`、`memory/run_memory/`、`memory/step_memory/`、`memory/task_memory/`（含其中的 vectors/index 派生文件）；若存在 `memory/voided-*`、`memory/snapshots/` 同批。
2. `eval_results/`（现含 `decode_baseline_1012.json`、`labeling_1007/`；删前用户确认无要留的基线）。
3. `evals/agent_goal_run/eval_results/` 下旧批次（`agent_goal_run/`、`inspect/`、`remove_vision_baseline_*`、`s5_agent/`）。
4. 根目录散件：`_probe_727_test_*.xml`、`_state_save_test_*`、`_main_cp4_world_junit.xml`、`_run1_seed_runs/`、`_tmp_patch/`、`base.log`、`checkpoint_check/`、`log/`、`_to_delete/` 内容（P-2 的 CP4 同批；`tracelog/`、`checkpoints/` 现不存在）。
5. L9 之前写入的历史记忆（含原始异常详情）：随第 1 项整体清空即解决，不单独处理。
删完后 `git status --porcelain` 不应出现已跟踪文件的删除。

## L3 预检（脚本，只读，不调模型）
`scripts/launch_check_report.py --preflight`：
- 项目 venv 与导入路径；ROM 与样本 `start` 存档 SHA-256 全部对得上；
- `config.json` + 覆盖配置能加载，所选 profile 的各模型型号、base URL、密钥环境变量名都有值（只报"有/无"，不打印密钥）；
- 本地 embedding / reranker 可加载；
- 列出所选数据集版本的样本名与档位，供用户挑选；
- 输出 JSON + 一行 PASS/FAIL。

## L4 真机运行（用户本机，花费 ≤ ¥50）
- 入口：`python -m evals.agent_goal_run.run_eval --profile <short|mid> --output <唯一目录> --epoch 1 --times 1 --samples <名单>`；评测脚本自行启动 world / memory 服务，不手工设 `MCP_*_SERVER_URL`。
- 全程外包 `scripts/cost_guard.py --limit-cny <档上限> --report <目录>/cost_guard.json`，余额不可读时报告写明口径。
- 档位与上限：short 3 条（不同类别各 1，如战斗/移动/商店）上限 ¥10；mid 2 条上限 ¥25；合计硬上限 ¥35，留 ¥15 给失败重跑。到 ¥50 总额即停，不再续跑。
- 运行前后各记一次 DeepSeek 余额；有第二家模型 key 则同样记。
- 不并行（times-parallelism 取 1），失败样本不自动重试；重跑须用户手动、算入总额。

## L5 报告核对（脚本，只读，不调模型）
`scripts/launch_check_report.py --root <输出目录>` 输出下列检查项，每项 PASS/FAIL 与证据行：
- P1 进程退出码 0，日志无未捕获异常栈。
- P2 inspect 日志可读，每个样本有 score，含机械结果、红线、独立评分员结论（若开启）。
- P3 每个样本 trace 含 run / episode / task 三层的起止事件，序号单调；`check_trace_self_contained` 同口径的自洽检查通过。
- P4 记忆：有知识召回事件（记 query 与返回数）；运行后写入了 act / task / episode / run 记录；无 memory 服务错误。
  - 口径依据：2026-11-26 main（c582457）上知识召回记为 `read_knowledge` 事件（`source` 为 `retrieve_task_knowledge` 等检索节点名，`refs` 为命中记录）；记忆写入与服务错误按当时 main 的旧 memory 服务事件词表。
  - **合入后须重核**：整条 `feat/memlab-adapter`（926–930）合入后，动态记忆改走 memlab（ingest / units_note / retrieve），旧 memory 服务被移除；知识迁移 944–947 又把三个检索节点改调 `memlab.knowledge_search`、删除 `MemoryToolPort`。届时 P4 的事件名、写入记录种类与"memory 服务错误"来源都可能变，脚本要按合入后的 trace 词表重核后再用于验收，否则会误报。当前脚本只对当前 main 的 trace 成立。
- P5 判定：每层的 judge 结论有记录；失败样本带 `judge_reason`。
- P6 花费：`cost_guard.json` 的 `spent_cny` ≤ 档上限且 `capped=false`；每样本 token 用量落盘。
- P7 失败归类：失败或异常样本按事件类型归为"基础设施"（MCP 错误、模型超时/鉴权/解析失败、模拟器挂死）与"决策"（判定失败但链路无异常）；报告给出各自计数与首条证据。
- P8 样本可用性：该输出目录能被 `agent_goal_run` 的汇总脚本读取并产出逐样本行（用 `aggregate_rounds.py` / `round_rows.py` 现有入口，不改它们）。
报告末尾给总判定：全部 P1–P8 通过且无"基础设施"类失败 = "上线验收通过"。有基础设施类失败 = 不通过，列出需修的点，另立项。决策类失败不阻塞上线（那是评测要测的东西）。

## L6 不做
不改 harness、评测入口、`cost_guard.py`、`aggregate_rounds.py`；不调用报告脚本之外的模型；不在设计 session 读原始 trace；不删任何文件（由用户执行）。

## L7 开放项
报告脚本读 trace 的字段名与事件词表由执行方读代码确定，落在 README 注释里；预检里"ROM 与存档校验"复用现有存档校验逻辑，不自造。

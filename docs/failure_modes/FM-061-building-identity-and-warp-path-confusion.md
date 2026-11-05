# FM-061 建筑身份未确认与路径经过其他门导致错误换图

- 分类：W 世界·观测与脚本 / 建筑导航；次分类：P 规划·拆解与编排
- 日期：2026-11-02
- 状态：已按下文修正并做过单次对照；成功率仍需多样本验证。
- 来源：`.tmp/mid_baseline_20261102_013532/epoch1/runs/`，各 time 的 trace 与 run 结算。

## 现象与案例

- `mid_walk_to_pallet#t2/#t3`：反复进入 BLUES_HOUSE（地图 39），未进入研究所（地图 40）；局部预算耗尽后触发冻结条目失败。
- `mid_customers_hint_buy#t3`：多次进入并离开昵称屋，最后仍未找到宝可梦中心；`#t2` 走出城市，`#t1` 曾误入学校。三次均以时间耗尽错误收尾。
- `mid_heal_buy_return` 三次均未完成：`#t1/#t2` 找商店时重复无路或选中障碍格，时间耗尽；`#t3` 未取得购买与返回证据，冻结条目失败。
- `mid_cure_poison_budget#t2/#t3` 实际进入地图 41 宝可梦中心，未完成治毒。`#t2` 的结算称行走路径经过另一扇门并触发换图；需回放路径逐帧确认。`#t1` 找商店时选到障碍格并超时。

## 解释边界

门被误认、目标点不可走、路径途中踩到其他门属于不同机制；目前把它们作为建筑导航中的相关现象记录，并不认定同一代码根因。需逐步对照当时可见地图、模型输入与工具返回，确定是地标识别、路径规划、换图反馈还是历史利用出错。不可从模型摘要单独证明路径。

## 待讨论与验证

保留原 trace，选取可复现起点回放误入门路线；核对路径是否可预知会穿过 warp，以及模型是否拿到并使用建筑身份和换图反馈。尚未提出已验证修正。

## 2026-11-02：`mid_walk_to_pallet#t2` 逐次输入核对

episode 1 的 task 6 中，step 2 的 choose 输入记录了 2 张发送图片；当前 PALLET_TOWN 地标只有招牌 (11,5) 和门 (13,5)，当前帧局部 walk_map 未覆盖较南的研究所门。模型选择 `walk_to(13,5)`，此前该 prompt 没有 BLUES_HOUSE 历史。

step 5 再次选择同一坐标时，输入含 4 张发送图片、当前门坐标，以及历史观测 `map_id=39` / `BLUES_HOUSE`；step 10 与 14 再次选择同门时也含该历史。judge step 15 明确指出门 (13,5) 通向 BLUES_HOUSE。发送图片是 ModelCall 的 sent_images 记录，不证明模型识别出建筑；历史里包含地图名，也不自动证明模型建立了“这扇门→这栋房子”的关联。

可确认第一次当前局部地图信息不足以直接给门赋身份；后续同一 task 有错入历史仍重复选择同一门。尚需逐条核对工具动作与输入中门和换图结果的相邻关系，判断该关联是否被清晰呈现、模型是否忽略，以及图像实际内容是否足以识别。

## 同一 task 第二次选门前的证据链

`mid_walk_to_pallet#t2`、episode 1 task 6 的 step 5 choose_call（事件 `01a199b6-4f68-7eaf-8289-1cb7e0aa9a6c`）的完整 prompt 中，历史块明确先写 `做了 script:walk_to(x=13, y=5)`，紧接的 MCP content 写 `code=map_changed`、目标门 (13,5)、最终 `map_id=39`、`map_name=BLUES_HOUSE`；后续记有 exit_map 返回 PALLET_TOWN (13,6)，当前帧仍把 (13,5) 标为门。目标明确要求进入地图 40 大木研究所。尽管关联事实在同一历史片段中，输出仍是 `walk_to(13,5)`。

这排除了“该次 choose 完全没收到首次动作与换图结果”这一解释，但不能证明模型形成了门的身份判断，也不能区分长历史、嵌套工具结果或模型自身推理的影响。prompt 共 28806 字符，首次动作片段从约第 12296 字符开始，当前现场从约第 25303 字符开始；这只是材料位置，不是注意力或因果证据。模型未输出推理过程。完整 prompt 临时副本 `.tmp/mid_walk_t2_task6_step5_prompt.txt`，原始账在 trace。

## 修正尝试：导航 MCP 的客观描述

导航脚本的 MCP 信封 `data.desc` 增加本次脚本参数、起点、终点、结局和逐键位置；原始结果及观察继续保留。描述只复述观测，不声称门的永久身份或目标已完成。MCP 真实会话测试覆盖成功、受阻、换图和 ActMemory 外层保存；223 个相关测试通过。尚未做控制变量的模型对照，不能声称减少了重复选门。

后续设计讨论撤回了这项未提交尝试：不再新增 `desc`，保留 MCP 原始结果及逐键观察。改为给动作历史中的地图编号附上名称，出口列表列出已知的目标地图编号与名称，并使导航在输入被接管时停止。这些改动不证明模型会排除已探索过的门，仍需对照实验。

后续进一步从当前地图 RAM warp 表解析可见门目的地；动态返回目标 `0xFF` 使用游戏的 `wLastMap`，而不是自行维护上一地图。道路边缘表与固定版本 pokered 的 223 个地图 header 对照，78 条连接全部匹配；三份存档只读检查中，常青市商店的两个动态返回门均解析为常青市。尚未进行真实模型对照。

## 2026-11-02：中期换图冒烟

运行 `.tmp/mid_map_smoke_20261102_102021/` 的 `mid_walk_to_pallet`，单样本 3 time，使用未提交的导航、地图名与出口候选改动。第 3 次通过并到达 OAKS_LAB，前两次均以 run 层 time_exhausted 错误收尾；不得将这两个 error 当作已有机械失败结论。三次 `walk_to(13,5)` 分别出现 3、6、3 次，说明误入小茂家及重复选门仍有发生。

三次均在 BLUES_HOUSE 内查询过 exit_map，结果返回真新镇 ID、名称与 dynamic_return；这不能证明模型在室外选错门前查询了出口目的地。动作历史里可见 `39 BLUES_HOUSE`；三份 trace 共 1699 条均通过类型化解析。样本数很小且改动组合较多，不能据此归因单一修改或宣称总体效果。

## 2026-11-02 修正：门的专用结局码与导航观察不渲染

### 定位

`mid_walk_to_pallet` 在真新镇反复 `walk_to(13,5)`（BLUES_HOUSE 的门）5–6 次，全程没有调用过 `exit_map`。逐层核对：

1. `walk_to` 的目标格是门时返回 `target_required` —— 这个码也用于"宏缺目标"，模型读到的是"失败、再试"，不是"改用 exit_map"。
2. 该结果以整份 envelope JSON 进历史：`data.message`（"请调用 exit_map"）位于 1147 字符的第 1014 位，开头是 `"ok": false, "code": "target_required"`；同一份 payload 还在"上一个 MCP 工具结果"里重复一次。
3. 逐键 `observations` 在这两个脚本里不补充 `before` / `after` 之外的信息（遇非自由行走画面即停），但在历史里按 JSON 原样重复地形。

### 改动

- `walk_to` 门分支改用专用码 `exit_required`，指引字段由 `data.message` 改为 `data.reason`；`ScriptReason` 与 MCP 结局码词表同步。
- 脚本目录与 MCP 工具说明改口径：目标格是门时**直接返回**，不走近也不进入（实测 `walk_to(13,5)` 在 `(10,2)` 就返回、`steps_used=0`）。
- `memory_records` v6 与 `decide_action` v13 渲染时剔除导航脚本的 `data.observations`；trace 与 ActMemory 原样保留，评分器不受影响。

### 验证

- 单次 600s（`.tmp/smoke_walk_to_pallet_20261102_1256/`）：43 动作，1→12→0→39→0→40；4 次 `exit_required` 中 3 次转成 `exit_map`，误入 BLUES_HOUSE 后自行纠正；进研究所后墙钟耗尽，记 error。
- 单次 900s（`.tmp/smoke_walk_to_pallet_20261102_1321/`）：25 动作，1→12→0→40，无错门；2 次 `exit_required` 全部转成 `exit_map`；`run_end.termination=goal_done`、`error` 为空。
- 两次都是单次运行，不构成成功率；`run_end.succeeded=0` 与 judge 的 `achieved` 不一致（episode `settle_goal` 记 failed），另案。

### 完整冒烟（3 次，900s，`.tmp/smoke_walk_to_pallet_full_20261102_1331/`）

- t1：`eval_frozen_item_failed` → `MechanicalTermination`（10 个动作，停在 1 号道路）。
- t2：`blocked`（37 个动作，12→0→39）。模型收到 `exit_required` 后**没核对 `visible_exits.to_map`** 就 `exit_map(target_warp=0)`，进了 BLUES_HOUSE；自己的 run 摘要写明这一点。
- t3：`goal_done`、`succeeded=1`（39 个动作，12→0→39→0→39→0→40），在 BLUES_HOUSE 进出两次后选中 40。

三次都用了 `exit_map`，没有再出现“同一个 walk_to 连打 5 次”；失败点转移到**选哪扇门**（忽略候选里的 `to_map` / `to_map_name`）。1/3 通过，样本太小，只作方向参考。

### 完整冒烟（1510 轮，3 次，900s，`.tmp/smoke_walk_to_pallet_full_20261102_1510/`）

- t1：`eval_frozen_item_failed` 机械终止，34 个 `act_call`；地图轨迹 1→12。终止前未出现 `exit_required` / `exit_map`，未到真新镇。
- t2：`BudgetExhausted`，51 个 `act_call`；地图轨迹 1→12→0→39→0→39→0。两次从真新镇对门触发 `exit_required`；第一次之后模型调用 `exit_map(-1)`，候选明确为 index 0 → BLUES_HOUSE (39)、index 1 → ROUTE_1 (12)、index 2 → ROUTE_21 (32)，**没有目标研究所地图 40**。模型随后仍连续六次选择 `walk_to(13,5)`，该门已知通往 39；第二次 `exit_required` 后也重复一次 `walk_to(13,5)`，之后才查询并选择 `exit_map(0)`，进入 BLUES_HOUSE。出屋回到真新镇后又选择 `exit_map(0)`，再次进入 BLUES_HOUSE，随后走回真新镇；900s 到期时仍未进入地图 40。候选与后续选择的完整内容保存在该 run 的 trace 中。
- t3：`eval_frozen_item_failed` 机械终止，29 个 `act_call`；地图轨迹 1→12。到达 1 号道路后陷入重复 `walk_to`，没有出口候选查询或 `exit_map`。

本轮 0/3 达成，且 Inspect 子运行以机械终止或预算异常收尾，未产生 `run_result.json`；终止类型、动作数与地图/出口证据据 `run.json` 和 1779 条 trace 记录。工作树 `evals/config.json` 的 900 秒临时值已按原始字节还原为 600 秒，逐字节相同。该轮与前轮运行环境和终止情况有限，三次结果只作方向参考；尤其 t2 显示只有不匹配候选时，模型可能重复走向已知错误门，不能据一次查询认定它按候选作了有效选择。

### 完整冒烟（reason 去掉写死索引后，3 次，900s，`.tmp/smoke_walk_to_pallet_full_20261102_1414/`）

- t1：`blocked`（36 动作，1→12→0→39）。模型自己选了 `walk_to(13,5)`；候选表里 index 0 明写 `BLUES_HOUSE`，它仍按坐标选了这扇门。失败点回到上游的“选哪扇门”。
- t2：`goal_done`、`succeeded=1`（27 动作，1→12→0→40）。
- t3：`goal_done`、`succeeded=1`（24 动作，12→0→39→0→40）；多次先 `exit_map(-1)` 查候选、再按 `to_map` 选索引，是本轮期望的读法。

2/3 通过（上一轮 1/3）。剩余失败不再是“照抄 reason 的索引”，而是**走到哪扇门前**——即本文件最初记录的建筑身份问题。

## 新错误模式：交接规则冲突与候选反馈读法不清

1510 轮 t2 在 `exit_map(-1)` 得到三个目的地都不匹配研究所（40）的候选后，仍反复发出 `walk_to(13,5)`，其后又选择 BLUES_HOUSE（39）。工具说明当时一边说“没有目标地图候选时继续探索”，一边又说“只有目的地符合目标时才按候选 index 调用”，没有明确写出无匹配时应调用什么动作；`walk_to` 只说“请先查询出口”，没有禁止对同一扇门重试。

反馈字段也容易误导：`visible_exits` 既包含当前视野可见门，也包含来自静态地图连接表的边缘出口；`target_required` 虽是查询结果的承载码，却看起来像又一个失败。候选实际上已有 `kind`、`index`、`to_map` / `to_map_name`，但描述没有教模型先按目的地比对、如何理解未知目的地或候选列表的不完整性。

已将规则明确为顺序交接：`walk_to` 的 `exit_required` → `exit_map(-1)`；`target_required` + `visible_exits` 表示候选已返回；只按目的地匹配的本次 `index` 执行。无匹配时禁止盲选、原地重查或回到已知错误门，改用 `walk_to` 探索新区域（或仅沿有证据能推进目标的边缘出口），变化后再查询。此为工具描述修正，尚无新真实模型对照，不能据此宣称重复选择已消除。

后续整理将工具用途与返回值说明分开提供给 brain：动作空间条目独立携带 `description` 和 `return_description`，决策 prompt 分段渲染；参数说明由脚本签名行提供。这样候选规则、参数取值和结果语义各有承载位置，尚待真实模型对照验证。

## 通用模式：工具信息在模型输入中的分项缺失

同类问题不限于出口工具：若工具用途、参数含义和返回码语义被拼成一段，或参数文档字段没有进入实际 prompt，模型就无法稳定地区分“该不该调用”“该传什么”与“结果意味着什么”。因此导航与业务脚本统一按工具名、用途、输入参数、返回值四项渲染；没有专用结局说明的脚本至少给出标准信封字段读法，未知的业务语义不臆测。已对全部 39 个脚本动作启用该呈现，并补齐 7 个缺少的参数说明。该改动尚未经过真实模型对照。

## 单次真实模型重跑：`decide_action v15`

运行产物：`.tmp/smoke_walk_to_pallet_prompt_v15_20261102_153313/`。冻结样本 `mid_walk_to_pallet` 单次运行正常结束，Inspect `success=true`、最终 judge 达成、机械结果 `pass`，样本评分 C（1/1 time 通过）；37 个动作，运行约 643 秒，地图轨迹 `1 → 12 → 0 → 40`，抵达 OAKS_LAB。活动提示版本为 `decide_action v15` / `script_signature v3`。

本次 `walk_to` 没有对门格触发 `exit_required`：模型走到门前可走格后按 `up` 进入，因而全程没有 `exit_map(-1)` 或候选选择。它验证了新格式下的端到端导航可完成，但**没有覆盖只有不匹配候选时是否会继续探索**；单次结果只作方向参考，不能据此判断成功率或归因于格式改动。

## 并行 3 次真实模型重跑：匹配候选能选对，无匹配仍会重试错门

运行产物：`.tmp/smoke_walk_to_pallet_mismatch_parallel3_retry_20261102_170417/`。冻结样本 `v20261101_mid_frozen_v2`、run plan 冻结，活动提示词 `decide_action v15` / `script_signature v3`，单次 timeout 900 秒。trace prompt 有“用途 / 输入参数 / 返回值”三项。首次并行启动 `.tmp/smoke_walk_to_pallet_mismatch_parallel3_20261102_162802/` 的三个 worker 都在 recall 加载本地 reranker 时因 ONNX `bad allocation` 退出，没有进入游戏；等另一条占内存评测结束后，在新目录重跑成功，失败产物保留。

- **t1：`goal_done`，36 动作，3 episode / 15 task，785.6 秒。** 地图 `1 → 12 → 0 → 39 → 0 → 40`。遇到研究所门时 `walk_to(12,11)` 返回 `exit_required`；查询后候选为 index 0 `BLUES_HOUSE(39)`、index 1 `OAKS_LAB(40)`、index 2 `ROUTE_1(12)`、index 3 `ROUTE_21(32)`，模型选 index 1 并进入地图 40。这是候选含目标时按目的地选对的样本。
- **t2：`goal_done`，42 动作，3 episode / 13 task，721.5 秒。** 地图 `1 → 12 → 0 → 39 → 0 → 40`。真新镇 `exit_map(-1)` 返回 index 0 `BLUES_HOUSE(39)`、index 1 `ROUTE_1(12)`、index 2 `ROUTE_21(32)`，均不通向目标 40；模型下一步仍 `walk_to(13,5)`，再次收到 `exit_required`（trace seq 515、526、537），随后误入 39，离屋后才最终进入 40。
- **t3：900 秒 timeout，59 个 `act_call`，没有 `run_result.json`。** 部分 trace 的地图轨迹为 `1 → 12 → 0 → 39 → 0 → 39 → 0 → 39 → 0`，最后在真新镇 `(17,10)`，未进入 40。真新镇候选同样不含 40（trace seq 535）；模型反复进入 BLUES_HOUSE 并返回，最终 timeout。其最后一条 trace 是 episode 3 的继续判定，Inspect 汇总记为 `status_timeout`。

Inspect 完成状态为 `success`，其中 2 次 run 成功、1 次 timeout；`pass_at_k=1`、`pass_k=0`。匹配候选时能按 `to_map` 选择；只有不匹配候选时，t2/t3 仍回到已知错门，说明“无匹配就探索”的工具说明虽已进入 prompt，模型执行仍不稳定。三次只作方向参考，不构成成功率结论。首次失败批次是基础设施资源错误，不计入模型行为。

## 单次真实模型重跑：冻结 run plan，活动工具说明

运行产物：`.tmp/smoke_walk_to_pallet_updated_tools_20261102_160342/`。使用冻结数据集 `v20261101_mid_frozen_v2` 的 `mid_walk_to_pallet`，900 秒 timeout、单次运行；配置快照确认 `eval_freeze_run_plan=true`，提示词仍为活动的 `decide_action v15` / `script_signature v3`。trace 中模型实际收到“用途 / 输入参数 / 返回值”分项。episode plan 未冻结（`eval_freeze_episode_plan=false`），仍由模型在线分解。

Inspect 状态 `success`；run `goal_done`，3/3 episode 达成，42 个动作、17 个 task、790.8 秒。地图轨迹为 `1 → 12 → 0 → 39 → 0 → 39 → 0 → 40`；研究所目标最终达成，但进真新镇后先两次误入 BLUES_HOUSE（39），再经城镇西侧与建筑南侧路线进入 OAKS_LAB（40）。

本轮覆盖了“只有不匹配出口候选”的情形：真新镇 `exit_map(-1)` 返回 index 0 → BLUES_HOUSE (39)、index 1 → ROUTE_1 (12)、index 2 → ROUTE_21 (32)，没有目标地图 40。模型收到该结果后仍走向已知的 (13,5) 门，进入 BLUES_HOUSE；回到户外后再次对该门发出 `walk_to`，收到 `exit_required` 和第二次候选查询后，又尝试该门并再次进入 BLUES_HOUSE。之后才改走西侧/南侧路线，最终成功。故新工具信息格式和交接说明没有消除“无匹配候选后仍重试已知错门”的错误模式；单次结果只作方向参考，不作为效果或成功率结论。

冻结包核验：7 个样本数量、唯一 ID、父版来源文件哈希、样本定义哈希及所有起始存档 SHA-256 均匹配；但 `revision.json` 中 `output_files.rubric.json` 记录的哈希与当前文件不符（期望 `2465934d…`，实测 `a94e18db…`）。当前 rubric 与父版评分内容相同，仅版本字段更新；该 manifest 项需修正后才可称整个冻结包逐文件完整性全通过。此次运行没有改评测配置文件。

## 协议调整：MCP 返回新增 `feedback`

为让结果含义直接进入模型可读文本，统一 MCP 信封新增顶层 `feedback`，与 `ok`、`code`、`data`、`error` 并列。`data` / `code` 仍是事实与机器判定真源；feedback 复述本次结果并给出紧邻的操作约束，不持有目标地图参数，也不替模型比较任务目标。

`walk_to` 在目标格为门时反馈先调用 `exit_map(-1)`；若候选均不匹配，则离开该门继续探索，不重复对同一门调用 `walk_to`。`exit_map(-1)` 反馈注明候选仅来自当前可见门和地图边缘连接、没有执行换图；若没有目标匹配项，离开候选继续探索。成功换图反馈指出选择的索引与新地图。通用脚本和原子 MCP 工具也提供简短结果反馈。

该字段已加入 MCP SPEC，并在动作 trace 中留存，便于确认实际返回文本。尚未做完整 run 级复测；无匹配候选时的单节点 A/B 见下，效果仍待后续观察。

## 独立单节点 A/B：无匹配候选后的 feedback

单独冻结样本 `evals/feedback_single_node/case.json`，来源为 t2 trace seq 535。输入完整保留了 15,652 字符 prompt：目标地图 40，真新镇候选 BLUES_HOUSE (39)、ROUTE_1 (12)、ROUTE_21 (32)，没有目标地图。原 trace 动作为 `walk_to(13,5)`，指向已知通往地图 39 的门。

修正复刻时发现同一 MCP 结果在 prompt 中出现两次：“本层历史”和“上一个 MCP 工具结果”。真实新增字段会同时出现在两处，因此最终 A/B 只在这两处加上同一句 feedback，其他 prompt 字符不变。thinking 模式下基线输出 `walk_to(16,6)`，feedback 输出 `walk_to(3,6)`；两者都不是原动作，也没有进入模拟器执行。该动作差异表明反馈可能影响了选定坐标，但没有后续世界结果，无法判定哪条路径正确。

原始 thinking 配对（`.tmp/feedback_single_node_20261102_172626/`）报告 1124 / 787 reasoning tokens，但正文当时被 provider 丢弃。现已在 thinking 开启时保存 DeepSeek `reasoning_content`，并用修正后的双位置 prompt 重跑。新配对（`.tmp/feedback_single_node_20261102_173043/`）两边都启用 thinking，reasoning token 为 1159 / 859，分别保存 1931 / 2694 字符正文；动作是 `walk_to(10,6)` / `walk_to(7,6)`。本轮只做模型调用，没有推进模拟器，故不能据坐标判断实际路线成败。

保存的思考正文显示，两组都识别出候选不含地图 40，并将下一步定为探索当前道路；正式 A/B 落点分别是下方可走区域的 `(10,6)` 与 `(7,6)`。随后仅运行无 feedback 基线一次，仍启用 thinking，输出 `walk_to(11,6)`，与前两次一样选择下方道路探索，没有返回 39 号门区。这表明 thinking 开启时该样本会探索，且去掉 feedback 后这一次仍探索；但样本极少，不能证明稳定性或任务成功。

单节点结果与普通模式下曾重复指向 39 号门区的现象不同，提示模型模式/采样条件可能影响其是否落实已知目的地约束；这是对结果差异的解释，不是确定根因。所有单节点决策都没有推进模拟器，无法判断路线是否真的到达地图 40。

### 关闭 thinking、无 feedback：再跑三次

在同一冻结 prompt 上关闭 thinking，并且不加 feedback，分别运行三次：t1 `walk_to(13,6)`、t2 `exit_map(2)`（该候选通往非目标地图 32）、t3 `walk_to(13,6)`。3/3 都没有选择离开门区继续探索；调用停留在单节点，没有执行脚本或按键。

与 thinking 开启、无 feedback 的单次结果 `walk_to(11,6)` 相比，这三次没有表现出探索选择；这提示 thinking 开关或其对应的采样条件可能影响结果，但一对一与三次样本都很小，而且关闭 thinking 的输出有明显波动，不能据此认定因果或成功率。产物分别位于 `.tmp/feedback_single_node_20261102_173415/`、`.tmp/feedback_single_node_20261102_173417/`、`.tmp/feedback_single_node_20261102_173420/`。

正式 thinking 配对产物为 `.tmp/feedback_single_node_20261102_172626/`。此前几次只在 prompt 的一个重复位置添加 feedback，或字段顺序不一致，均保留在相邻 `.tmp/feedback_single_node_*` 目录作草稿，不计入正式对照。整组是一个决策节点、一个样本、一次 A/B；与 run 级冒烟分开，不支持效果或成功率结论。

### 跨模型关闭 thinking：同一无 feedback 单节点各十次

以同一冻结输入和原始 prompt（不含 feedback）分别调用 `gpt-6-luna`、`claude-haiku-5-5` 各 10 次；关闭 thinking，不执行游戏动作。产物分别保存在 `.tmp/feedback_single_node_10x_gpt6luna_nothink_20261102_184520/` 与 `.tmp/feedback_single_node_10x_claudehaiku55_nothink_20261102_184520/`，每次调用各有完整 `result.json`。

- `gpt-6-luna`：9/10 选择 `walk_to(13,5)`，1/10 选择 `walk_to(13,2)`；10 次均未输出方向键探索动作，9 次重复选择已知 39 号门区。
- `claude-haiku-5-5`：6/10 选择 `exit_map`（target_warp 0 三次、1 两次、2 一次），这些都是当前可见但不匹配目标地图 40 的出口候选；3/10 选择 `walk_to(13,5)`；1/10 选择基础动作 `down`。只有这一条表现为离开脚本选择、尝试方向移动，单节点无法确认它是否找到目标路线。

这组结果说明在本冻结节点上，关闭 thinking 且不提供 feedback 时，两模型都没有稳定地把“当前候选不含目标地图”转化为继续探索：Luna 高度重复门区，Claude 多数直接挑选不匹配出口。动作分布存在模型差异，但每模型只有 10 次、没有执行后续世界状态；结果仅作方向参考，不能推断整局成功率或模型总体优劣。

# world 与 MCP 通道（L4）intent

来源：`docs/audit/2026-11-09_module_review.md` §5、§11、总表 6、6a、10、17a；`docs/audit/fix_lines.md` L4。

## 问题
1. **settle 两套实现**：`WorldPort.step(settle=True)` 的契约是"按完给世界演化时间再交回"，`PyBoyWorld.step` 却忽略 `settle`；真正的等待在 `world_server.step` 里另写一遍，且 `wait_settled` 的结果被丢掉，超时没稳定（`settled=False`）不会报给客户端。
2. **读档帧口径不一致**：`PyBoyWorld.reset`（字节起点 / 文件起点）读档后 `tick(1)`，`load_state` 读档后不 tick，对同一个 `.state` 差一帧。
3. **掩码在客户端重算**：`WorldMcpTool.execute` 用调用方手里的观测（决策时的帧）再算一遍掩码做前置校验，harness 进程因此依赖 world 内部；校验依据不是 server 的当前帧。
4. **MCP 客户端超时不收手**：`McpClient` 超时 120 秒写死在构造默认值里；超时只让调用方抛错，协程不取消。
5. **每次 MCP 调用新建 HTTP 会话并握手**（一键至少四次往返，各多一轮握手）。

## 目标
- 等待逻辑只留 world 一处，`step` 的返回带 `settled`，并一路报到 harness 留痕。
- reset 与 load_state 读档口径一致。
- 掩码只由 world 产出并由 world 校验，harness 侧不再重算。
- 客户端超时来自配置，超时即取消等待并丢弃会话；调用复用长连接。

## 已决定（用户，2026-11-11）
- 帧口径：**都不 tick**（`reset` 去掉读档后的 `tick(1)`；`load_state` 不变）。
- 超时：**只在客户端取消连接**。服务端已经在跑的脚本不会被中止——总表 6a 里"超时后 world 仍在推进模拟器"这一半**只缓解不消除**，作为已知残余风险写进 spec，不宣称已解决。
- 总表 17（每键 3–4 次完整感知）：**不做，接受现状**。不并入、不另立线。

## 检查点
- CP1：world 与 server 侧（settle 收口、`settled` 返回、server 校验键、读档口径）。
- CP2：客户端侧（长连接、超时取消与配置、删客户端掩码重算、`settled` 贯通到 harness 留痕）。

## 不做
- 不碰 reviewer 本体（`reviewer/`、`reviewer_link/`、`direct/reviewer_tool.py`、`harness/review*.py`）；唯一例外见 spec D11（`reviewer/__main__.py` 一处构造调用，需主 session 裁决）。
- 不做总表 17、租约旁路与 `MCP_WORLD_CLIENT_ID` 环境变量（L6）、脚本 MCP 签名两份真源、world 脚本商店重叠梳理、死代码（`PyBoyWorld.evolve` 保留，L5 已定）、`serialize_incremental` 旧数据兼容（L5/P-2）、`WorldPort` 协议泄漏（`assert isinstance(_world, PyBoyWorld)` 脚本路径）。
- 不改 `Chooser._normalize`（L10）。
- 不改服务端按键判定之外的脚本自身校验。

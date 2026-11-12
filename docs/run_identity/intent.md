# 记录身份与跨 run 隔离（L2）intent

来源：`docs/audit/2026-11-09_module_review.md` 第 1 项；`docs/audit/fix_lines.md` L2。

## 问题
1. `run_id` 来自配置（`config.json` 默认 `"local"`），episode / task 的 id 由它派生（`{run_id}-ep{n}`、`{episode_id}-task{n}`）。同一个记忆库里第二次用同名 `run_id` 跑，id 全部撞上。
2. `MemoryCapability.memorize` 对 run / episode / task 用 `{kind}_id` 单键判重：撞上就当作"已存在"静默跳过，新一局的记录被丢、旧一局的记录被当成新一局的；`absorb_task` / `absorb_episode` 又按同一个 id 补读，读回的是旧一局的数据。
3. 唯一的拦截是 act 记忆的 `_check_step_monotonic`（按 episode_id）——它只在 act 层、以断言崩溃的形式出现，不是对"重名"的明确报错。
4. 本地生产靠"跑前清库"避免撞车——这是约定，不是防护。

## 目标
- 同名 run 已在库里时，启动即报具名错误，不写任何记忆。
- 记忆判重、单调性检查、补读都带上完整路径（run_id、episode_id、task_id），不再靠单个 id 全局唯一。

## 已决定（用户，2026-11-12）
- run_id 口径：**只加防护，重名即报错**；run_id 仍由配置 / 调用方给定，不自动生成。
- 判重键：**L2 里就改成完整路径**（与后续 L8 有重叠，L8 不再重复做这部分）。

## 检查点
- CP1：存在性探针 + `RunIdConflict` + 入口守卫（独立可全绿）。
- CP2：完整路径判重 / 单调性键 / 补读与工作集读取带 run_id（独立可全绿，依赖 CP1 已合入）。

## 不做
- 不自动生成 run_id；不改 `campaign_id` 的跨 run 背景读取（有意为之）；不改 prompt 与 registry；不碰 `reviewer/`；不改旧库的数据迁移（旧库按约定清空）。

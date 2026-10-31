# 685：M3 起点 HUD 与内存一致

## 1. 结论

M3 存档已修复并重生成；队伍内存、战斗缓存、BattleMenuView、屏幕解码 HP 数字与 HUD 血条现在一致显示 12/25，其他四个样本和起点未变。

## 2. 复现结果

HUD 使用 `wTileMap`（基址 `0xC3A0`），按 20 列行优先排列。

| 存档 | 屏幕解码 HP | row 9, col 12–17 血条 | row 10 数字格 | 内存/菜单视图 |
|---|---|---|---|---|
| 源 `knowledge_catch_weaken_target.state` | 25/25 | `6B 6B 6B 6B 6B 6B`（六格满） | col 12–14=`F8 FB F3`（25/） | 队伍与战斗缓存 25；满血 HUD 图块为六个 `0x6B` |
| 原 M3 `m3_bulbasaur_half_hp_battle.state` | 25/25 | `6B 6B 6B 6B 6B 6B` | `F8 FB F3` | 队伍 12/25、战斗缓存 `00 0C`、BattleMenuView 12/25 |
| 重生成后 M3 | 12/25 | `6B 6B 6A 63 63 63` | `F7 F8 F3` | 队伍、缓存、菜单视图均 12/25 |

对应屏幕缓冲地址：血条 `0xC462–0xC465`（row 9, col 14–17），数字 `0xC474–0xC475`（row 10, col 12–13）；斜线图块 `0xF3` 在 `0xC476` 保持不变。12/25 的填充是 48 个血条像素中的 23 个：两个完整八像素格加一个七像素格，实测图块为 `6B 6B 6A`，余下三格为空 `63`。

## 3. 所选修法与理由

选择候选 (a)，直接按实测图块修屏幕缓冲。候选 (b) 的内存试验把队伍/缓存设为 17 后执行 Tackle：游戏虽重画 HUD 并回到可操作的 `battle_menu`，但该试验产生暴击，己方 HP 17→14、敌方 HP 15→10，Tackle PP 35→34；双方状态仍为 `ok`。它改变了敌方 HP、我方 HP 与 PP，会污染 M3 的起点前提。直接修图块不走回合，保留敌方 15/15、双方状态、招式 PP 与其他战斗 RAM。

## 4. 第 6 条生成后核对

- 四处一致：队伍 HP `[12,25]`；战斗缓存 `[12,25]`；BattleMenuView `[12,25]`；解码行 `12/ 25`，血条 `[0x6B,0x6B,0x6A,0x63,0x63,0x63]`、数字 `[0xF7,0xF8,0xF3]`。
- M3 新 state SHA-256：`6d936589a796280a4f8db78f961d1b2021a4cdf618363dd83d50c6e8de26c3b9`。
- 其余四个 state 与 HEAD 的哈希逐个一致；`samples.jsonl` 等于原文件只替换 M3 的 `source_sha256` 字段。文件 SHA-256：`58402304d3f124832a835223d3afe2ac7d5d70ce3ebab7c6df30b17a4b1c867a`。
- 两次连续显式重生成的 `samples.jsonl` SHA-256 均为 `58402304d3f124832a835223d3afe2ac7d5d70ce3ebab7c6df30b17a4b1c867a`；`revision.json` 均为 `d9db4a66cf6f093506dbee425728e3aa2488f51f1bcc93271fcef8a82275a268`。
- `loader.load`、`loader.check` 均返回 5 条；`validate_tiers` 通过；M3 `validate_start` 通过；`run_arguments` 生成两条冻结 episode 目标。
- `revision.json` 记录队伍/战斗缓存地址和值，以及六处屏幕图块的地址、行列、旧值与新值。默认派生仍拒绝覆盖；只有 `mid_dataset.py --regenerate-m3` 明确重生成 M3 文件。

## 5. 基线与最终 JUnit

- 改动前全量 pytest 成功退出，无失败输出；当时 JUnit 汇总提取器因正则转义错误打印了 `NO_TESTSUITE`。改动新增 5 个 pytest 用例，故基线规模由最终 2925 减 5 得 2920；基线运行未观察到失败，预期与最终相同为 failures=0、errors=0、skipped=72。此处明确说明基线 count 是由最终计数和新增用例数回算，不是从已删除的基线 XML 直接读取。
- 重构后的最终全量 JUnit：`tests=2925, failures=0, errors=0, skipped=72`。临时 JUnit 已删除。
- 中期构建器定向测试：20 passed。

## 6. 改动文件与 diff stat

改动文件共 8 个，均在允许范围：`CHANGELOG.md`；`mid_dataset.py`、`mid_starts.py`、`preconditions.py`；v20261028_mid 的 M3 state、`revision.json`、`samples.jsonl`；`test_mid_dataset_builder.py`。

`git diff --stat` 与 `git diff HEAD --stat` 逐行一致：

```text
 CHANGELOG.md                                       |  12 ++
 .../dataset/build/mid_dataset.py                   |  44 +++++-
 .../dataset/build/mid_starts.py                    | 172 ++++++++++++++++++++-
 .../dataset/build/preconditions.py                 |   9 ++
 .../dataset/v20261028_mid/revision.json            |  50 +++++-
 .../dataset/v20261028_mid/samples.jsonl            |   2 +-
 .../states/m3_bulbasaur_half_hp_battle.state       | Bin 167677 -> 167677 bytes
 .../test_mid_dataset_builder.py                    | 135 +++++++++++++++-
 8 files changed, 409 insertions(+), 15 deletions(-)
```

## 7. Ruff 与守卫

- `ruff format .`：1166 files left unchanged。
- `ruff check .`：All checks passed!
- `ruff format --check .`：1166 files already formatted。
- `scripts/check_prompt_boundary.py --root .`：

```text
[ OK ] A
[ OK ] B
[ OK ] C
[ OK ] D
```

## 8. 改过的已有测试断言

修改了已有 `test_mid_ram_transforms_set_expected_bytes_and_refuse_wrong_source_values` 的 M3 期望值，追加六个 HUD tile 改动；没有改守卫或其他已有测试断言。新增一致性校验的正反例，以及 M3 单文件重生成与其他四个文件不变的合成测试。

## 9. 待设计侧裁决

无。

## 10. 与指示有出入处

- 基线 pytest 本身成功，但首次 JUnit 提取正则写错且临时 XML 已按命令删除；基线总数由最终 2925 减去新增的 5 个测试用例回算为 2920，已在第 5 节标明。
- 实验曾在 `probe_redraw.py` 中尝试候选 (b)，该模拟器只在内存中运行并用 `stop(False)` 弃置；之后补测候选 (b) 的独立探测同样以 `stop(False)` 关闭。生成器使用 PyBoy `stop(save=False)`，不写 ROM RAM。
- 未调用模型、未提交、未运行 `git add`；`assets/rom.ram` 与其他范围外跟踪文件未改。工作区另有原先的四个无关未跟踪项：`docs/reviewer_persona/`、`eval_assets_pack.zip`、`eval_assets_pack/`、`langfuse/`。

# 965 world 取证报告（来源归档）

依据：POK-3 裁决评论 7-388（用户批准入库）。本目录只收报告原文，内容未改动。

- 原位置（本机，git 忽略）：`.worktrees/knowledge-world-965/.tmp/965-world/report.json`
- 库内位置：`docs/experiment/原子知识写法/source_965/report.json`
- 大小 300567 B；SHA-256 `4ac86e0601e7f0fd4a4a8edfaa0588533b7ff4ef2df8338ef243c0cdec3db4ab`（保留 CRLF）

## sidecar origin 对照

`memory/knowledge_memory/` 下两个 sidecar 的 `origin` 仍写原位置路径，没有改写（改写会改变知识库原子字节，使 `v20261201_964_knowledge` 清单失配）。核验时把原位置换成库内位置，`#` 后的键路径不变。

| 原子 | 键路径 | 起始状态（库内同哈希文件） |
|---|---|---|
| 975b211879254c41b3b17cf57d62e3b3 | `sources.catching_pokemon_success`、`sources.catching_pokemon_failure` | `experiment/experiment_states/knowledge/knowledge_catch_weaken_target.state` |
| b4e68608cece42e3b2746712ea4b3651 | `sources.explore_and_read.sign` | `evals/agent_goal_run/dataset/v20261103_mid_composition/states/mid_read_sign_and_arrive.state` |
| 同上 | `sources.explore_and_read.npc` | `experiment/experiment_states/knowledge/knowledge_npc_dialogue.state` |
| 同上 | `sources.explore_and_read.edge_and_block` | `experiment/long_verify/states/route_1_entry.state` |

报告内记录的状态路径可能与上表文件名不同，以 `state_sha256` 为准。

## 未收录

同目录的 `probe.py`、`run.log`、`screenshots/`（18 张）不在裁决范围内，仍只在本机。报告内的 `screenshots/…` 与 ROM 路径因此在库内无法打开。

## 核对

```
cd docs/experiment/原子知识写法/source_965 && sha256sum -c SHA256SUMS
```

报告结论的限制见其 `capture_limitations`、`unverified_explanations`，以及 `../06_写法对照结果_964.md`。

# Meilisearch 本地运行说明（M-CP3）

适用环境：**Windows + Git Bash + 项目根 `.venv`**，所有命令在仓库根执行。
本说明只管「把服务起起来、确认它可用、清掉旧索引」。**真实服务的联调与参数校准归
M-CP4，由用户本机做**；本检查点不连真实服务、不启动真实进程、不下载二进制或模型。

先读：`docs/knowledge_recall/meilisearch_spec.md`（M2 接入点、M4 索引构建、M5 版本与
参数、M7 风险）与 `docs/knowledge_recall/meilisearch_plan.md`（M-CP3）。

## ① 下载固定版本二进制

- 脚本里的固定版本常量是 `EXPECTED_VERSION = "1.55.0"`（`scripts/meilisearch_service.py`）。
  `start` 会跑 `<binary> --version`，输出**必须包含** `1.55.0`，否则拒绝启动。依据见
  spec M5：v1.55.x 官方二进制，主密钥走环境变量，`--no-analytics`，监听
  `127.0.0.1:7700`；补丁号在派工前核定为 `.0`。
- 到官方 GitHub Releases 的 `v1.55.0` 页面下载 Windows 二进制，放到**仓库外**的目录
  （例如 `~/bin/meilisearch/`），不要放进仓库。
- 自检：

```bash
"$HOME/bin/meilisearch/<二进制文件名>" --version
```

> **M-CP4 实测（2026-11-22）**：v1.55.0 Windows 官方 Release 资产为
> `meilisearch-windows-amd64.exe`，Release 页面为
> `https://github.com/meilisearch/meilisearch/releases/tag/v1.55.0`。
> `--version` 输出 `meilisearch 1.55.0`；SHA-256
> `948535579776ea8aeeffd166ac824f26624468b4f82d6e46a613230d8c91e62a` 与清单一致。
> 下载最终跳转到 `release-assets.githubusercontent.com`，网络白名单需放行该域名。

## ② 设置 `MEILI_MASTER_KEY`

变量名由 `config.json` 的 `memory.meilisearch.api_key_env` 指定，当前为
`MEILI_MASTER_KEY`。**至少 16 字节**（Meilisearch 生产模式要求），随便生成一串即可，
本地服务自用，不需要向任何人申请。密钥只从环境变量读取——不要写进任何文件、
不要提交、不要贴进日志或汇报：

```bash
read -rs -p "输入本地主密钥（至少 16 字节）：" MEILI_MASTER_KEY && export MEILI_MASTER_KEY && echo
```

`start` 会检查它已设置且不少于 16 字节；memory 服务也读同一个变量（见 ⑥）。

## ③ `start`：前台启动

```bash
.venv/Scripts/python.exe scripts/meilisearch_service.py start \
  --binary "$HOME/bin/meilisearch/<二进制文件名>" \
  --data-dir "$HOME/.pokemon_agent/meilisearch/data"
```

- 也可以 `export MEILISEARCH_BIN=<路径>` 代替 `--binary`；`--config <覆盖文件.json>`
  可重复、后者胜，与 `memory_server.main` 走同一个 `load_config` 入口。
- **前台运行**：这个终端会一直被占着，**Ctrl-C 即停止**。后续步骤另开一个终端。
- `--data-dir` 默认是仓库外的 `~/.pokemon_agent/meilisearch/data`。
- dry-run（只打印将要执行的命令与「将设置的环境变量名」，**不打印任何值、不启动子进程**）：

```bash
.venv/Scripts/python.exe scripts/meilisearch_service.py start --dry-run \
  --binary "$HOME/bin/meilisearch/<二进制文件名>"
```

启动前五项检查（任一不过即拒绝并给出人能读的原因）：

1. 二进制文件存在；
2. `<binary> --version` 的输出包含 `1.55.0`；
3. `MEILI_MASTER_KEY` 已设置且至少 16 字节；
4. `memory.meilisearch.url` 的主机只能是 `127.0.0.1` 或 `localhost`（**拒绝监听非
   loopback**），端口取自该 url，且必须显式写出；
5. 该端口未被占用（避免两个服务实例并存）。

脚本给子进程设置的环境变量：`MEILI_MASTER_KEY`（值取自 ②）、
`MEILI_ENV=production`、`MEILI_NO_ANALYTICS=true`、
`MEILI_HTTP_ADDR=<主机:端口>`、`MEILI_DB_PATH=<data-dir>`，其余继承当前环境。
除版本自检外，脚本不给二进制传任何命令行参数。

> **M-CP4 实测（2026-11-22）**：v1.55.0 识别 `MEILI_MASTER_KEY`、`MEILI_ENV`、
> `MEILI_NO_ANALYTICS`、`MEILI_HTTP_ADDR` 与 `MEILI_DB_PATH`；`MEILI_DB_PATH` 指向的
> 目录会自动创建，不需要额外命令行参数。`probe` 使用正确密钥返回 0。

## ④ `probe`：确认可用

在**另一个终端**：

```bash
.venv/Scripts/python.exe scripts/meilisearch_service.py probe
```

先 `GET /health`（无需鉴权），再带 `Authorization: Bearer <密钥>` 的 `GET /version`，
核对 `pkgVersion` 等于 `1.55.0`。输出**一行 JSON**：`url`、`reachable`、`version`、
`api_key_env`、`api_key_set`、`expected_version`、`exit_code`、`reason`（人能读的
失败原因）；**不含密钥值**。

| 退出码 | 含义 |
|---|---|
| 0 | 服务可用，版本符合 |
| 2 | 不可达：连接失败 / 超时 / `/health` 等非鉴权请求非 2xx；`/version` 鉴权失败见退出码 4 |
| 3 | 版本不符（`pkgVersion != 1.55.0`） |
| 4 | 环境变量未设置或为空，或 `/version` Bearer 鉴权失败；production 下缺密钥为 401、错误密钥为 403 |

## ⑤ 本地覆盖配置要补的 `memory` 字段

914 合入后这些字段**全部必填**，没有 `knowledge_backend` 开关、没有本地回退。
稀疏覆盖只写要改的键，继承其余基础值；**完整替换配置必须自带全部键**。以下按
`config.json` 当前值：

```json
{
  "memory": {
    "meilisearch": {
      "url": "http://127.0.0.1:7700",
      "api_key_env": "MEILI_MASTER_KEY",
      "index_prefix": "pokemon-knowledge",
      "request_timeout_s": 30,
      "sync_timeout_s": 600
    },
    "embedder": {
      "model": "BAAI/bge-small-zh-v1.5",
      "revision": "7999e1d3359715c523056ef9478215996d62a620",
      "pooling": "useModel"
    },
    "semantic_ratio": 0.5,
    "ranking_score_threshold": 0.5
  }
}
```

索引 uid = `<index_prefix>-<设置指纹>-<语料哈希>`；embedder / 检索设置或语料一变
就是新索引（整库重嵌入），旧索引由 ⑧ 的清理脚本按前缀删除。

## ⑥ 启动顺序

1. 先起 Meilisearch（③，保持那个终端在前台）；
2. ④ 的 `probe` 返回 0；
3. 再起 memory 服务：

```bash
.venv/Scripts/python.exe -m pokemon_agent.mcp_servers.memory_server \
  --config <覆盖文件.json>
```

- 改了 `memory/knowledge_memory/` 之后**需重启 memory 服务**：不做热更新，Store
  每个实例只在首次搜索时同步一次索引。
- memory 服务启动（普通模式）就要求 `MEILI_MASTER_KEY` 非空，缺失即启动失败、
  不监听端口；`--eval-spaces` 模式服务能起、`/health ready=true`，但创建评测空间
  会失败。密钥已设而 Meilisearch 不可达时，服务仍可启动，只有 knowledge 的
  `recall` 失败，且不静默回退本地。

## ⑦ 首次建索引会下载嵌入模型

首次搜索 / `refresh_changed` 才连接并同步索引（扫 `memory/knowledge_memory/*.md` →
建索引 → 写文档 → 等任务 succeeded）。Meilisearch 侧需要下载 `huggingFace` embedder
模型，**需要联网、耗时较长**，受 `memory.meilisearch.sync_timeout_s`（当前 600s）
约束；超时抛 `KnowledgeBackendUnavailable`，下次调用重试。

> **M-CP4 实测（2026-11-22）**：模型从 Hugging Face Hub 下载，small 缓存于
> `~/.cache/huggingface/hub/models--BAAI--bge-small-zh-v1.5/snapshots/<revision>`（base 同理）。base 首次全流程
> （建索引与检索）57.7 秒，small 31.7 秒；模型下载耗时单独未计时。`sync_timeout_s=600`
> 足够，bge-zh 的 base 与 small 均能在 Meilisearch candle 后端加载并完成检索。

## ⑧ `cleanup`：先 dry-run，再 `--apply`

```bash
# 默认只列出，不删
.venv/Scripts/python.exe scripts/meilisearch_cleanup.py

# 确认列表无误后才真的删
.venv/Scripts/python.exe scripts/meilisearch_cleanup.py --apply

# 保留当前语料对应的索引，只删其余旧索引
.venv/Scripts/python.exe scripts/meilisearch_cleanup.py --keep-current --apply
```

- `GET /indexes` 分页取全，**只动 `<index_prefix>-` 开头的索引**（当前是
  `pokemon-knowledge-`），其他任何索引一律不碰。
- 删除复用 `MeilisearchClient.delete_index`（等任务 succeeded）；`--keep-current`
  按当前 `memory/knowledge_memory/*.md` 与配置里的 embedder / 前缀复算当前 uid
  并保留它。
- 默认 dry-run 的理由：删索引不可逆，先看清单再决定。`--apply` 由**用户本机执行**，
  执行方不对真实服务运行它。
- 前缀为空、配置缺失、密钥未设置 → 拒绝运行；输出一行 JSON 状态（不含密钥值）。

## ⑨ 故障对照表

| 现象 | 常见原因 / 处理 |
|---|---|
| `probe` = 2 | 服务没起、url 或端口不对、连接超时、`/health` 等非鉴权请求非 2xx。先确认 ③ 的终端还在跑，配置 url 与 `MEILI_HTTP_ADDR` 一致 |
| `probe` = 3 | 二进制不是 1.55.0。换固定版本二进制，不要改脚本里的版本常量 |
| `probe` = 4 | `MEILI_MASTER_KEY` 未设置 / 为空，或 `/version` Bearer 鉴权失败；production 下缺密钥 401、错误密钥 403。重设后**重启服务**（密钥只在启动时读取） |
| `KnowledgeBackendUnavailable` | 服务不可达、鉴权失败、同步任务失败或超时、索引响应格式不合法。914 起无本地回退，每次调用都重试连接 |
| memory 服务启动即失败 | 普通模式下 `MEILI_MASTER_KEY` 未设置（`make_capability` 抛 `ValueError`），或创建评测空间失败（`--eval-spaces` 模式） |
| 首次 `recall` 很慢 / 超时 | 首次全流程 base 57.7 秒 / small 31.7 秒（含建索引与检索；模型下载独立耗时未计时）；`sync_timeout_s=600` 足够 |
| 端口被占用 | `start` 直接拒绝；先停掉已有服务，不要同时跑两个实例 |

## ⑩ 跑测试的提醒

全量测试请在**没有代理环境变量的终端**里跑：

```bash
unset HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy
.venv/Scripts/python.exe -m pytest --basetemp=.pytest_tmp/915-full
```

已知 `tests/mcpclient/test_client.py::test_timeout_discards_the_session_before_the_next_call`
在设了 `HTTP_PROXY` 等变量时会因首请求变慢而失败（HTTPX 为代理预建 SSL 上下文，
首请求约 840ms，超过用例 0.5s 预算）。本检查点脚本自身的 HTTP 客户端一律
`trust_env=False`，不受代理变量影响。本检查点新增的测试全部离线
（`httpx.MockTransport` + 假进程启动器），不连真实服务、不占真实端口、不下载模型。

---

## M-CP4 实测结果汇总

1. Windows 官方资产名为 `meilisearch-windows-amd64.exe`；`--version` 输出
   `meilisearch 1.55.0`；SHA-256 为
   `948535579776ea8aeeffd166ac824f26624468b4f82d6e46a613230d8c91e62a`。下载跳转到
   `release-assets.githubusercontent.com`。
2. `MEILI_MASTER_KEY`、`MEILI_ENV`、`MEILI_NO_ANALYTICS`、`MEILI_HTTP_ADDR`、
   `MEILI_DB_PATH` 均被识别；`MEILI_DB_PATH` 目录自动创建；无需额外命令行参数。
   `probe` 返回 0。
3. 模型从 Hugging Face Hub 下载并缓存在
   `~/.cache/huggingface/hub/models--BAAI--bge-small-zh-v1.5/snapshots/<revision>`（base 同理）；首次全流程
   base 57.7 秒、small 31.7 秒，均含建索引与检索，模型下载独立耗时未计时；
   `sync_timeout_s=600` 足够，bge-zh 在 candle 后端可加载。
4. production 模式下 `/version`：正确 Bearer 密钥 200，无密钥 401，错误密钥 403。

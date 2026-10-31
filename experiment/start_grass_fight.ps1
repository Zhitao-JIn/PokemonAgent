param(
    [switch]$Child,
    [ValidateSet("world", "memory", "reviewer", "run")]
    [string]$Service
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$RomPath = Join-Path $RepoRoot "assets\rom"
$StatePath = Join-Path $RepoRoot "experiment\experiment_states\knowledge\knowledge_wild_encounter.state"
$ConfigPath = Join-Path $RepoRoot "experiment\manual_grass_fight.json"
$MemoryRoot = Join-Path $RepoRoot "eval_results\manual-grass-fight\memory"
$WorldUrl = "http://127.0.0.1:8767"
$MemoryUrl = "http://127.0.0.1:8766"
$ReviewerUrl = "ws://127.0.0.1:8765"

function Start-ServiceWindow([string]$Name, [string]$WindowTitle) {
    $scriptPath = $PSCommandPath.Replace("'", "''")
    $title = $WindowTitle.Replace("'", "''")
    $command = "`$Host.UI.RawUI.WindowTitle = '$title'; & '$scriptPath' -Child -Service '$Name'"
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($command))
    return Start-Process -FilePath "powershell.exe" `
        -ArgumentList @("-NoExit", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", $encoded) `
        -PassThru -WindowStyle Normal
}

function Assert-PortAvailable([int]$Port) {
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $Port)
    try {
        $listener.Start()
    } catch {
        throw "端口 $Port 已被占用。请先关闭占用它的服务，再运行本脚本。"
    } finally {
        $listener.Stop()
    }
}

function Wait-HttpReady([string]$Url, [string]$ServiceName, [int]$TimeoutSeconds = 90) {
    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    while ([DateTime]::UtcNow -lt $deadline) {
        try {
            $health = Invoke-RestMethod -Uri "$Url/health" -TimeoutSec 2
            if ($health.ready -and $health.service -eq $ServiceName) {
                Write-Host "$ServiceName MCP 已就绪：$Url"
                return
            }
        } catch {
            Start-Sleep -Seconds 1
        }
    }
    throw "$ServiceName MCP 在 $TimeoutSeconds 秒内未就绪；检查对应服务窗口中的错误。"
}

function Wait-TcpReady([string]$HostName, [int]$Port, [int]$TimeoutSeconds = 60) {
    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    while ([DateTime]::UtcNow -lt $deadline) {
        $client = [Net.Sockets.TcpClient]::new()
        try {
            $client.Connect($HostName, $Port)
            Write-Host "Reviewer 已监听：$ReviewerUrl"
            return
        } catch {
            Start-Sleep -Milliseconds 500
        } finally {
            $client.Dispose()
        }
    }
    throw "Reviewer 在 $TimeoutSeconds 秒内未监听；检查 reviewer 窗口中的错误。"
}

if ($Child) {
    Set-Location -LiteralPath $RepoRoot
    switch ($Service) {
        "world" {
            & uv run --project $RepoRoot python -m pokemon_agent.mcp_servers.world_server `
                --rom $RomPath --state-file $StatePath --watch --speed 1
        }
        "memory" {
            & uv run --project $RepoRoot python -m pokemon_agent.mcp_servers.memory_server `
                --config $ConfigPath --enable-admin
        }
        "reviewer" {
            & uv run --project $RepoRoot --extra reviewer `
                python -m pokemon_agent.reviewer --config $ConfigPath
        }
        "run" {
            @'
import json
from datetime import datetime
from pathlib import Path

from pokemon_agent.brain import Goal, Task
from pokemon_agent.build import build_real

run_id = f"manual-grass-encounter-attack-{datetime.now():%Y%m%d-%H%M%S}"
run_overlay = Path("eval_results/manual-grass-fight/run_id.json")
run_overlay.parent.mkdir(parents=True, exist_ok=True)
run_overlay.write_text(json.dumps({"run": {"run_id": run_id}}), encoding="utf-8")
harness, _game = build_real(config=["experiment/manual_grass_fight.json", run_overlay])
task = Task(
    task_id="grass-encounter-attack",
    goal=(
        "\u5728\u8349\u4e1b\u4e2d\u79fb\u52a8\u76f4\u5230\u9047\u5230\u4e00\u53ea"
        "\u91ce\u751f\u5b9d\u53ef\u68a6\uff1b\u8fdb\u5165\u6218\u6597\u540e\u9009\u62e9"
        "\u4e00\u4e2a\u53ef\u7528\u7684\u653b\u51fb\u62db\u5f0f\uff0c\u653b\u51fb"
        "\u4e00\u6b21\u5e76\u786e\u8ba4\u7ed3\u679c\u540e\u505c\u6b62\u3002"
    ),
    success_criteria=("\u5148\u4ece\u91ce\u5916\u8fdb\u5165\u91ce\u751f\u6218\u6597\uff1b"
                       "\u968f\u540e\u51fa\u73b0\u62db\u5f0f\u4f7f\u7528\u6216\u4f24\u5bb3"
                       "\u7ed3\u679c\uff0c\u4e14\u5bf9\u624b HP \u4e0b\u964d\u3002"),
    max_steps=19,
    initial_state_hint=("\u8349\u4e1b\u8fb9\u7f18\u7684\u91ce\u5916\u573a\u666f\uff1b"
                        "\u9047\u5230\u91ce\u751f\u5b9d\u53ef\u68a6\u540e\u8fdb\u884c"
                        "\u4e00\u6b21\u653b\u51fb\u3002"),
)
run_goal = Goal(
    goal=(
        "\u5728\u8349\u4e1b\u4e2d\u9047\u5230\u91ce\u751f\u5b9d\u53ef\u68a6，"
        "\u8fdb\u5165\u6218\u6597\u540e\u7528\u4e00\u6b21\u653b\u51fb\u62db\u5f0f"
        "\u5e76\u786e\u8ba4\u5bf9\u624b HP \u4e0b\u964d\u3002"
    ),
    criteria=(
        "\u5df2\u4ece\u8349\u4e1b\u8fdb\u5165\u91ce\u751f\u6218\u6597\uff1b"
        "\u5bf9\u624b\u5728\u653b\u51fb\u540e HP \u4e0b\u964d\u3002"
    ),
)
result = harness.run(run_id, [task], run_goal=run_goal)
print(result.model_dump_json(indent=2))
'@ | & uv run --project $RepoRoot python -
        }
    }
    Write-Host "服务/运行进程退出，退出码：$LASTEXITCODE"
    return
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw "找不到 uv。请先安装 uv，并在 PowerShell 的 PATH 中启用它。"
}
if (-not (Test-Path -LiteralPath $RomPath -PathType Leaf)) {
    throw "ROM 不存在：$RomPath"
}
if (-not (Test-Path -LiteralPath $StatePath -PathType Leaf)) {
    throw "草丛遇怪起点存档不存在：$StatePath"
}
if (-not (Test-Path -LiteralPath (Join-Path $RepoRoot ".env") -PathType Leaf)) {
    throw "仓库根目录缺少 .env，主 AI 和 AI reviewer 需要其中的模型凭据。"
}
$hasDeepseekKey = -not [string]::IsNullOrWhiteSpace($env:DEEPSEEK_API_KEY)
if (-not $hasDeepseekKey) {
    foreach ($line in Get-Content -LiteralPath (Join-Path $RepoRoot ".env")) {
        if ($line -match '^\s*DEEPSEEK_API_KEY\s*=\s*(.*?)\s*$') {
            $value = $Matches[1].Trim().Trim('"').Trim("'")
            if (-not [string]::IsNullOrWhiteSpace($value)) {
                $hasDeepseekKey = $true
                break
            }
        }
    }
}
if (-not $hasDeepseekKey) {
    throw "未配置 DEEPSEEK_API_KEY；主 AI 和 AI reviewer 都需要 DeepSeek 凭据。"
}

foreach ($port in @(8765, 8766, 8767)) {
    Assert-PortAvailable $port
}

New-Item -ItemType Directory -Force -Path $MemoryRoot | Out-Null

Write-Host "正在打开 world MCP、memory MCP、双席 reviewer 三个窗口……"
$null = Start-ServiceWindow "world" "Pokemon Agent - World MCP + PyBoy"
$null = Start-ServiceWindow "memory" "Pokemon Agent - Memory MCP"
$null = Start-ServiceWindow "reviewer" "Pokemon Agent - Human + AI Reviewer"

try {
    Wait-HttpReady $WorldUrl "pokemon-world"
    Wait-HttpReady $MemoryUrl "pokemon-memory"
    Wait-TcpReady "127.0.0.1" 8765
} catch {
    Write-Error $_
    Write-Host "服务窗口已保留，便于查看启动日志；修复后关闭占用窗口并重试。"
    exit 1
}

Write-Host "启动 AI run：草丛遇怪后攻击一次。"
$null = Start-ServiceWindow "run" "Pokemon Agent - Grass Encounter and Attack"
Write-Host "Run 窗口已打开；游戏画面在 PyBoy 窗口，人工 reviewer 在 reviewer 窗口。"
Write-Host "结束时分别关闭各服务窗口；本次记忆写入 $MemoryRoot，trace 写入 eval_results\manual-grass-fight\tracelog\。"

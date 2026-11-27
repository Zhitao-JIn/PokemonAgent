param(
    [switch]$Child,
    [ValidateSet("world", "run")]
    [string]$Service,
    [string]$RunIdOverridePath
)

$ErrorActionPreference = "Stop"
$LauncherPath = $PSCommandPath
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$RomPath = Join-Path $RepoRoot "assets\rom"
$StatePath = Join-Path $RepoRoot "experiment\experiment_states\knowledge\knowledge_wild_encounter.state"
$ConfigPath = Join-Path $RepoRoot "experiment\manual_grass_fight.json"

function Get-ResolvedServices {
    param([Parameter(Mandatory)][string[]]$OverlayPaths)
    $configScript = @'
import json
import sys

from pokemon_agent.settings import load_config
resolved = load_config(sys.argv[1:])
config = resolved.config
print("CONFIG_JSON:" + json.dumps({
    "memlab_server_url": config.services.memlab_server_url,
    "world_server_url": config.services.world_server_url,
    "runs_root": config.paths.runs_root,
    "run_id": config.run.run_id,
}))
'@
    $output = $configScript | & uv run --project $RepoRoot python - @OverlayPaths 2>&1
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        throw "配置校验失败（exit=$exitCode）：$($output -join [Environment]::NewLine)"
    }

    $jsonLine = $output | Where-Object { ([string]$_).StartsWith("CONFIG_JSON:") } | Select-Object -Last 1
    if ($null -eq $jsonLine) {
        throw "配置校验没有返回服务地址。"
    }

    return (($jsonLine.Substring("CONFIG_JSON:".Length)) | ConvertFrom-Json)
}

function Resolve-ConfiguredPath {
    param([Parameter(Mandatory)][string]$Path)
    if ([IO.Path]::IsPathRooted($Path)) {
        return [IO.Path]::GetFullPath($Path)
    }
    return [IO.Path]::GetFullPath((Join-Path $RepoRoot $Path))
}

function New-RunIdOverride {
    param([Parameter(Mandatory)][string]$RunsRoot)
    $runId = "manual-grass-encounter-attack-$([DateTime]::Now.ToString('yyyyMMdd-HHmmss'))-$([Guid]::NewGuid().ToString('N'))"
    $runRoot = Resolve-ConfiguredPath $RunsRoot
    $null = New-Item -ItemType Directory -Force -Path $runRoot
    $overlayPath = Join-Path $runRoot "run_id-$runId.json"
    if (Test-Path -LiteralPath $overlayPath) {
        throw "run_id 覆盖文件已存在：$overlayPath"
    }

    $overlay = @{ run = @{ run_id = $runId } } | ConvertTo-Json -Depth 4
    [IO.File]::WriteAllText($overlayPath, $overlay, [Text.UTF8Encoding]::new($false))
    return [pscustomobject]@{ run_id = $runId; path = $overlayPath }
}

function Start-ServiceWindow {
    param(
        [Parameter(Mandatory)][ValidateSet("world", "run")][string]$Name,
        [Parameter(Mandatory)][string]$WindowTitle,
        [string]$OverridePath
    )
    $scriptPath = $LauncherPath.Replace("'", "''")
    $title = $WindowTitle.Replace("'", "''")
    $command = "`$Host.UI.RawUI.WindowTitle = '$title'; & '$scriptPath' -Child -Service '$Name'"
    if ($Name -eq "run") {
        if ([string]::IsNullOrWhiteSpace($OverridePath)) {
            throw "run 子进程缺少 run_id 覆盖文件。"
        }
        $quotedOverride = $OverridePath.Replace("'", "''")
        $command += " -RunIdOverridePath '$quotedOverride'"
    }
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($command))
    return Start-Process -FilePath "powershell.exe" `
        -ArgumentList @("-NoExit", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", $encoded) `
        -PassThru -WindowStyle Normal
}

function Assert-PortAvailable {
    param([Parameter(Mandatory)][int]$Port)
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $Port)
    try {
        $listener.Start()
    } catch {
        throw "端口 $Port 已被占用。请先关闭占用它的服务，再运行本脚本。"
    } finally {
        $listener.Stop()
    }
}

function Wait-MemlabReady {
    param([Parameter(Mandatory)][string]$BaseUrl)
    $healthUrl = "$($BaseUrl.TrimEnd('/'))/health"
    $lastFailure = "没有收到健康响应"
    for ($attempt = 1; $attempt -le 5; $attempt++) {
        try {
            $response = Invoke-WebRequest -Uri $healthUrl -TimeoutSec 2 -UseBasicParsing
            if ([int]$response.StatusCode -lt 200 -or [int]$response.StatusCode -ge 300) {
                $lastFailure = "HTTP $($response.StatusCode)"
            } else {
                $health = $response.Content | ConvertFrom-Json
                if ($health.status -eq "ok" -and $health.knowledge -eq "available") {
                    Write-Host "Memlab MCP 健康且知识可用：$healthUrl"
                    return
                }
                $lastFailure = "status=$($health.status), knowledge=$($health.knowledge)"
            }
        } catch {
            $lastFailure = $_.Exception.Message
        }

        if ($attempt -lt 5) {
            Start-Sleep -Seconds 1
        }
    }
    throw "Memlab MCP 未就绪：$healthUrl；要求 HTTP 成功、status=ok、knowledge=available；最后结果：$lastFailure"
}

function Wait-WorldReady {
    param([Parameter(Mandatory)][string]$BaseUrl, [int]$TimeoutSeconds = 90)
    $healthUrl = "$($BaseUrl.TrimEnd('/'))/health"
    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    $lastFailure = "没有收到健康响应"
    while ([DateTime]::UtcNow -lt $deadline) {
        try {
            $health = Invoke-RestMethod -Uri $healthUrl -TimeoutSec 2
            if ($health.ready -and $health.service -eq "pokemon-world") {
                Write-Host "World MCP 已就绪：$healthUrl"
                return
            }
            $lastFailure = "ready=$($health.ready), service=$($health.service)"
        } catch {
            $lastFailure = $_.Exception.Message
        }
        Start-Sleep -Seconds 1
    }
    throw "World MCP 在 $TimeoutSeconds 秒内未就绪；检查 world 窗口中的错误。最后结果：$lastFailure"
}

function Get-RunPythonScript {
    return @'
import sys
from pathlib import Path
from pokemon_agent.brain import Goal, Task
from pokemon_agent.build import build_real
from pokemon_agent.settings import load_config
config_overlays = [Path(path) for path in sys.argv[1:3]]
resolved = load_config(config_overlays)
harness, _game = build_real(config=config_overlays)
task = Task(
    task_id="grass-encounter-attack",
    goal=(
        "\u5728\u8349\u4e1b\u4e2d\u79fb\u52a8\u76f4\u5230\u9047\u5230\u4e00\u53ea"
        "\u91ce\u751f\u5b9d\u53ef\u68a6\uff1b\u8fdb\u5165\u6218\u6597\u540e\u9009\u62e9"
        "\u4e00\u4e2a\u53ef\u7528\u7684\u653b\u51fb\u62db\u5f0f\uff0c\u653b\u51fb"
        "\u4e00\u6b21\u5e76\u786e\u8ba4\u7ed3\u679c\u540e\u505c\u6b62\u3002"
    ),
    success_criteria=(
        "\u5148\u4ece\u91ce\u5916\u8fdb\u5165\u91ce\u751f\u6218\u6597\uff1b"
        "\u968f\u540e\u51fa\u73b0\u62db\u5f0f\u4f7f\u7528\u6216\u4f24\u5bb3"
        "\u7ed3\u679c\uff0c\u4e14\u5bf9\u624b HP \u4e0b\u964d\u3002"
    ),
    max_steps=19,
    initial_state_hint=(
        "\u8349\u4e1b\u8fb9\u7f18\u7684\u91ce\u5916\u573a\u666f\uff1b"
        "\u9047\u5230\u91ce\u751f\u5b9d\u53ef\u68a6\u540e\u8fdb\u884c"
        "\u4e00\u6b21\u653b\u51fb\u3002"
    ),
)
run_goal = Goal(
    goal=(
        "\u5728\u8349\u4e1b\u4e2d\u9047\u5230\u91ce\u751f\u5b9d\u53ef\u68a6\uff0c"
        "\u8fdb\u5165\u6218\u6597\u540e\u7528\u4e00\u6b21\u653b\u51fb\u62db\u5f0f"
        "\u5e76\u786e\u8ba4\u5bf9\u624b HP \u4e0b\u964d\u3002"
    ),
    criteria=(
        "\u5df2\u4ece\u8349\u4e1b\u8fdb\u5165\u91ce\u751f\u6218\u6597\uff1b"
        "\u5bf9\u624b\u5728\u653b\u51fb\u540e HP \u4e0b\u964d\u3002"
    ),
)
result = harness.run(resolved.config.run.run_id, [task], run_goal=run_goal)
print(result.model_dump_json(indent=2))
'@
}

function Invoke-ChildService {
    param(
        [Parameter(Mandatory)][ValidateSet("world", "run")][string]$Name,
        [string]$OverridePath
    )

    Set-Location -LiteralPath $RepoRoot
    if ($Name -eq "world") {
        & uv run --project $RepoRoot python -m pokemon_agent.mcp_servers.world_server `
            --rom $RomPath --state-file $StatePath --watch --speed 1
    } else {
        if ([string]::IsNullOrWhiteSpace($OverridePath)) {
            throw "run 子进程缺少 run_id 覆盖文件。"
        }
        $runScript = Get-RunPythonScript
        $overlays = @($ConfigPath, $OverridePath)
        $runScript | & uv run --project $RepoRoot python - @overlays
    }

    if ($LASTEXITCODE -ne 0) {
        throw "$Name 子进程退出，退出码：$LASTEXITCODE"
    }
}

function Assert-LaunchPrerequisites {
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "找不到 uv。请先安装 uv，并在 PowerShell 的 PATH 中启用它。"
    }
    if (-not (Test-Path -LiteralPath $RomPath -PathType Leaf)) {
        throw "ROM 不存在：$RomPath"
    }
    if (-not (Test-Path -LiteralPath $StatePath -PathType Leaf)) {
        throw "草丛遇怪起点存档不存在：$StatePath"
    }
}

function Get-RunConfiguration {
    $manualConfig = Get-ResolvedServices -OverlayPaths @($ConfigPath)
    $runOverlay = New-RunIdOverride -RunsRoot $manualConfig.runs_root
    $runConfig = Get-ResolvedServices -OverlayPaths @($ConfigPath, $runOverlay.path)
    if ($runConfig.run_id -ne $runOverlay.run_id) {
        throw "完整配置链没有采用本次生成的 run_id。"
    }
    if ($runConfig.memlab_server_url -ne $manualConfig.memlab_server_url) {
        throw "加入 run_id 覆盖后 Memlab 地址发生变化。"
    }
    if ($runConfig.world_server_url -ne $manualConfig.world_server_url) {
        throw "加入 run_id 覆盖后 world 地址发生变化。"
    }
    return [pscustomobject]@{ config = $runConfig; overlay = $runOverlay }
}

function Start-ConfiguredWorldAndRun {
    param([Parameter(Mandatory)][pscustomobject]$Run)

    Wait-MemlabReady -BaseUrl $Run.config.memlab_server_url
    $worldUri = [Uri]$Run.config.world_server_url
    Assert-PortAvailable -Port $worldUri.Port

    Write-Host "正在打开 world MCP 与 PyBoy 窗口……"
    $null = Start-ServiceWindow -Name "world" -WindowTitle "Pokemon Agent - World MCP + PyBoy"
    try {
        Wait-WorldReady -BaseUrl $Run.config.world_server_url
    } catch {
        Write-Host "world 窗口已保留，便于查看启动日志；未启动 run。"
        throw
    }

    Write-Host "启动 AI run：草丛遇怪后攻击一次。"
    $null = Start-ServiceWindow -Name "run" `
        -WindowTitle "Pokemon Agent - Grass Encounter and Attack" `
        -OverridePath $Run.overlay.path
    Write-Host "Run 窗口已打开；游戏画面在 PyBoy 窗口。"
    Write-Host "结束时分别关闭本次 world 与 run 窗口；Memlab 继续由用户管理。"
}

function Start-ManualGrassFight {
    Assert-LaunchPrerequisites
    Push-Location -LiteralPath $RepoRoot
    try {
        $run = Get-RunConfiguration
        Start-ConfiguredWorldAndRun -Run $run
    } finally {
        Pop-Location
    }
}

function Invoke-ManualGrassFight {
    param(
        [bool]$IsChild,
        [string]$RequestedService,
        [string]$OverridePath
    )

    if ($IsChild) {
        Invoke-ChildService -Name $RequestedService -OverridePath $OverridePath
        return
    }
    Start-ManualGrassFight
}

if ($MyInvocation.InvocationName -ne ".") {
    Invoke-ManualGrassFight -IsChild ([bool]$Child) -RequestedService $Service -OverridePath $RunIdOverridePath
}

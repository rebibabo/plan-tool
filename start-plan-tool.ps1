# plan-tool 一键启动：检查 GitHub 更新 → 后端 + 前端（后台无窗口）→ 打开网页
# 可被「开机启动」调用；也可双击本脚本手动启动。

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$LogDir = Join-Path $Root "logs"
$UpdateLog = Join-Path $LogDir "update.log"
$Url = "http://localhost:5173"
$BackendPort = 8000
$FrontendPort = 5173

if (-not (Test-Path -LiteralPath $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir | Out-Null
}

function Write-UpdateLog([string]$Message) {
    $line = "[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message
    Add-Content -LiteralPath $UpdateLog -Value $line -Encoding UTF8
    Write-Host $line
}

function Update-FromGitHub {
    # 启动前对齐 origin：仅在「本地落后远程」时尝试快进拉取；失败不阻断启动。
    Push-Location -LiteralPath $Root
    try {
        if (-not (Test-Path -LiteralPath (Join-Path $Root ".git"))) {
            Write-UpdateLog "skip update: not a git repo"
            return
        }

        $branch = (git rev-parse --abbrev-ref HEAD 2>$null).Trim()
        if (-not $branch -or $branch -eq "HEAD") {
            Write-UpdateLog "skip update: detached HEAD"
            return
        }

        $upstream = (git rev-parse --abbrev-ref --symbolic-full-name "@{u}" 2>$null).Trim()
        if (-not $upstream) {
            $upstream = "origin/$branch"
        }

        Write-UpdateLog "git fetch origin ..."
        # 网络不通时尽快放弃，别拖垮开机
        git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=15 fetch origin --prune 2>&1 |
            ForEach-Object { Write-UpdateLog ("fetch: " + $_) }
        if ($LASTEXITCODE -ne 0) {
            Write-UpdateLog "fetch failed (exit $LASTEXITCODE); start with local copy"
            return
        }

        $local = (git rev-parse HEAD 2>$null).Trim()
        $remote = (git rev-parse $upstream 2>$null).Trim()
        if (-not $remote) {
            Write-UpdateLog "skip update: upstream $upstream not found after fetch"
            return
        }

        if ($local -eq $remote) {
            Write-UpdateLog "already up to date ($branch = $upstream)"
            return
        }

        $behind = (git rev-list --count "HEAD..$upstream" 2>$null).Trim()
        $ahead = (git rev-list --count "$upstream..HEAD" 2>$null).Trim()
        Write-UpdateLog "local=$($local.Substring(0,7)) remote=$($remote.Substring(0,7)) behind=$behind ahead=$ahead"

        if ([int]$behind -le 0) {
            Write-UpdateLog "local ahead of remote; skip pull"
            return
        }

        if ([int]$ahead -gt 0) {
            Write-UpdateLog "diverged from remote; skip auto-pull (please merge manually)"
            return
        }

        # 仅快进：有未提交改动且与远程冲突时 git 会拒绝，避免覆盖本地
        Write-UpdateLog "pull --ff-only $upstream ..."
        $pullOut = git pull --ff-only origin $branch 2>&1 | Out-String
        Write-UpdateLog $pullOut.Trim()
        if ($LASTEXITCODE -ne 0) {
            Write-UpdateLog "pull failed (可能有本地未提交修改冲突); keep local and continue"
            return
        }

        Write-UpdateLog "updated to $((git rev-parse --short HEAD).Trim())"

        # 依赖可能变更：前端有 package.json 时补一次 install（已装则很快）
        if (Test-Path -LiteralPath (Join-Path $Frontend "package.json")) {
            Write-UpdateLog "npm install (frontend) ..."
            Push-Location -LiteralPath $Frontend
            try {
                npm install --no-fund --no-audit 2>&1 | ForEach-Object { Write-UpdateLog ("npm: " + $_) }
            } finally {
                Pop-Location
            }
        }
    } catch {
        Write-UpdateLog ("update error: " + $_.Exception.Message)
    } finally {
        Pop-Location
    }
}

function Test-LocalPort([int]$Port) {
    # Vite 常只监听 ::1，uvicorn 常只监听 127.0.0.1
    $listening = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if ($listening) { return $true }

    # 兜底：分别用 IPv4 / IPv6 socket 探测（默认 TcpClient 连 ::1 会失败）
    $targets = @(
        @{ Family = [System.Net.Sockets.AddressFamily]::InterNetwork; Address = [System.Net.IPAddress]::Loopback },
        @{ Family = [System.Net.Sockets.AddressFamily]::InterNetworkV6; Address = [System.Net.IPAddress]::IPv6Loopback }
    )
    foreach ($t in $targets) {
        try {
            $client = New-Object System.Net.Sockets.TcpClient($t.Family)
            $async = $client.BeginConnect($t.Address, $Port, $null, $null)
            $ok = $async.AsyncWaitHandle.WaitOne(300)
            $connected = $ok -and $client.Connected
            $client.Close()
            if ($connected) { return $true }
        } catch {
            # try next
        }
    }
    return $false
}

function Start-HiddenProcess([string]$WorkDir, [string]$Command, [string]$LogFile) {
    # 无窗口后台跑；日志落到 logs/，方便排查
    $psCommand = @"
Set-Location -LiteralPath '$WorkDir'
`$ErrorActionPreference = 'Continue'
& { $Command } *>> '$LogFile'
"@
    Start-Process powershell -WindowStyle Hidden -ArgumentList @(
        "-NoProfile",
        "-ExecutionPolicy", "Bypass",
        "-Command", $psCommand
    ) | Out-Null
}

# 1) 先对齐 GitHub（失败不阻断）
Update-FromGitHub

# 2) 后端：FastAPI / uvicorn（默认 8000）
if (-not (Test-LocalPort $BackendPort)) {
    $backendLog = Join-Path $LogDir "backend.log"
    Start-HiddenProcess $Backend `
        "uvicorn main:app --reload --host 127.0.0.1 --port $BackendPort" `
        $backendLog
} else {
    Write-Host "backend already on :$BackendPort"
}

# 3) 前端：Vite（5173）
if (-not (Test-LocalPort $FrontendPort)) {
    $frontendLog = Join-Path $LogDir "frontend.log"
    Start-HiddenProcess $Frontend `
        "npm run dev" `
        $frontendLog
} else {
    Write-Host "frontend already on :$FrontendPort"
}

# 4) 等前端起来再开浏览器（最多约 90 秒）
$deadline = (Get-Date).AddSeconds(90)
while (-not (Test-LocalPort $FrontendPort) -and (Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 1
}

if (Test-LocalPort $FrontendPort) {
    Start-Process $Url
} else {
    # 前端超时也尝试打开，方便看到浏览器报错；并弹窗提示
    Start-Process $Url
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show(
        "plan-tool 前端在 90 秒内未监听 $FrontendPort，已仍尝试打开 $Url。`n请查看日志：$LogDir",
        "plan-tool 启动"
    ) | Out-Null
}

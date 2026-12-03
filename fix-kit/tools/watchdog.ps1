param([string]$AppDir = 'D:\Files\SoftWare\Tools\Zhihuishu-NewAi-v1.0-win64\Autovisor by loory')
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$app = $AppDir
$logdir = Join-Path $app 'logs'
$watchLog = Join-Path $app 'watchdog.log'
$staleSeconds = 480
$deadline = (Get-Date).AddHours(3)

function Get-NewestLog {
    Get-ChildItem -LiteralPath $logdir -Filter 'Log*.txt' | Sort-Object LastWriteTime | Select-Object -Last 1
}

function Kill-App {
    Get-Process -Name Autovisor -ErrorAction SilentlyContinue | ForEach-Object {
        try { Stop-Process -Id $_.Id -Force } catch {}
    }
    Get-CimInstance Win32_Process -Filter "Name='msedge.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like '*playwright_chromiumdev_profile*' } |
        ForEach-Object { try { Stop-Process -Id $_.ProcessId -Force } catch {} }
}

"$(Get-Date -Format 'HH:mm:ss') watchdog started" | Out-File -LiteralPath $watchLog -Append -Encoding UTF8

while ((Get-Date) -lt $deadline) {
    $p = Get-Process -Name Autovisor -ErrorAction SilentlyContinue
    if (-not $p) {
        "$(Get-Date -Format 'HH:mm:ss') app not running, starting" | Out-File -LiteralPath $watchLog -Append -Encoding UTF8
        Start-Process -FilePath (Join-Path $app 'Autovisor.exe') -WorkingDirectory $app | Out-Null
        Start-Sleep -Seconds 30
        continue
    }
    $log = Get-NewestLog
    if ($log) {
        $idle = ((Get-Date) - $log.LastWriteTime).TotalSeconds
        if ($idle -gt $staleSeconds) {
            "$(Get-Date -Format 'HH:mm:ss') STALL ${idle}s on $($log.Name); restarting" | Out-File -LiteralPath $watchLog -Append -Encoding UTF8
            Kill-App
            Start-Sleep -Seconds 5
            Start-Process -FilePath (Join-Path $app 'Autovisor.exe') -WorkingDirectory $app | Out-Null
            Start-Sleep -Seconds 30
            continue
        }
    }
    Start-Sleep -Seconds 30
}
"$(Get-Date -Format 'HH:mm:ss') watchdog deadline" | Out-File -LiteralPath $watchLog -Append -Encoding UTF8

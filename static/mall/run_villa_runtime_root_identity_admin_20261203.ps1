param()
$ErrorActionPreference = 'Stop'
$verifyRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
Set-Location -LiteralPath $verifyRoot
if (@(Get-Process -Name 'WuXia_Client_dx12' -ErrorAction SilentlyContinue).Count -ne 0) {
    throw '已有游戏进程；本轮隔离只读核验不并发启动。'
}
$probeLog = Join-Path $verifyRoot ('villa_client_verify_20261128/runtime_root_identity.' + $PID + '.log')
Write-Output ('probe_log=' + $probeLog)
& 'E:/Python315/python.exe' -B 'static/mall/run_villa_runtime_root_identity_20261203.py' --supervisor-pid $PID *> $probeLog
exit $LASTEXITCODE
